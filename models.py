"""
models.py - Core data models for PS5 Stock Tracker.

Defines the shared data structures used throughout the application.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class StockStatus(str, Enum):
    """Represents the availability state of a product at a retailer."""

    IN_STOCK = "IN_STOCK"
    OUT_OF_STOCK = "OUT_OF_STOCK"
    UNKNOWN = "UNKNOWN"
    ERROR = "ERROR"


class RetailerName(str, Enum):
    """Canonical retailer identifiers."""

    AMAZON = "Amazon"
    FLIPKART = "Flipkart"
    BLINKIT = "Blinkit"
    CROMA = "Croma"
    VIJAY_SALES = "VijaySales"


@dataclass
class Product:
    """Represents a product to be monitored across retailers."""

    name: str
    amazon: str = ""
    flipkart: str = ""
    blinkit: str = ""
    croma: str = ""
    vijaysales: str = ""

    def url_for(self, retailer: RetailerName) -> str:
        """Return the configured URL for a given retailer, or empty string."""
        mapping = {
            RetailerName.AMAZON: self.amazon,
            RetailerName.FLIPKART: self.flipkart,
            RetailerName.BLINKIT: self.blinkit,
            RetailerName.CROMA: self.croma,
            RetailerName.VIJAY_SALES: self.vijaysales,
        }
        return mapping.get(retailer, "")


@dataclass
class SiteResult:
    """
    Unified result returned by every site implementation after a stock check.

    Attributes:
        website: Human-readable retailer name.
        product_name: Name of the product checked.
        available: True if the product is currently in stock.
        status: Resolved StockStatus enum value.
        price: Scraped price string (e.g. "₹54,990"), empty if unavailable.
        delivery: Delivery estimate string, empty if not found.
        url: The product URL that was checked.
        timestamp: UTC datetime when the check completed.
        latency: Time taken for the check, in seconds.
        status_message: Human-readable details (e.g. "Only 3 left in stock").
        error: Exception message if the check failed.
    """

    website: str
    product_name: str
    available: bool
    status: StockStatus
    price: str = ""
    delivery: str = ""
    url: str = ""
    timestamp: datetime = field(default_factory=datetime.utcnow)
    latency: float = 0.0
    status_message: str = ""
    error: Optional[str] = None

    @property
    def is_error(self) -> bool:
        """True if this result represents a failed check."""
        return self.status == StockStatus.ERROR

    @property
    def status_icon(self) -> str:
        """Emoji representing the current status for terminal display."""
        icons = {
            StockStatus.IN_STOCK: "✅",
            StockStatus.OUT_OF_STOCK: "❌",
            StockStatus.UNKNOWN: "⚠️",
            StockStatus.ERROR: "🔴",
        }
        return icons.get(self.status, "❓")

    def to_dict(self) -> dict:
        """Serialize to a dict suitable for database insertion."""
        return {
            "website": self.website,
            "product_name": self.product_name,
            "available": int(self.available),
            "status": self.status.value,
            "price": self.price,
            "delivery": self.delivery,
            "url": self.url,
            "timestamp": self.timestamp.isoformat(),
            "latency": round(self.latency, 3),
            "status_message": self.status_message,
            "error": self.error or "",
        }


@dataclass
class ScanSummary:
    """
    Aggregated summary of a single scan cycle across all sites and products.

    Attributes:
        scan_id: Monotonically increasing scan index.
        started_at: UTC start time.
        finished_at: UTC finish time.
        results: All SiteResult instances from this scan.
    """

    scan_id: int
    started_at: datetime
    finished_at: Optional[datetime] = None
    results: list[SiteResult] = field(default_factory=list)

    @property
    def duration(self) -> float:
        """Total scan duration in seconds."""
        if self.finished_at is None:
            return 0.0
        return (self.finished_at - self.started_at).total_seconds()

    @property
    def in_stock_results(self) -> list[SiteResult]:
        """Filter results to only those showing availability."""
        return [r for r in self.results if r.available]

    @property
    def error_results(self) -> list[SiteResult]:
        """Filter results to only errored checks."""
        return [r for r in self.results if r.is_error]
