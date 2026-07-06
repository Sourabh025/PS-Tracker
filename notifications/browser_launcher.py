"""
notifications/browser_launcher.py - Open the product page in the default browser.

Opens the URL once per stock event (tracked by a set of already-opened URLs
to prevent duplicate tabs on repeated scans).
"""
from __future__ import annotations

import asyncio
import platform
import subprocess
import webbrowser
from typing import Set

from loguru import logger

from models import SiteResult


class BrowserLauncher:
    """
    Manages automatic browser opening for in-stock events.

    Tracks which URLs have already been opened in this session to ensure
    one tab per unique in-stock event (not one per scan).
    """

    def __init__(self) -> None:
        self._opened: Set[str] = set()

    def _open_url(self, url: str) -> bool:
        """
        Open *url* using the best available method for the current OS.

        Returns True on success, False on failure.
        """
        system = platform.system()

        # macOS: `open` command is the most reliable
        if system == "Darwin":
            try:
                subprocess.Popen(
                    ["open", url],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return True
            except Exception as e:
                logger.debug("[Browser] macOS `open` failed: {}", e)

        # Linux: `xdg-open`
        elif system == "Linux":
            try:
                subprocess.Popen(
                    ["xdg-open", url],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return True
            except Exception as e:
                logger.debug("[Browser] xdg-open failed: {}", e)

        # Windows / fallback: webbrowser module
        try:
            webbrowser.open_new_tab(url)
            return True
        except Exception as e:
            logger.debug("[Browser] webbrowser fallback failed: {}", e)

        return False

    def open_if_new(self, result: SiteResult) -> bool:
        """
        Open the product URL in the default browser if it hasn't been opened
        already during this session.

        Args:
            result: The in-stock SiteResult to open.

        Returns:
            True if the browser was opened; False if already opened or failed.
        """
        if not result.url:
            logger.warning("[Browser] No URL in result for {} — skipping", result.product_name)
            return False

        key = f"{result.website}:{result.product_name}:{result.url}"
        if key in self._opened:
            logger.debug("[Browser] Skipping already-opened: {}", result.url)
            return False

        success = self._open_url(result.url)
        if success:
            self._opened.add(key)
            logger.info(
                "[Browser] Opened — site={} url={}",
                result.website, result.url,
            )
        else:
            logger.error("[Browser] Failed to open URL: {}", result.url)

        return success

    async def open_if_new_async(self, result: SiteResult) -> bool:
        """Async wrapper — runs open_if_new in a thread pool to avoid blocking."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.open_if_new, result)

    def reset(self) -> None:
        """
        Clear tracking so URLs will be re-opened if they come back in stock
        after going out of stock.
        """
        self._opened.clear()
