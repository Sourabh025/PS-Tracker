"""
sites/croma.py - Croma India stock checker.

Croma is Tata's electronics retail chain. Product pages are server-rendered
with React hydration. The availability information (Add to Cart / Out of Stock)
is typically in the initial HTML payload.

PINCODE:
    Croma has a pincode/store selector widget. We attempt to populate it
    using Playwright interactions. If the widget is not present (e.g. popup
    not triggered), we fall back to text-based detection.

NOTE:
    Croma uses Akamai bot protection. We warm up the session on the
    homepage and wait for hydrated buy-box text before parsing.

    Croma often lists a product as nationally "in stock" while showing
    "Not Available for your pincode" in the buy box. We treat pincode
    unavailability as OUT_OF_STOCK for tracking purposes.
"""
from __future__ import annotations

import json
import re
from typing import Optional

from loguru import logger
from playwright.async_api import Page, TimeoutError as PlaywrightTimeout

from detector.availability import AvailabilityDetector
from models import SiteResult, StockStatus
from sites.base import BaseSite
from utils.helpers import extract_price, clean_text
from utils.html import make_soup, find_text, page_text


class CromaSite(BaseSite):
    """Croma India retailer implementation."""

    name = "Croma"

    _HOMEPAGE = "https://www.croma.com/"
    _PRICE_SELECTORS = [
        "span.amount",
        ".pdp-offer-price",
        ".new-price",
        "h4.offer-price",
        "div[class*='offer-price']",
        "span[class*='new-price']",
        "[class*='selling-price']",
    ]
    _ADD_TO_CART_SELECTORS = [
        "button.add-to-cart",
        "button[data-testid='add-to-cart']",
        "button[class*='add-to-cart']",
        "button[class*='addToCart']",
        "button[class*='buy-now']",
        "button[class*='buyNow']",
    ]
    _OOS_SELECTORS = [
        "button[disabled].out-of-stock",
        "span[class*='out-of-stock']",
        ".out-of-stock",
        "button[class*='notify']",
    ]
    _DELIVERY_SELECTORS = [
        "div.delivery-info",
        "p[class*='delivery']",
        "span[class*='delivery-date']",
        "[class*='delivery']",
    ]
    _PINCODE_INPUT = (
        "input[placeholder*='PIN'], input[placeholder*='pincode'], "
        "input[aria-label*='pincode'], input[name*='pincode'], "
        "input[id*='pincode']"
    )
    _BUY_ACTION_RE = re.compile(r"(?:buy\s*now|add\s*to\s*cart)", re.IGNORECASE)
    # Pincode / area unavailability — must override buy-button text on Croma.
    _UNSERVICEABLE_PHRASES = (
        "not available for your pincode",
        "not available for your pin",
        "not available at your pincode",
        "not deliverable for your pincode",
        "not deliverable",
        "not serviceable",
        "unavailable in your area",
        "delivery not available",
    )
    _DELIVERY_PROMISE_PHRASES = (
        "will be delivered by",
        "will be delivered on",
        "delivery by",
        "get it by",
        "standard delivery available",
    )
    _CONTENT_WAIT_JS = """
    () => {
        const t = (document.body?.innerText || '').toLowerCase();
        return t.includes('add to cart') || t.includes('buy now')
            || t.includes('out of stock') || t.includes('notify me')
            || t.includes('currently unavailable')
            || t.includes('not available for your pincode')
            || t.includes('will be delivered');
    }
    """

    async def initialize(self) -> None:
        """Initialise the Croma site checker."""
        self._initialised = True
        logger.info("[Croma] Initialised — will attempt pincode {}", self._settings.pincode)

    async def _set_pincode(self, page: Page) -> None:
        """Try to set the delivery pincode via Croma's header or PDP widget."""
        try:
            for label in ("Add Pincode", self._settings.pincode):
                trigger = page.get_by_text(label, exact=False)
                if await trigger.count() > 0 and await trigger.first.is_visible():
                    await trigger.first.click(timeout=2000)
                    await page.wait_for_timeout(500)
                    break

            inp = page.locator(self._PINCODE_INPUT)
            if await inp.count() > 0 and await inp.first.is_visible():
                await inp.first.click(click_count=3, timeout=2000)
                await inp.first.fill(self._settings.pincode)
                for submit in ("Apply", "Check", "Submit"):
                    btn = page.get_by_role("button", name=submit)
                    if await btn.count() > 0 and await btn.first.is_visible():
                        await btn.first.click(timeout=2000)
                        break
                else:
                    await page.keyboard.press("Enter")
                await page.wait_for_timeout(2500)
                logger.debug("[Croma] Set pincode to {}", self._settings.pincode)
        except Exception as e:
            logger.debug("[Croma] Could not set pincode: {}", e)

    async def _load_product_page(self, page: Page, url: str) -> str:
        """Navigate to a Croma PDP and wait for hydrated buy-box content."""
        try:
            await page.goto(self._HOMEPAGE, wait_until="domcontentloaded", timeout=15000)
            await page.wait_for_timeout(1000)
            await self._set_pincode(page)
        except Exception as exc:
            logger.debug("[Croma] Homepage warmup skipped: {}", exc)

        await page.goto(url, wait_until="domcontentloaded", timeout=self._settings.site_timeout * 1000)

        try:
            await page.wait_for_function(self._CONTENT_WAIT_JS, timeout=12000)
        except PlaywrightTimeout:
            logger.debug("[Croma] Buy-box text not found within timeout — parsing anyway")

        await page.wait_for_timeout(1500)
        await self._set_pincode(page)
        return await page.content()

    @staticmethod
    def _is_blocked(html: str) -> bool:
        lower = html.lower()
        return len(html) < 2000 and ("access denied" in lower or "<title>access denied</title>" in lower)

    @classmethod
    def _unserviceable_message(cls, text: str) -> Optional[str]:
        """Return the pincode/area unavailability phrase found on the page."""
        lower = text.lower()
        for phrase in cls._UNSERVICEABLE_PHRASES:
            if phrase in lower:
                return phrase
        return None

    @classmethod
    def _has_delivery_promise(cls, text: str) -> bool:
        lower = text.lower()
        return any(p in lower for p in cls._DELIVERY_PROMISE_PHRASES)

    @staticmethod
    def _button_is_disabled(el) -> bool:
        if el is None:
            return True
        if el.get("disabled") is not None:
            return True
        if str(el.get("aria-disabled", "")).lower() == "true":
            return True
        classes = " ".join(el.get("class", [])).lower()
        return "disabled" in classes

    async def check_stock(self, url: str, product_name: str) -> SiteResult:
        """Navigate to the Croma product page and return availability."""
        async with self._pool.acquire() as page:
            html = await self._load_product_page(page, url)
            if self._is_blocked(html):
                logger.warning("[Croma] Access denied on first attempt — retrying")
                await page.wait_for_timeout(2000)
                html = await self._load_product_page(page, url)
        return self.parse(html, url, product_name)

    @classmethod
    def _json_ld_out_of_stock(cls, soup) -> bool:
        """Return True only when JSON-LD explicitly says out of stock."""
        for script in soup.find_all("script", type="application/ld+json"):
            raw = script.string or script.get_text()
            if not raw:
                continue
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue
            items = data if isinstance(data, list) else [data]
            for item in items:
                if not isinstance(item, dict):
                    continue
                offers = item.get("offers")
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                if not isinstance(offers, dict):
                    continue
                avail = str(offers.get("availability", "")).lower()
                if "outofstock" in avail:
                    return True
        return False

    def parse(self, html: str, url: str, product_name: str) -> SiteResult:
        """Parse Croma product page HTML."""
        if self._is_blocked(html):
            return self._build_result(
                product_name=product_name,
                url=url,
                available=False,
                status=StockStatus.ERROR,
                status_message="Page blocked by Croma",
                error="Access Denied — bot protection",
            )

        soup = make_soup(html)
        full_text = page_text(soup)
        full_lower = full_text.lower()
        price = find_text(soup, *self._PRICE_SELECTORS) or extract_price(full_text)
        delivery = find_text(soup, *self._DELIVERY_SELECTORS)

        # ── STEP 1: Pincode / area unavailability (highest priority) ─────────
        unserviceable = self._unserviceable_message(full_text)
        if unserviceable:
            logger.debug("[Croma] Unserviceable for pincode: {}", unserviceable)
            return self._build_result(
                product_name=product_name,
                url=url,
                available=False,
                status=StockStatus.OUT_OF_STOCK,
                price=price,
                delivery=delivery,
                status_message=f"Not available for pincode ({unserviceable})",
            )

        # ── STEP 2: JSON-LD explicit out-of-stock only ───────────────────────
        if self._json_ld_out_of_stock(soup):
            return self._build_result(
                product_name=product_name,
                url=url,
                available=False,
                status=StockStatus.OUT_OF_STOCK,
                price=price,
                status_message="Out of stock (JSON-LD)",
            )

        has_delivery = self._has_delivery_promise(full_text)
        atc = soup.select_one(", ".join(self._ADD_TO_CART_SELECTORS))
        buy_match = self._BUY_ACTION_RE.search(full_text)

        # ── STEP 3: Enabled buy button + delivery promise ────────────────────
        if atc and not self._button_is_disabled(atc) and has_delivery:
            return self._build_result(
                product_name=product_name,
                url=url,
                available=True,
                status=StockStatus.IN_STOCK,
                price=price,
                delivery=delivery,
                status_message=clean_text(atc.get_text()) or "Add to Cart",
            )

        # ── STEP 4: Buy text + delivery promise (no pincode block) ───────────
        if buy_match and has_delivery:
            return self._build_result(
                product_name=product_name,
                url=url,
                available=True,
                status=StockStatus.IN_STOCK,
                price=price,
                delivery=delivery,
                status_message=clean_text(buy_match.group(0)),
            )

        # ── STEP 5: Explicit OOS element ─────────────────────────────────────
        oos = soup.select_one(", ".join(self._OOS_SELECTORS))
        if oos:
            return self._build_result(
                product_name=product_name,
                url=url,
                available=False,
                status=StockStatus.OUT_OF_STOCK,
                price=price,
                status_message=clean_text(oos.get_text() or "Out of Stock"),
            )

        # ── STEP 6: Other OOS phrases ────────────────────────────────────────
        _OOS_PHRASES = [
            "out of stock", "currently unavailable", "notify me",
            "sold out", "coming soon",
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

        # Buy text without delivery promise usually means pincode-blocked or
        # compare/footer noise — treat as unavailable for this tracker.
        if buy_match and not has_delivery:
            logger.debug("[Croma] Buy action without delivery promise — treating as OOS")
            return self._build_result(
                product_name=product_name,
                url=url,
                available=False,
                status=StockStatus.OUT_OF_STOCK,
                price=price,
                status_message="Buy buttons present but not deliverable",
            )

        # ── STEP 7: Text fallback ─────────────────────────────────────────────
        detector = AvailabilityDetector(full_text)
        status = detector.detect()
        if status == StockStatus.UNKNOWN:
            status = StockStatus.OUT_OF_STOCK

        logger.debug("[Croma] product='{}' status={}", product_name, status)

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
