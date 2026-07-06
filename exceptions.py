"""
exceptions.py - Custom exception hierarchy for PS5 Stock Tracker.
"""
from __future__ import annotations


class PS5TrackerError(Exception):
    """Base exception for all tracker-related errors."""


class ConfigurationError(PS5TrackerError):
    """Raised when the application configuration is invalid or missing."""


class SiteError(PS5TrackerError):
    """Raised when a site check fails (network, parse, timeout, etc.)."""

    def __init__(self, site: str, message: str) -> None:
        self.site = site
        super().__init__(f"[{site}] {message}")


class BrowserError(PS5TrackerError):
    """Raised when the Playwright browser pool encounters an unrecoverable error."""


class ParseError(SiteError):
    """Raised when page content cannot be parsed or expected elements are missing."""


class TimeoutError(SiteError):
    """Raised when a site check exceeds the configured timeout."""


class NotificationError(PS5TrackerError):
    """Raised when a notification dispatch fails."""

    def __init__(self, channel: str, message: str) -> None:
        self.channel = channel
        super().__init__(f"[{channel}] {message}")


class DatabaseError(PS5TrackerError):
    """Raised when a database operation fails."""


class RetryExhaustedError(PS5TrackerError):
    """Raised when all retry attempts for an operation have been exhausted."""

    def __init__(self, operation: str, attempts: int) -> None:
        self.operation = operation
        self.attempts = attempts
        super().__init__(
            f"Operation '{operation}' failed after {attempts} attempts"
        )
