"""
utils/time.py - Time and datetime helpers.
"""
from __future__ import annotations

from datetime import datetime, timezone


def utcnow() -> datetime:
    """Return the current UTC datetime (timezone-aware)."""
    return datetime.now(tz=timezone.utc)


def local_now() -> datetime:
    """Return the current local datetime."""
    return datetime.now()


def format_timestamp(dt: datetime, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """Format a datetime object to a human-readable string."""
    return dt.strftime(fmt)


def elapsed_seconds(start: datetime, end: datetime | None = None) -> float:
    """
    Compute elapsed seconds between *start* and *end*.

    If *end* is None, uses the current UTC time.
    """
    if end is None:
        end = utcnow()
    delta = end - start
    return delta.total_seconds()


def seconds_to_human(seconds: float) -> str:
    """Convert a number of seconds to a friendly string like '1m 30s'."""
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes = int(seconds // 60)
    secs = int(seconds % 60)
    if minutes < 60:
        return f"{minutes}m {secs}s"
    hours = minutes // 60
    mins = minutes % 60
    return f"{hours}h {mins}m"
