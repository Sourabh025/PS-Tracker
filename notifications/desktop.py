"""
notifications/desktop.py - Cross-platform desktop notification sender.

Uses plyer for OS-level native notifications (macOS, Linux, Windows).
Falls back to a terminal print if plyer is unavailable.
"""
from __future__ import annotations

from loguru import logger

from models import SiteResult


def send_desktop_notification(result: SiteResult) -> None:
    """
    Display a native OS desktop notification for an in-stock event.

    Args:
        result: The SiteResult to notify about.
    """
    title = f"🎮 PS5 IN STOCK — {result.website}!"
    message = (
        f"{result.product_name}\n"
        f"Price: {result.price or 'N/A'}\n"
        f"Delivery: {result.delivery or 'N/A'}"
    )

    try:
        from plyer import notification  # type: ignore[import]

        notification.notify(
            title=title,
            message=message,
            app_name="PS5 Stock Tracker",
            timeout=15,  # seconds before auto-dismissal (OS support varies)
        )
        logger.info(
            "[Desktop] Notification sent — site={} product={}",
            result.website, result.product_name,
        )
    except ImportError:
        # plyer not installed — log-only fallback
        logger.warning("[Desktop] plyer not installed — desktop notification skipped")
        print(f"\n🔔 {title}\n{message}\n")
    except Exception as exc:
        logger.error("[Desktop] Notification failed: {}", exc)
        print(f"\n🔔 {title}\n{message}\n")
