"""
sites/vijaysales.py - Vijay Sales India stock checker.

Detection strategy:
  1. Full-page text pre-check — if OOS signals found (e.g. "Currently
     unavailable", "Notify Me"), return OOS immediately without checking buttons.
  2. Explicit OOS DOM elements.
  3. Add-to-cart / Buy-now button present + not disabled → IN STOCK.
  4. Text-based fallback (buy-box scoped if possible).

PINCODE:
    Vijay Sales allows selecting a store/city which changes delivery info.
    We attempt to enter the pincode into a delivery-pin input if present.
"""
from __future__ import annotations

from loguru import logger
from playwright.async_api import Page

from detector.availability import AvailabilityDetector
from models import SiteResult, StockStatus
from sites.base import BaseSite
from utils.helpers import extract_price, clean_text
from utils.html import make_soup, find_text, page_text


class VijaysSalesSite(BaseSite):
    """Vijay Sales India retailer implementation."""

    name = "VijaySales"

    _PRICE_SELECTORS = [
        "div.product-price",
        "span.price-tag",
        ".final-price",
        ".product-new-price",
        "span.offer-price",
        "div[class*='price'] span",
    ]
    _ADD_TO_CART_SELECTORS = [
        "button.add-to-cart",
        "button.product__price--addtocart",
        "button.product__price--buynow",
        "button.addtocart-btn",
        "button[data-testid='add-to-cart']",
        "a.add-cart",
        "button[id*='add-to-cart']",
        "button[class='btn-cart']",
    ]
    _OOS_SELECTORS = [
        "button.out-of-stock",
        "span.out-of-stock",
        "div.out-of-stock",
        ".sold-out-btn",
        "button.notify-me",
        "button[class*='notify']",
        "a[class*='notify']",
    ]
    _DELIVERY_SELECTORS = [
        "div.delivery-info",
        "span.delivery-date",
        "p[class*='delivery']",
    ]
    _PINCODE_INPUT = (
        "input[name*='pincode'], input[placeholder*='pincode'], "
        "input[placeholder*='PIN Code'], input[class*='pincode-input']"
    )

    # OOS phrases that appear in Vijay Sales page text when unavailable
    _HARD_OOS_PHRASES = [
        "currently unavailable",
        "notify me",
        "out of stock",
        "sold out",
        "coming soon",
        "not available",
    ]

    async def initialize(self) -> None:
        """Initialise Vijay Sales site checker."""
        self._initialised = True
        logger.info(
            "[VijaySales] Initialised — will attempt pincode {}",
            self._settings.pincode,
        )

    @staticmethod
    def _is_hidden(el) -> bool:
        """True when an element is hidden via Bootstrap d-none."""
        classes = el.get("class", [])
        if isinstance(classes, str):
            classes = classes.split()
        return "d-none" in classes

    @staticmethod
    def _is_visible_action(el) -> bool:
        """True when an element is shown and represents a buy action."""
        if VijaysSalesSite._is_hidden(el):
            return False
        if el.get("disabled") is not None:
            return False
        text = clean_text(el.get_text()).lower()
        if not text or "unavailable" in text or text == "notify me":
            return False
        return True

    async def _set_pincode(self, page: Page) -> None:
        """Attempt to enter the delivery pincode on the product page."""
        try:
            pincode_inp = page.locator(self._PINCODE_INPUT)
            if await pincode_inp.count() > 0 and await pincode_inp.first.is_visible():
                await pincode_inp.first.click(click_count=3, timeout=2000)
                await pincode_inp.first.fill(self._settings.pincode)
                await page.keyboard.press("Enter")
                await page.wait_for_timeout(1500)
                logger.debug("[VijaySales] Set pincode {}", self._settings.pincode)
        except Exception as e:
            logger.debug("[VijaySales] Could not set pincode: {}", e)

    async def check_stock(self, url: str, product_name: str) -> SiteResult:
        """Navigate to Vijay Sales product page and return availability."""
        async with self._pool.acquire() as page:
            html = await self._navigate(page, url)
            await self._set_pincode(page)
            html = await page.content()
        return self.parse(html, url, product_name)

    def parse(self, html: str, url: str, product_name: str) -> SiteResult:
        """Parse Vijay Sales product page HTML."""
        soup = make_soup(html)
        full_text = page_text(soup)
        price = find_text(soup, *self._PRICE_SELECTORS)
        delivery = find_text(soup, *self._DELIVERY_SELECTORS)

        # ── STEP 1: Visible add-to-cart / buy-now in the product buy box ─────
        atc = soup.select_one(", ".join(self._ADD_TO_CART_SELECTORS))
        if atc and self._is_visible_action(atc):
            return self._build_result(
                product_name=product_name,
                url=url,
                available=True,
                status=StockStatus.IN_STOCK,
                price=price,
                delivery=delivery,
                status_message=clean_text(atc.get_text()),
            )

        # ── STEP 2: Visible OOS controls (notify / sold-out buttons) ─────────
        for oos in soup.select(", ".join(self._OOS_SELECTORS)):
            if oos.get_text(strip=True) and not self._is_hidden(oos):
                return self._build_result(
                    product_name=product_name,
                    url=url,
                    available=False,
                    status=StockStatus.OUT_OF_STOCK,
                    price=price,
                    status_message=clean_text(oos.get_text()) or "Out of Stock",
                )

        # ── STEP 3: Buy-box scoped text (avoids related-product noise) ───────
        buy_box = soup.select_one(".product__price") or soup
        scope_text = page_text(buy_box)
        scope_lower = scope_text.lower()
        for phrase in self._HARD_OOS_PHRASES:
            if phrase in scope_lower:
                logger.debug(
                    "[VijaySales] OOS phrase '{}' in buy box", phrase
                )
                return self._build_result(
                    product_name=product_name,
                    url=url,
                    available=False,
                    status=StockStatus.OUT_OF_STOCK,
                    price=price,
                    status_message=f"Buy box says: {phrase}",
                )

        # ── STEP 4: Text-based fallback ──────────────────────────────────────
        detector = AvailabilityDetector(scope_text)
        status = detector.detect()
        # Conservative: UNKNOWN → OUT_OF_STOCK (no false alarms)
        if status == StockStatus.UNKNOWN:
            status = StockStatus.OUT_OF_STOCK
        price = find_text(soup, *self._PRICE_SELECTORS)
        delivery = find_text(soup, *self._DELIVERY_SELECTORS)

        logger.debug("[VijaySales] product='{}' status={}", product_name, status)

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
