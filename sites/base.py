"""
sites/base.py - Abstract base class for all retailer site implementations.

Every new retailer must inherit from BaseSite and implement the abstract
methods. This design ensures a consistent interface and makes the system
trivially extensible: adding support for a new site requires only one file.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

from loguru import logger
from playwright.async_api import Page, TimeoutError as PlaywrightTimeout

from browser_pool import BrowserPool
from exceptions import SiteError, TimeoutError as TrackerTimeout
from models import SiteResult, StockStatus
from settings import Settings


class BaseSite(ABC):
    """
    Abstract base class for a retailer stock-checker.

    Subclasses must implement:
    - :py:meth:`initialize` – any async setup (e.g. setting delivery pincode).
    - :py:meth:`check_stock` – main entry point: navigate, parse, return result.
    - :py:meth:`parse` – parse raw HTML into a :class:`~models.SiteResult`.
    - :py:meth:`close` – clean up any site-specific resources.

    The :class:`BrowserPool` is shared across all sites and injected at
    construction time so that all concurrent checks reuse the same pool.
    """

    #: Human-readable retailer name – override in each subclass.
    name: str = "Unknown"

    def __init__(self, pool: BrowserPool, settings: Settings) -> None:
        self._pool = pool
        self._settings = settings
        self._initialised = False

    # ------------------------------------------------------------------
    # Abstract interface
    # ------------------------------------------------------------------

    @abstractmethod
    async def initialize(self) -> None:
        """
        Perform any one-time async setup required before stock checks begin.

        Examples: setting the delivery pincode, accepting cookie banners.
        Called once at application startup. Must set ``self._initialised = True``
        when complete.
        """

    @abstractmethod
    async def check_stock(
        self, url: str, product_name: str
    ) -> SiteResult:
        """
        Navigate to *url* and return a :class:`~models.SiteResult`.

        Args:
            url: The product page URL to check.
            product_name: The human-readable product name (for the result).

        Returns:
            A populated :class:`~models.SiteResult`.
        """

    @abstractmethod
    def parse(self, html: str, url: str, product_name: str) -> SiteResult:
        """
        Parse raw HTML and return a :class:`~models.SiteResult`.

        Separated from :py:meth:`check_stock` so it can be unit-tested
        independently without a live browser.

        Args:
            html: Raw HTML content of the product page.
            url: The URL that was loaded (used to populate the result).
            product_name: Product name string.

        Returns:
            A :class:`~models.SiteResult` representing the parsed state.
        """

    @abstractmethod
    async def close(self) -> None:
        """Release any site-specific resources (e.g. cached sessions)."""

    # ------------------------------------------------------------------
    # Helpers for subclasses
    # ------------------------------------------------------------------

    async def _navigate(
        self,
        page: Page,
        url: str,
        timeout_ms: Optional[int] = None,
    ) -> str:
        """
        Navigate to *url* and return the page's HTML content.

        Args:
            page: The Playwright page to use.
            url: Destination URL.
            timeout_ms: Navigation timeout in milliseconds.
                        Defaults to ``settings.site_timeout * 1000``.

        Returns:
            Raw page HTML.

        Raises:
            TrackerTimeout: If the page load exceeds the timeout.
            SiteError: For all other navigation failures.
        """
        ms = timeout_ms or (self._settings.site_timeout * 1000)
        try:
            await page.goto(
                url,
                timeout=ms,
                wait_until="domcontentloaded",
            )
            # Short extra wait for JS-heavy pages
            try:
                await page.wait_for_load_state("networkidle", timeout=3000)
            except Exception:
                pass
            return await page.content()
        except PlaywrightTimeout as exc:
            raise TrackerTimeout(self.name, f"Timed out loading {url}") from exc
        except Exception as exc:
            raise SiteError(self.name, f"Navigation failed: {exc}") from exc

    def _build_result(
        self,
        product_name: str,
        url: str,
        available: bool,
        status: StockStatus,
        price: str = "",
        delivery: str = "",
        status_message: str = "",
        latency: float = 0.0,
        error: Optional[str] = None,
        timestamp: Optional[datetime] = None,
    ) -> SiteResult:
        """Convenience factory for constructing a :class:`~models.SiteResult`."""
        return SiteResult(
            website=self.name,
            product_name=product_name,
            available=available,
            status=status,
            price=price,
            delivery=delivery,
            url=url,
            timestamp=timestamp or datetime.utcnow(),
            latency=latency,
            status_message=status_message,
            error=error,
        )

    def _error_result(
        self, product_name: str, url: str, exc: Exception, latency: float = 0.0
    ) -> SiteResult:
        """Return a SiteResult representing a failed check."""
        msg = str(exc)
        logger.error("[{}] Check failed for '{}': {}", self.name, product_name, msg)
        return self._build_result(
            product_name=product_name,
            url=url,
            available=False,
            status=StockStatus.ERROR,
            status_message="Check failed",
            latency=latency,
            error=msg,
        )

    async def _timed_check(self, url: str, product_name: str) -> SiteResult:
        """
        Run :py:meth:`check_stock` and measure wall-clock latency.

        Catches all exceptions and converts them to error SiteResults so
        one broken site never crashes the scan loop.
        """
        start = time.monotonic()
        try:
            result = await self.check_stock(url, product_name)
            result.latency = time.monotonic() - start
            return result
        except Exception as exc:
            return self._error_result(
                product_name, url, exc, latency=time.monotonic() - start
            )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name={self.name!r}>"
