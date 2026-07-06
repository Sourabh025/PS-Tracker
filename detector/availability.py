"""
detector/availability.py - Multi-signal stock availability detector.

Does NOT rely on page title. Instead combines multiple text-based signals
to determine stock status with high confidence.
"""
from __future__ import annotations

import re
from typing import Optional

from models import StockStatus
from constants import IN_STOCK_SIGNALS, OUT_OF_STOCK_SIGNALS


class AvailabilityDetector:
    """
    Determine product availability from page text using layered signal matching.

    The detector applies signals in priority order:
    1. Strong OUT_OF_STOCK signals → immediately returns OUT_OF_STOCK.
    2. Strong IN_STOCK signals → returns IN_STOCK.
    3. No signals matched → returns UNKNOWN.

    This conservative approach avoids false positives (thinking it's in stock
    when it isn't).

    Usage::

        detector = AvailabilityDetector(page_text)
        status = detector.detect()
        print(detector.matched_signal)
    """

    def __init__(self, text: str) -> None:
        """
        Args:
            text: Normalised full-page visible text (whitespace collapsed).
        """
        self._text = text.lower()
        self._matched_signal: Optional[str] = None
        self._matched_category: Optional[str] = None

    @property
    def matched_signal(self) -> str:
        """The signal phrase that determined the outcome, or empty string."""
        return self._matched_signal or ""

    def _matches(self, signals: list[str]) -> Optional[str]:
        """Return the first signal pattern that matches the page text."""
        for signal in signals:
            try:
                if re.search(signal, self._text, re.IGNORECASE):
                    return signal
            except re.error:
                # Fallback to substring match if regex is invalid
                if signal.lower() in self._text:
                    return signal
        return None

    def detect(self) -> StockStatus:
        """
        Run the detection pipeline and return a :class:`~models.StockStatus`.

        Priority: OUT_OF_STOCK signals are checked first to avoid false
        positives (e.g. pages that say "Currently unavailable — Add to
        wishlist" contain both OOS and "add" text).
        """
        # -- Step 1: Strong out-of-stock signals --
        oos_match = self._matches(OUT_OF_STOCK_SIGNALS)
        if oos_match:
            # Check if a stronger in-stock signals ALSO present
            # (e.g. "Buy Now" and "Out of Stock" both on the page → OOS wins)
            self._matched_signal = oos_match
            self._matched_category = "out_of_stock"
            return StockStatus.OUT_OF_STOCK

        # -- Step 2: In-stock signals --
        in_stock_match = self._matches(IN_STOCK_SIGNALS)
        if in_stock_match:
            self._matched_signal = in_stock_match
            self._matched_category = "in_stock"
            return StockStatus.IN_STOCK

        # -- Step 3: No definitive signal --
        self._matched_signal = None
        return StockStatus.UNKNOWN

    def explain(self) -> dict:
        """Return a diagnostic dict for debugging/logging purposes."""
        return {
            "text_sample": self._text[:200],
            "matched_signal": self._matched_signal,
            "matched_category": self._matched_category,
        }
