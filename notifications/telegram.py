"""
notifications/telegram.py - Telegram bot notification sender.

Sends rich Markdown messages to a Telegram chat when a product is in stock.
Uses the Telegram Bot API via httpx (no third-party telegram library needed).
"""
from __future__ import annotations

import asyncio
from datetime import datetime

import httpx
from loguru import logger

from exceptions import NotificationError
from models import SiteResult
from constants import TELEGRAM_MESSAGE_TEMPLATE
from settings import Settings


TELEGRAM_API_BASE = "https://api.telegram.org/bot{token}/sendMessage"


class TelegramNotifier:
    """
    Sends stock alert messages to a Telegram chat.

    Usage::

        notifier = TelegramNotifier(settings)
        await notifier.send(result)
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "TelegramNotifier":
        self._client = httpx.AsyncClient(timeout=10.0)
        return self

    async def __aexit__(self, *args) -> None:
        if self._client:
            await self._client.aclose()

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=10.0)
        return self._client

    def _format_message(self, result: SiteResult) -> str:
        """Build the Telegram message from the SiteResult."""
        return TELEGRAM_MESSAGE_TEMPLATE.format(
            website=result.website,
            product=result.product_name,
            price=result.price or "N/A",
            delivery=result.delivery or "N/A",
            time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            url=result.url,
        )

    async def send(self, result: SiteResult) -> None:
        """
        Send a Telegram notification for an in-stock result.

        Args:
            result: The SiteResult to notify about.

        Raises:
            NotificationError: If the API call fails.
        """
        if not self._settings.telegram_configured:
            logger.warning("[Telegram] Not configured — skipping notification")
            return

        message = self._format_message(result)
        url = TELEGRAM_API_BASE.format(token=self._settings.telegram_bot_token)
        payload = {
            "chat_id": self._settings.telegram_chat_id,
            "text": message,
            "parse_mode": "Markdown",
            "disable_web_page_preview": False,
        }

        try:
            client = await self._get_client()
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            logger.info(
                "[Telegram] Sent alert — site={} product={}",
                result.website, result.product_name,
            )
        except httpx.HTTPStatusError as exc:
            raise NotificationError(
                "Telegram",
                f"API replied {exc.response.status_code}: {exc.response.text}",
            ) from exc
        except Exception as exc:
            raise NotificationError("Telegram", str(exc)) from exc

    async def send_many(self, results: list[SiteResult]) -> None:
        """Send notifications for multiple in-stock results concurrently."""
        tasks = [self.send(r) for r in results]
        outcomes = await asyncio.gather(*tasks, return_exceptions=True)
        for outcome in outcomes:
            if isinstance(outcome, Exception):
                logger.error("[Telegram] Batch send error: {}", outcome)

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None
