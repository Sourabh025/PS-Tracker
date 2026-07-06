"""
sites/flipkart.py - Flipkart India stock checker.

Flipkart renders product availability server-side (SSR) for the main
product detail page. The buy-box buttons and out-of-stock banners are
part of the initial HTML response, making detection fairly reliable.

LIMITATION:
    Flipkart requires a login session or Flipkart-set cookies to persist
    delivery pincode. Without login, we cannot reliably set pincode 560067
    and the page will resolve to the visitor's IP location. Delivery
    estimates shown may reflect a different city.
"""
from __future__ import annotations

import re

from loguru import logger

from detector.availability import AvailabilityDetector
from models import SiteResult, StockStatus
from sites.base import BaseSite
from utils.helpers import extract_price, clean_text
from utils.html import make_soup, find_text, page_text


class FlipkartSite(BaseSite):
    """Flipkart India retailer implementation."""

    name = "Flipkart"

    _PRICE_SELECTORS = [
        "div._30jeq3._16Jk6d",        # Most common price block
        "div._30jeq3",
        "._25b18c ._30jeq3",
        "div[class*='_30jeq3']",
    ]
    _ADD_TO_CART_SELECTORS = [
        "button._2KpZ6l._2U9uOA._3v1-ww",   # Add to cart button
        "button._2KpZ6l[class*='_2U9uOA']",
        "button[class*='_2KpZ6l'][class*='_3v1-ww']",
    ]
    _OUT_OF_STOCK_SELECTORS = [
        "div._16FRp0",    # "Sold Out" badge
        "div.ZBTtmz",     # Out of stock banner
    ]
    _DELIVERY_SELECTORS = [
        "div._3XINqE",
        "span.aMaAEs span",
        "span._1LKTO3",
    ]

    async def initialize(self) -> None:
        """No special initialisation needed for Flipkart."""
        self._initialised = True
        logger.info("[Flipkart] Initialised (pincode via IP geolocation)")

    async def check_stock(self, url: str, product_name: str) -> SiteResult:
        """Navigate to the Flipkart product page and return availability."""
        async with self._pool.acquire() as page:
            # Flipkart checks for headless browsers; we add a small delay
            html = await self._navigate(page, url)
        return self.parse(html, url, product_name)

    _BUY_NOW_RE = re.compile(r"\bbuy now\b", re.IGNORECASE)
    _ADD_TO_CART_RE = re.compile(r"\badd to cart\b", re.IGNORECASE)

    def parse(self, html: str, url: str, product_name: str) -> SiteResult:
        """Parse Flipkart product page HTML."""
        soup = make_soup(html)
        full_text = page_text(soup)
        full_lower = full_text.lower()
        price = find_text(soup, *self._PRICE_SELECTORS) or extract_price(full_text)
        if price and not price.startswith("₹"):
            price = f"₹{price}"
        delivery = find_text(soup, *self._DELIVERY_SELECTORS)

        # ── STEP 1: Legacy add-to-cart / buy-now buttons ─────────────────────
        atc = soup.select_one(", ".join(self._ADD_TO_CART_SELECTORS))
        if atc:
            return self._build_result(
                product_name=product_name,
                url=url,
                available=True,
                status=StockStatus.IN_STOCK,
                price=price,
                delivery=delivery,
                status_message=clean_text(atc.get_text()),
            )

        # ── STEP 2: Buy action text (Flipkart RN UI uses divs, not buttons) ─
        # Color swatches can say "out of stock" while the main SKU is buyable.
        if self._BUY_NOW_RE.search(full_text) or self._ADD_TO_CART_RE.search(full_text):
            action = "Buy now" if self._BUY_NOW_RE.search(full_text) else "Add to Cart"
            return self._build_result(
                product_name=product_name,
                url=url,
                available=True,
                status=StockStatus.IN_STOCK,
                price=price,
                delivery=delivery,
                status_message=action,
            )

        # ── STEP 3: Explicit OOS element ─────────────────────────────────────
        oos_el = soup.select_one(", ".join(self._OUT_OF_STOCK_SELECTORS))
        if oos_el and oos_el.get_text(strip=True):
            return self._build_result(
                product_name=product_name,
                url=url,
                available=False,
                status=StockStatus.OUT_OF_STOCK,
                price=price,
                status_message=clean_text(oos_el.get_text()),
            )

        # ── STEP 4: OOS text (only when no buy action on page) ───────────────
        _OOS_PHRASES = [
            "sold out", "currently unavailable", "notify me",
            "out of stock", "coming soon",
        ]
        for phrase in _OOS_PHRASES:
            if phrase in full_lower:
                return self._build_result(
                    product_name=product_name,
                    url=url,
                    available=False,
                    status=StockStatus.OUT_OF_STOCK,
                    price=price,
                    status_message=f"Page says: {phrase}",
                )

        # ── STEP 5: Fallback text detection ──────────────────────────────────
        detector = AvailabilityDetector(full_text)
        status = detector.detect()
        if status == StockStatus.UNKNOWN:
            status = StockStatus.OUT_OF_STOCK
        price = find_text(soup, *self._PRICE_SELECTORS) or extract_price(full_text)
        delivery = find_text(soup, *self._DELIVERY_SELECTORS)

        logger.debug(
            "[Flipkart] product='{}' status={}", product_name, status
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
