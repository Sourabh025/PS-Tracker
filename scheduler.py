"""
scheduler.py - Async scan scheduler and state-change tracker.

Orchestrates concurrent stock checks across all configured sites/products,
manages notification dispatch, and tracks state transitions to prevent
duplicate notifications.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Optional

from loguru import logger

from browser_pool import BrowserPool
from database import Database
from models import SiteResult, StockStatus, ScanSummary, Product, RetailerName
from notifications.browser_launcher import BrowserLauncher
from notifications.desktop import send_desktop_notification
from notifications.sound import AlarmPlayer
from notifications.telegram import TelegramNotifier
from settings import Settings
from sites.amazon import AmazonSite
from sites.blinkit import BlinkitSite
from sites.base import BaseSite
from sites.croma import CromaSite
from sites.flipkart import FlipkartSite
from sites.vijaysales import VijaysSalesSite
from utils.time import utcnow


class StockStateTracker:
    """
    Tracks per-site/product state transitions to prevent duplicate alerts.

    A notification is only fired when the state changes from OUT_OF_STOCK →
    IN_STOCK. Continuous in-stock does not re-notify.
    """

    def __init__(self) -> None:
        # Key: (website, product_name) → last known StockStatus
        self._state: dict[tuple[str, str], StockStatus] = {}

    def is_new_in_stock(self, result: SiteResult) -> bool:
        """
        Return True if this result represents a state transition to IN_STOCK.

        Args:
            result: The new scan result.

        Returns:
            True only if the previous state was not IN_STOCK and the new
            state IS IN_STOCK.
        """
        key = (result.website, result.product_name)
        previous = self._state.get(key)
        current = result.status

        # Update internal state regardless
        self._state[key] = current

        if current != StockStatus.IN_STOCK:
            return False
        # Notify on first scan (no previous) or when coming back in stock
        return previous is None or previous != StockStatus.IN_STOCK

    def update(self, result: SiteResult) -> None:
        """Explicitly update state without checking for transitions."""
        key = (result.website, result.product_name)
        self._state[key] = result.status


class Scheduler:
    """
    Coordinates periodic concurrent stock scans across all configured retailers.

    Lifecycle::

        scheduler = Scheduler(settings)
        await scheduler.start()
        await scheduler.run_forever()   # blocks until Ctrl+C
        await scheduler.shutdown()
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._pool = BrowserPool(
            headless=settings.headless,
            pool_size=settings.browser_pool_size,
        )
        self._db = Database(settings.database_path)
        self._telegram = TelegramNotifier(settings)
        self._launcher = BrowserLauncher()
        self._alarm = AlarmPlayer()
        self._state_tracker = StockStateTracker()
        self._sites: list[BaseSite] = []
        self._scan_count = 0
        self._last_summary: Optional[ScanSummary] = None

    async def start(self) -> None:
        """Initialise all subsystems and site checkers."""
        await self._pool.start()
        await self._db.initialize()

        self._sites = [
            AmazonSite(self._pool, self._settings),
            FlipkartSite(self._pool, self._settings),
            BlinkitSite(self._pool, self._settings),
            CromaSite(self._pool, self._settings),
            VijaysSalesSite(self._pool, self._settings),
        ]

        # Initialise sites concurrently
        await asyncio.gather(
            *[site.initialize() for site in self._sites],
            return_exceptions=True,
        )
        logger.info("Scheduler started — {} sites, {} products",
                    len(self._sites), len(self._settings.products))

    async def run_forever(self) -> None:
        """
        Run scans in a loop until cancelled.
        Each scan is followed by a configurable sleep interval.
        """
        logger.info("Starting scan loop — interval={}s", self._settings.check_interval)
        while True:
            try:
                summary = await self._run_scan()
                self._last_summary = summary
                await self._handle_notifications(summary)
                await self._db.insert_results(summary.results)
            except asyncio.CancelledError:
                logger.info("Scan loop cancelled — shutting down")
                break
            except Exception as exc:
                logger.error("Unexpected error in scan loop: {}", exc)

            await asyncio.sleep(self._settings.check_interval)

    async def _run_scan(self) -> ScanSummary:
        """Execute a single scan cycle across all products and sites."""
        self._scan_count += 1
        started = utcnow()
        logger.info("▶ Scan #{} started", self._scan_count)

        tasks = []
        for product in self._settings.products:
            for site in self._sites:
                url = product.url_for(self._retailer_name(site))
                if not url:
                    continue
                tasks.append(site._timed_check(url, product.name))

        results: list[SiteResult] = []
        raw = await asyncio.gather(*tasks, return_exceptions=True)
        for item in raw:
            if isinstance(item, SiteResult):
                results.append(item)
            elif isinstance(item, Exception):
                logger.error("Gather exception: {}", item)

        summary = ScanSummary(
            scan_id=self._scan_count,
            started_at=started,
            finished_at=utcnow(),
            results=results,
        )
        logger.info(
            "◀ Scan #{} done in {:.2f}s — {} results, {} in-stock",
            self._scan_count, summary.duration,
            len(results), len(summary.in_stock_results),
        )
        return summary

    async def _handle_notifications(self, summary: ScanSummary) -> None:
        """Dispatch notifications for new in-stock transitions only."""
        new_in_stock = [
            r for r in summary.results if self._state_tracker.is_new_in_stock(r)
        ]

        if not new_in_stock:
            return

        for result in new_in_stock:
            logger.info(
                "🎮 IN STOCK: {} — {} @ {}",
                result.website, result.product_name, result.price,
            )

            # Desktop notification (sync, fast)
            if self._settings.desktop_notifications:
                try:
                    send_desktop_notification(result)
                except Exception as exc:
                    logger.error("[Desktop] {}", exc)

            # Telegram (async)
            if self._settings.telegram_configured:
                try:
                    await self._telegram.send(result)
                except Exception as exc:
                    logger.error("[Telegram] {}", exc)

            # Browser launch (once per URL)
            if self._settings.open_browser:
                await self._launcher.open_if_new_async(result)

        # Alarm (starts for first in-stock, waits for ENTER)
        if new_in_stock and self._settings.play_sound:
            self._alarm.start()
            asyncio.create_task(self._alarm.wait_for_enter_async())

    @staticmethod
    def _retailer_name(site: BaseSite) -> RetailerName:
        """Map a site instance to its RetailerName enum value."""
        mapping = {
            "Amazon": RetailerName.AMAZON,
            "Flipkart": RetailerName.FLIPKART,
            "Blinkit": RetailerName.BLINKIT,
            "Croma": RetailerName.CROMA,
            "VijaySales": RetailerName.VIJAY_SALES,
        }
        return mapping.get(site.name, RetailerName.AMAZON)

    @property
    def last_summary(self) -> Optional[ScanSummary]:
        """Return the most recently completed ScanSummary."""
        return self._last_summary

    async def shutdown(self) -> None:
        """Gracefully shut down all subsystems."""
        self._alarm.stop()
        await self._telegram.close()
        for site in self._sites:
            try:
                await site.close()
            except Exception:
                pass
        await self._pool.shutdown()
        await self._db.close()
        logger.info("Scheduler shut down cleanly")
