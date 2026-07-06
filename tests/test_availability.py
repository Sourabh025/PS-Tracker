"""tests/test_availability.py - Tests for the AvailabilityDetector."""
from __future__ import annotations

import pytest

from detector.availability import AvailabilityDetector
from models import StockStatus


class TestAvailabilityDetector:

    def test_detects_in_stock_from_add_to_cart(self):
        text = "PlayStation 5 Slim Disc Edition — Add to Cart — Free Delivery"
        detector = AvailabilityDetector(text)
        assert detector.detect() == StockStatus.IN_STOCK
        assert "add to cart" in detector.matched_signal.lower()

    def test_detects_in_stock_from_buy_now(self):
        detector = AvailabilityDetector("Buy Now | Free delivery tomorrow")
        assert detector.detect() == StockStatus.IN_STOCK

    def test_detects_in_stock_from_ships_in(self):
        detector = AvailabilityDetector("This item ships in 2–3 days.")
        assert detector.detect() == StockStatus.IN_STOCK

    def test_detects_in_stock_from_delivery_tomorrow(self):
        detector = AvailabilityDetector("Delivery Tomorrow by 10 PM")
        assert detector.detect() == StockStatus.IN_STOCK

    def test_detects_out_of_stock_currently_unavailable(self):
        detector = AvailabilityDetector("Currently unavailable. We don't know when or if this item will be back in stock.")
        assert detector.detect() == StockStatus.OUT_OF_STOCK

    def test_detects_out_of_stock_sold_out(self):
        detector = AvailabilityDetector("Sold Out — Join the waitlist to be notified.")
        assert detector.detect() == StockStatus.OUT_OF_STOCK

    def test_detects_out_of_stock_notify_me(self):
        detector = AvailabilityDetector("Notify Me when this item is back in stock.")
        assert detector.detect() == StockStatus.OUT_OF_STOCK

    def test_oos_wins_over_mixed_signals(self):
        """Out of stock text should override 'add' text appearing elsewhere on page."""
        text = "Currently unavailable. Customers who viewed this also bought — Add to Wishlist"
        detector = AvailabilityDetector(text)
        assert detector.detect() == StockStatus.OUT_OF_STOCK

    def test_returns_unknown_for_empty_text(self):
        detector = AvailabilityDetector("")
        assert detector.detect() == StockStatus.UNKNOWN

    def test_returns_unknown_for_unrelated_text(self):
        detector = AvailabilityDetector("PlayStation 5 — Product description, features, specifications.")
        assert detector.detect() == StockStatus.UNKNOWN

    def test_case_insensitive_matching(self):
        detector = AvailabilityDetector("ADD TO CART — FREE SHIPPING")
        assert detector.detect() == StockStatus.IN_STOCK

    def test_only_x_left_pattern(self):
        detector = AvailabilityDetector("Only 3 left in stock — order soon!")
        assert detector.detect() == StockStatus.IN_STOCK

    def test_explain_returns_dict(self):
        detector = AvailabilityDetector("Buy now while supplies last")
        detector.detect()
        info = detector.explain()
        assert "matched_signal" in info
        assert "matched_category" in info
        assert "text_sample" in info
