"""
sites/amazon.py - Amazon India stock checker.

Detection strategy (authoritative order):
  1. #availability span → most reliable Amazon signal
  2. #add-to-cart-button / #buy-now-button present + not disabled
  3. #outOfStock element present
  4. Buy-box scoped text detection (avoids sponsored/related product noise)

LIMITATION:
    Amazon ties delivery pincode to login sessions.  Without logging in,
    the displayed pincode depends on visitor IP geolocation.
"""
from __future__ import annotations

from loguru import logger

from detector.availability import AvailabilityDetector
from models import SiteResult, StockStatus
from settings import Settings
from sites.base import BaseSite
from browser_pool import BrowserPool
from utils.helpers import extract_price, clean_text
from utils.html import make_soup, find_text, page_text


class AmazonSite(BaseSite):
    """Amazon India retailer implementation."""

    name = "Amazon"

    _PRICE_SELECTORS = [
        "span.a-price-whole",
        ".a-price .a-offscreen",
        "#priceblock_ourprice",
        "#priceblock_dealprice",
        ".a-color-price",
        "span[data-a-color='price'] .a-offscreen",
    ]
    _DELIVERY_SELECTORS = [
        "#mir-layout-DELIVERY_BLOCK-slot-PRIMARY_DELIVERY_MESSAGE_LARGE",
        "#deliveryMessageMirId",
        "#contextualIngressPtLabel_deliveryShortLine",
        ".delivery-message span",
    ]

    # CSS selectors for the Amazon buy-box – scoped to avoid page-wide noise
    _BUY_BOX_SELECTORS = [
        "#desktop_buybox",
        "#buybox",
        "#buyBoxInner",
        "#rightCol",          # fallback — right column contains buy box
        "#ppd-desktop-buybox",
    ]

    # Phrases that definitively mean OOS on the #availability span
    _AVAILABILITY_OOS_PHRASES = [
        "currently unavailable",
        "out of stock",
        "unavailable",
        "coming soon",
        "temporarily out",
        "not available",
        "notify me",
        "sign up to be notified",
    ]
    # Phrases that definitively mean IN STOCK on #availability span
    _AVAILABILITY_IN_STOCK_PHRASES = [
        "in stock",
        "only",       # "Only 2 left"
        "available",
    ]

    async def initialize(self) -> None:
        """No per-site initialisation required for Amazon."""
        self._initialised = True
        logger.info("[Amazon] Initialised (pincode set via IP geolocation)")

    async def check_stock(self, url: str, product_name: str) -> SiteResult:
        """Navigate to the Amazon product page and return availability."""
        async with self._pool.acquire() as page:
            html = await self._navigate(page, url)
        return self.parse(html, url, product_name)

    def parse(self, html: str, url: str, product_name: str) -> SiteResult:
        """
        Parse Amazon product page HTML with authoritative DOM signals.

        Decision order:
          1. #availability span text → if clearly OOS, return OOS immediately.
          2. #add-to-cart-button / #buy-now-button present → IN STOCK.
          3. #outOfStock element → OOS.
          4. Buy-box scoped text detection → avoids "Add to Cart" in ads.
          5. Full-page text fallback (conservative).
        """
        soup = make_soup(html)

        # ── STEP 1: #availability span (most authoritative) ──────────────────
        avail_el = soup.select_one("#availability span, #availability-string span")
        if avail_el:
            avail_text = clean_text(avail_el.get_text()).lower()
            # Explicit OOS from availability widget → trust immediately
            if any(p in avail_text for p in self._AVAILABILITY_OOS_PHRASES):
                logger.debug("[Amazon] OOS via #availability: {}", avail_text)
                return self._build_result(
                    product_name=product_name,
                    url=url,
                    available=False,
                    status=StockStatus.OUT_OF_STOCK,
                    status_message=clean_text(avail_el.get_text()),
                )

        # ── STEP 2: actual buy button presence ───────────────────────────────
        # These IDs only exist for the *main* product, not sponsored items.
        atc = soup.select_one("#add-to-cart-button")
        buy_now = soup.select_one("#buy-now-button, #one-click-button")
        if (atc or buy_now) and not (
            (atc and atc.get("disabled")) and (buy_now and buy_now.get("disabled"))
        ):
            price = find_text(soup, *self._PRICE_SELECTORS)
            if price and not price.startswith("₹"):
                price = f"₹{price}"
            if not price:
                price = None
            delivery = find_text(soup, *self._DELIVERY_SELECTORS)
            btn_text = clean_text((atc or buy_now).get_text())  # type: ignore[union-attr]
            logger.debug("[Amazon] IN STOCK via buy button: {}", btn_text)
            return self._build_result(
                product_name=product_name,
                url=url,
                available=True,
                status=StockStatus.IN_STOCK,
                price=price,
                delivery=delivery,
                status_message=btn_text,
            )

        # ── STEP 3: explicit out-of-stock element ────────────────────────────
        oos_el = soup.select_one("#outOfStock, #availabilityInsideBuyBox_feature_div")
        if oos_el and clean_text(oos_el.get_text()):
            logger.debug("[Amazon] OOS via #outOfStock element")
            return self._build_result(
                product_name=product_name,
                url=url,
                available=False,
                status=StockStatus.OUT_OF_STOCK,
                status_message=clean_text(oos_el.get_text()),
            )

        # ── STEP 4: buy-box scoped text detection ────────────────────────────
        # Restrict signal search to the buy box to avoid noise from:
        # - Sponsored product carousels
        # - "Customers also bought" sections
        # - Related product listings
        buy_box_el = None
        for sel in self._BUY_BOX_SELECTORS:
            buy_box_el = soup.select_one(sel)
            if buy_box_el:
                break

        if buy_box_el:
            scope_text = page_text(buy_box_el)
            logger.debug("[Amazon] Using buy-box scope for text detection")
        else:
            # Fallback: full page, but log a warning
            logger.warning(
                "[Amazon] Buy-box not found — using full page text (may cause false positives)"
            )
            scope_text = page_text(soup)

        detector = AvailabilityDetector(scope_text)
        status = detector.detect()

        # If still UNKNOWN after scoped detection, default to OUT_OF_STOCK
        # (conservative: better to miss one than fire a false alarm)
        if status == StockStatus.UNKNOWN:
            status = StockStatus.OUT_OF_STOCK
            logger.debug("[Amazon] No clear signal in buy-box — defaulting to OOS")

        price = find_text(soup, *self._PRICE_SELECTORS)
        if price and not price.startswith("₹"):
            price = f"₹{price}"
        delivery = find_text(soup, *self._DELIVERY_SELECTORS)

        logger.debug(
            "[Amazon] product='{}' status={} signal='{}'",
            product_name, status, detector.matched_signal,
        )

        return self._build_result(
            product_name=product_name,
            url=url,
            available=status == StockStatus.IN_STOCK,
            status=status,
            price=price,
            delivery=delivery,
            status_message=detector.matched_signal,
        )

    async def close(self) -> None:
        pass
