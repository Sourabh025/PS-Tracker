"""
main.py - CLI entry point for PS5 Stock Tracker.

Displays a live terminal dashboard using Rich, orchestrates the async
scheduler, and handles graceful shutdown on Ctrl+C.
"""
from __future__ import annotations

import asyncio
import signal
import sys
from datetime import datetime
from typing import Optional

from loguru import logger
from rich.align import Align
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from logger import setup_logging
from models import ScanSummary, StockStatus
from scheduler import Scheduler
from settings import load_settings
from utils.time import format_timestamp

console = Console()


# ---------------------------------------------------------------------------
# Dashboard rendering
# ---------------------------------------------------------------------------


def build_dashboard(
    summary: Optional[ScanSummary],
    scan_count: int,
    settings_pincode: str,
) -> Panel:
    """
    Build a Rich Panel containing the terminal dashboard table.

    Args:
        summary: The most recent scan summary (None on the first run).
        scan_count: Total number of completed scans.
        settings_pincode: Configured delivery pincode.

    Returns:
        A Rich Panel ready to be rendered.
    """
    title = Text("🎮  PS5 Stock Tracker", style="bold magenta")

    # Header info
    now_str = format_timestamp(datetime.now())
    scan_str = f"Scan #{scan_count}" if scan_count > 0 else "Waiting for first scan…"

    if summary:
        duration_str = f"{summary.duration:.2f}s"
        scan_time_str = format_timestamp(summary.started_at)
    else:
        duration_str = "—"
        scan_time_str = "—"

    table = Table(
        show_header=True,
        header_style="bold cyan",
        border_style="dim",
        expand=True,
    )
    table.add_column("Retailer", style="bold white", width=14)
    table.add_column("Product", style="white")
    table.add_column("Status", justify="center", width=10)
    table.add_column("Price", style="yellow", width=12)
    table.add_column("Delivery", style="green")
    table.add_column("Latency", justify="right", width=8)

    if summary:
        # Group results by retailer for display
        seen: set[tuple[str, str]] = set()
        for result in sorted(summary.results, key=lambda r: (r.website, r.product_name)):
            key = (result.website, result.product_name)
            if key in seen:
                continue
            seen.add(key)

            status_icon = result.status_icon
            if result.status == StockStatus.IN_STOCK:
                row_style = "bold green"
            elif result.status == StockStatus.ERROR:
                row_style = "red"
            else:
                row_style = ""

            table.add_row(
                result.website,
                result.product_name[:35] + ("…" if len(result.product_name) > 35 else ""),
                status_icon,
                result.price or "—",
                (result.delivery or "—")[:30],
                f"{result.latency:.1f}s",
                style=row_style,
            )
    else:
        table.add_row("—", "Initialising…", "⏳", "—", "—", "—")

    footer = (
        f"\n  📍 Pincode: {settings_pincode}  │  "
        f"🕐 Now: {now_str}  │  "
        f"🔄 {scan_str}  │  "
        f"⚡ Last scan: {scan_time_str}  │  "
        f"⏱ Duration: {duration_str}"
    )

    footer_text = Text(footer, style="dim")
    content = Align.left(table)

    return Panel(
        content,
        title=title,
        subtitle=footer_text,
        border_style="magenta",
        padding=(0, 1),
    )


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


async def _run(settings) -> None:
    """Main async runner."""
    scheduler = Scheduler(settings)
    loop = asyncio.get_running_loop()

    def _shutdown_handler(*_) -> None:
        logger.info("Shutdown signal received")
        for task in asyncio.all_tasks(loop):
            task.cancel()

    # Register SIGINT / SIGTERM handlers
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _shutdown_handler)
        except NotImplementedError:
            pass  # Windows doesn't support add_signal_handler

    await scheduler.start()

    with Live(
        build_dashboard(None, 0, settings.pincode),
        console=console,
        refresh_per_second=1,
        screen=False,
    ) as live:
        scan_count = 0

        async def _scan_loop() -> None:
            nonlocal scan_count
            import asyncio as _asyncio
            check_interval = settings.check_interval
            while True:
                summary = await scheduler._run_scan()
                scan_count += 1
                scheduler._last_summary = summary
                await scheduler._handle_notifications(summary)
                await scheduler._db.insert_results(summary.results)

                live.update(
                    build_dashboard(summary, scan_count, settings.pincode)
                )
                await _asyncio.sleep(check_interval)

        try:
            await _scan_loop()
        except asyncio.CancelledError:
            pass
        finally:
            live.update(
                Panel(
                    "[bold yellow]Shutting down…[/bold yellow]",
                    border_style="yellow",
                )
            )

    await scheduler.shutdown()
    console.print("[bold green]✅ PS5 Stock Tracker stopped cleanly.[/bold green]")


def main() -> None:
    """CLI entry point."""
    try:
        settings = load_settings()
    except Exception as exc:
        console.print(f"[bold red]Configuration error:[/bold red] {exc}")
        sys.exit(1)

    setup_logging(settings.log_level, settings.log_dir)

    console.print(
        Panel(
            "[bold magenta]🎮 PS5 Stock Tracker[/bold magenta]\n"
            f"Monitoring [cyan]{len(settings.products)}[/cyan] products "
            f"every [cyan]{settings.check_interval}s[/cyan]\n"
            f"Pincode: [cyan]{settings.pincode}[/cyan] | "
            f"Headless: [cyan]{settings.headless}[/cyan] | "
            f"Telegram: [cyan]{'✅' if settings.telegram_configured else '❌'}[/cyan]",
            border_style="magenta",
        )
    )

    try:
        asyncio.run(_run(settings))
    except KeyboardInterrupt:
        console.print("\n[bold yellow]Interrupted by user.[/bold yellow]")


if __name__ == "__main__":
    main()
