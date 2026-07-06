"""
sites/blinkit.py - Blinkit (grocery-delivery) stock checker.

Blinkit is a quick-commerce platform. It renders product pages as a React
SPA. We wait for the "add" button or out-of-stock markers to appear before
reading the page HTML.

PINCODE NOTE:
    Blinkit requires the user's location to display a store catalogue.
    Without accepting location, the page shows a location-selection modal.
    We attempt to dismiss the modal and set pincode via the search UI.
    If that fails (JS-heavy modal), we fall back to text-based analysis of
    whatever page content loads.
"""
from __future__ import annotations

from loguru import logger
from playwright.async_api import Page

from detector.availability import AvailabilityDetector
from models import SiteResult, StockStatus
from sites.base import BaseSite
from utils.helpers import extract_price, clean_text
from utils.html import make_soup, find_text, page_text


class BlinkitSite(BaseSite):
    """Blinkit quick-commerce retailer implementation."""

    name = "Blinkit"

    _PRICE_SELECTORS = [
        "div.Product__Price",
        "div[class*='Price']",
        "span.product-price",
        ".price-container span",
    ]
    _ADD_BTN_SELECTORS = [
        "button[class*='AddToCart']",
        "div[class*='AddToCart'] button",
        ".add-to-cart-btn",
        "button[data-testid*='add']",
    ]
    _OOS_SELECTORS = [
        "div[class*='OutOfStock']",
        "div[class*='SoldOut']",
        ".oos-label",
    ]
    _DELIVERY_SELECTORS = [
        "div[class*='DeliveryTime']",
        "p[class*='delivery']",
        ".delivery-eta",
    ]

    async def initialize(self) -> None:
        """Try to set a delivery location on Blinkit."""
        self._initialised = True
        logger.info(
            "[Blinkit] Initialised — location set via IP; pincode override may be limited"
        )

    async def _try_set_pincode(self, page: Page) -> None:
        """
        Attempt to set the delivery pincode on Blinkit.
        Blinkit uses an SPA with a location modal; we try to type the pincode
        in a search field if available.
        """
        try:
            # Try closing any location/cookie modals
            close_btn = page.locator("button[aria-label='Close']")
            if await close_btn.count() > 0:
                await close_btn.first.click(timeout=2000)
        except Exception:
            pass

        try:
            # Attempt to find pincode input
            inp = page.locator("input[placeholder*='pincode'], input[placeholder*='location']")
            if await inp.count() > 0:
                await inp.first.fill(self._settings.pincode)
                await page.keyboard.press("Enter")
                await page.wait_for_timeout(1500)
        except Exception:
            pass

    async def check_stock(self, url: str, product_name: str) -> SiteResult:
        """Navigate to the Blinkit product page and return availability."""
        async with self._pool.acquire() as page:
            html = await self._navigate(page, url, timeout_ms=20000)
            # Blinkit is SPA — wait a bit for JS to settle
            try:
                await page.wait_for_load_state("networkidle", timeout=5000)
            except Exception:
                pass
            await self._try_set_pincode(page)
            html = await page.content()
        return self.parse(html, url, product_name)

    def parse(self, html: str, url: str, product_name: str) -> SiteResult:
        """Parse Blinkit product page HTML."""
        soup = make_soup(html)
        full_text = page_text(soup)

        # Explicit OOS check
        oos = soup.select_one(", ".join(self._OOS_SELECTORS))
        if oos and oos.get_text(strip=True):
            return self._build_result(
                product_name=product_name,
                url=url,
                available=False,
                status=StockStatus.OUT_OF_STOCK,
                status_message=clean_text(oos.get_text()),
            )

        # Explicit add button check
        add_btn = soup.select_one(", ".join(self._ADD_BTN_SELECTORS))
        if add_btn:
            price = find_text(soup, *self._PRICE_SELECTORS)
            delivery = find_text(soup, *self._DELIVERY_SELECTORS)
            return self._build_result(
                product_name=product_name,
                url=url,
                available=True,
                status=StockStatus.IN_STOCK,
                price=price,
                delivery=delivery,
                status_message="Add button found",
            )

        # Text-signal fallback
        detector = AvailabilityDetector(full_text)
        status = detector.detect()
        price = find_text(soup, *self._PRICE_SELECTORS)
        delivery = find_text(soup, *self._DELIVERY_SELECTORS)

        logger.debug("[Blinkit] product='{}' status={}", product_name, status)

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
