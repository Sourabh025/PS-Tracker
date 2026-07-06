"""tests/test_parser.py - Tests for site-specific HTML parsing."""
from __future__ import annotations

import pytest

from settings import Settings
from models import StockStatus


@pytest.fixture
def minimal_settings():
    return Settings(pincode="560067", products=[])


class TestAmazonParse:

    def test_parse_in_stock(self, amazon_in_stock_html, minimal_settings):
        """Amazon parse should detect in-stock from availability span + add-to-cart."""
        from unittest.mock import MagicMock
        from sites.amazon import AmazonSite
        pool = MagicMock()
        site = AmazonSite(pool, minimal_settings)
        result = site.parse(amazon_in_stock_html, "https://amazon.in/p", "PS5")
        assert result.available is True
        assert result.status == StockStatus.IN_STOCK
        assert result.website == "Amazon"
        assert result.product_name == "PS5"

    def test_parse_out_of_stock(self, amazon_out_of_stock_html, minimal_settings):
        """Amazon parse should detect out-of-stock from span text."""
        from unittest.mock import MagicMock
        from sites.amazon import AmazonSite
        pool = MagicMock()
        site = AmazonSite(pool, minimal_settings)
        result = site.parse(amazon_out_of_stock_html, "https://amazon.in/p", "PS5")
        assert result.available is False
        assert result.status == StockStatus.OUT_OF_STOCK

    def test_parse_extracts_price(self, amazon_in_stock_html, minimal_settings):
        """Amazon parse should extract price from price-whole span."""
        from unittest.mock import MagicMock
        from sites.amazon import AmazonSite
        pool = MagicMock()
        site = AmazonSite(pool, minimal_settings)
        result = site.parse(amazon_in_stock_html, "https://amazon.in/p", "PS5")
        assert "54,990" in result.price

    def test_parse_extracts_delivery(self, amazon_in_stock_html, minimal_settings):
        """Amazon parse should extract delivery message."""
        from unittest.mock import MagicMock
        from sites.amazon import AmazonSite
        pool = MagicMock()
        site = AmazonSite(pool, minimal_settings)
        result = site.parse(amazon_in_stock_html, "https://amazon.in/p", "PS5")
        assert "Tomorrow" in result.delivery


class TestFlipkartParse:

    def test_parse_in_stock(self, flipkart_in_stock_html, minimal_settings):
        from unittest.mock import MagicMock
        from sites.flipkart import FlipkartSite
        pool = MagicMock()
        site = FlipkartSite(pool, minimal_settings)
        result = site.parse(flipkart_in_stock_html, "https://flipkart.com/p", "PS5")
        assert result.available is True
        assert result.status == StockStatus.IN_STOCK

    def test_parse_out_of_stock(self, flipkart_out_of_stock_html, minimal_settings):
        from unittest.mock import MagicMock
        from sites.flipkart import FlipkartSite
        pool = MagicMock()
        site = FlipkartSite(pool, minimal_settings)
        result = site.parse(flipkart_out_of_stock_html, "https://flipkart.com/p", "PS5")
        assert result.available is False
        assert result.status == StockStatus.OUT_OF_STOCK
