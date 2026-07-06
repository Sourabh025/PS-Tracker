"""
browser_pool.py - Playwright browser pool manager.

Maintains a pool of reusable browser contexts for concurrent scraping.
Each context is pre-configured with a random user-agent and viewport.
Handles graceful restarts if a browser context crashes.
"""
from __future__ import annotations

import asyncio
import random
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

from loguru import logger
from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    async_playwright,
)

from constants import USER_AGENTS, VIEWPORTS, STEALTH_INIT_SCRIPT
from exceptions import BrowserError


class BrowserContext_:
    """A wrapper around a Playwright BrowserContext with metadata."""

    def __init__(self, context: BrowserContext, index: int) -> None:
        self.context = context
        self.index = index
        self._in_use = False

    async def new_page(self) -> Page:
        """Open a new page inside this context."""
        return await self.context.new_page()

    async def close(self) -> None:
        await self.context.close()


class BrowserPool:
    """
    Manages a pool of Playwright browser contexts for concurrent scraping.

    Contexts are pre-created at startup and reused across scans to avoid
    the overhead of launching a new browser per check. If a context crashes,
    it is automatically replaced.

    Usage::

        pool = BrowserPool(headless=True, pool_size=3)
        await pool.start()

        async with pool.acquire() as page:
            await page.goto("https://example.com")

        await pool.shutdown()
    """

    def __init__(self, headless: bool = True, pool_size: int = 3) -> None:
        self._headless = headless
        self._pool_size = pool_size
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._contexts: list[BrowserContext_] = []
        self._semaphore: Optional[asyncio.Semaphore] = None
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        """Launch Playwright, start Chromium, and pre-create the context pool."""
        try:
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=self._headless,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--disable-dev-shm-usage",
                    "--no-sandbox",
                ],
            )
            self._semaphore = asyncio.Semaphore(self._pool_size)

            for i in range(self._pool_size):
                ctx = await self._create_context(i)
                self._contexts.append(ctx)

            logger.info(
                "Browser pool started — headless={} pool_size={}",
                self._headless,
                self._pool_size,
            )
        except Exception as exc:
            raise BrowserError(f"Failed to start browser pool: {exc}") from exc

    async def _create_context(self, index: int) -> BrowserContext_:
        """Create and return a new browser context with randomised fingerprint."""
        if self._browser is None:
            raise BrowserError("Browser not started")

        ua = random.choice(USER_AGENTS)
        viewport = random.choice(VIEWPORTS)

        context = await self._browser.new_context(
            user_agent=ua,
            viewport=viewport,
            locale="en-IN",
            timezone_id="Asia/Kolkata",
            extra_http_headers={
                "Accept-Language": "en-IN,en;q=0.9",
                "Accept": (
                    "text/html,application/xhtml+xml,application/xml;"
                    "q=0.9,image/avif,image/webp,*/*;q=0.8"
                ),
                "sec-ch-ua": '"Chromium";v="131", "Not_A Brand";v="24"',
                "sec-ch-ua-mobile": "?0",
            },
        )
        await context.add_init_script(STEALTH_INIT_SCRIPT)

        # Block heavy resources to speed up page loads (skip Croma — Akamai flags it)
        async def _route_handler(route) -> None:
            if "croma.com" in route.request.url:
                await route.continue_()
                return
            if route.request.resource_type in ("image", "font", "media"):
                await route.abort()
                return
            await route.continue_()

        await context.route("**/*", _route_handler)

        logger.debug("Created browser context index={} ua={}", index, ua[:40])
        return BrowserContext_(context, index)

    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[Page]:
        """
        Acquire a context from the pool, open a page, yield it, then close the
        page when done. Automatically recovers from crashed contexts.

        Yields:
            A Playwright Page object ready for navigation.
        """
        if self._semaphore is None:
            raise BrowserError("Browser pool not started. Call start() first.")

        async with self._semaphore:
            ctx_wrapper = await self._get_healthy_context()
            page: Optional[Page] = None
            try:
                page = await ctx_wrapper.new_page()
                yield page
            except Exception:
                # Mark context as potentially broken; replace it on next use
                await self._replace_context(ctx_wrapper)
                raise
            finally:
                if page is not None:
                    try:
                        await page.close()
                    except Exception:
                        pass

    async def _get_healthy_context(self) -> BrowserContext_:
        """Return any available context (round-robin simple selection)."""
        async with self._lock:
            # Try to find a context that isn't in use
            for ctx in self._contexts:
                if not ctx._in_use:
                    ctx._in_use = True
                    return ctx
            # Fallback: return first context
            self._contexts[0]._in_use = True
            return self._contexts[0]

    async def _replace_context(self, old_ctx: BrowserContext_) -> None:
        """Replace a crashed context with a fresh one."""
        logger.warning("Replacing crashed browser context index={}", old_ctx.index)
        try:
            await old_ctx.close()
        except Exception:
            pass
        async with self._lock:
            try:
                idx = self._contexts.index(old_ctx)
                new_ctx = await self._create_context(old_ctx.index)
                self._contexts[idx] = new_ctx
            except ValueError:
                pass

    async def shutdown(self) -> None:
        """Close all contexts and the browser process."""
        for ctx in self._contexts:
            try:
                await ctx.close()
            except Exception:
                pass
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()
        logger.info("Browser pool shut down")
