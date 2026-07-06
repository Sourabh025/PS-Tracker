"""tests/test_site_parsers.py - Unit tests for retailer HTML parsers."""
from __future__ import annotations

from pathlib import Path

import pytest

from models import StockStatus
from settings import Settings
from sites.flipkart import FlipkartSite
from sites.vijaysales import VijaysSalesSite
from sites.croma import CromaSite
from unittest.mock import MagicMock


@pytest.fixture
def flipkart_site(settings: Settings) -> FlipkartSite:
    return FlipkartSite(MagicMock(), settings)


@pytest.fixture
def vijaysales_site(settings: Settings) -> VijaysSalesSite:
    return VijaysSalesSite(MagicMock(), settings)


class TestFlipkartParser:
    def test_legacy_button_in_stock(self, flipkart_site, flipkart_in_stock_html):
        result = flipkart_site.parse(
            flipkart_in_stock_html, "https://flipkart.com/p", "PS5"
        )
        assert result.available is True
        assert result.status == StockStatus.IN_STOCK

    def test_buy_now_text_in_stock_despite_color_oos(self, flipkart_site):
        html = """
        <html><body>
        <div>Selected Color: White Out of stock Out of stock</div>
        <div class="css-146c3p1">Buy now</div>
        <div class="_30jeq3">5,899</div>
        </body></html>
        """
        result = flipkart_site.parse(html, "https://flipkart.com/p", "DualSense")
        assert result.available is True
        assert result.status == StockStatus.IN_STOCK

    def test_true_oos_when_no_buy_action(self, flipkart_site, flipkart_out_of_stock_html):
        result = flipkart_site.parse(
            flipkart_out_of_stock_html, "https://flipkart.com/p", "PS5"
        )
        assert result.available is False
        assert result.status == StockStatus.OUT_OF_STOCK


@pytest.fixture
def croma_site(settings: Settings) -> CromaSite:
    return CromaSite(MagicMock(), settings)


class TestCromaParser:
    def test_concatenated_buy_now_add_to_cart(self, croma_site):
        html = """
        <html><body>
        <div>₹7,490.00</div>
        <div>Buy NowAdd to Cart</div>
        <div>Will be delivered by 10 July 2026.</div>
        </body></html>
        """
        result = croma_site.parse(html, "https://croma.com/p/321989", "DualSense")
        assert result.available is True
        assert result.status == StockStatus.IN_STOCK

    def test_not_available_for_pincode_overrides_buy_text(self, croma_site):
        html = """
        <html><body>
        <div>Buy NowAdd to Cart</div>
        <div>Delivery at: Bengaluru, 560067</div>
        <div>Not Available for your pincode</div>
        </body></html>
        """
        result = croma_site.parse(html, "https://croma.com/p/316841", "PS5")
        assert result.available is False
        assert result.status == StockStatus.OUT_OF_STOCK
        assert "pincode" in result.status_message.lower()

    def test_buy_text_without_delivery_is_oos(self, croma_site):
        html = """
        <html><body>
        <div>Buy NowAdd to Cart</div>
        <div>Connect to Store</div>
        </body></html>
        """
        result = croma_site.parse(html, "https://croma.com/p/316841", "PS5")
        assert result.available is False
        assert result.status == StockStatus.OUT_OF_STOCK

    def test_json_ld_in_stock_requires_delivery_promise(self, croma_site):
        html = """
        <html><body>
        <script type="application/ld+json">
        {"@type":"Product","offers":{"@type":"Offer",
         "availability":"https://schema.org/InStock","price":"7490"}}
        </script>
        <div>Buy NowAdd to Cart</div>
        </body></html>
        """
        result = croma_site.parse(html, "https://croma.com/p/1", "PS5")
        assert result.available is False
        assert result.status == StockStatus.OUT_OF_STOCK

    def test_json_ld_in_stock_with_delivery(self, croma_site):
        html = """
        <html><body>
        <script type="application/ld+json">
        {"@type":"Product","offers":{"@type":"Offer",
         "availability":"https://schema.org/InStock","price":"7490"}}
        </script>
        <div>Buy NowAdd to Cart</div>
        <div>Will be delivered by 10 July 2026.</div>
        </body></html>
        """
        result = croma_site.parse(html, "https://croma.com/p/1", "PS5")
        assert result.available is True
        assert result.status == StockStatus.IN_STOCK

    def test_access_denied_is_error(self, croma_site):
        html = "<html><head><title>Access Denied</title></head><body><h1>Access Denied</h1></body></html>"
        result = croma_site.parse(html, "https://croma.com/p/1", "PS5")
        assert result.status == StockStatus.ERROR

    def test_not_deliverable_overrides_buy_action(self, croma_site):
        html = """
        <html><body>
        <div>Buy NowAdd to Cart</div>
        <div>Delivery at: Bengaluru, 560067</div>
        <div style="color:red">Not deliverable for your pincode</div>
        </body></html>
        """
        result = croma_site.parse(html, "https://croma.com/p/1", "PS5")
        assert result.available is False
        assert result.status == StockStatus.OUT_OF_STOCK


class TestVijaySalesParser:
    def test_in_stock_from_saved_html(self, vijaysales_site):
        path = Path("/tmp/vijaysales_dualsense.html")
        if not path.exists():
            pytest.skip("saved HTML fixture not available")
        html = path.read_text(encoding="utf-8")
        result = vijaysales_site.parse(
            html,
            "https://www.vijaysales.com/p/235977/test",
            "DualSense Controller",
        )
        assert result.available is True
        assert result.status == StockStatus.IN_STOCK

    def test_visible_notify_me_is_oos(self, vijaysales_site):
        html = """
        <html><body>
        <div class="product__price">
            <button class="product__price--notify notify__btn">Notify Me</button>
        </div>
        </body></html>
        """
        result = vijaysales_site.parse(html, "https://vijaysales.com/p", "PS5")
        assert result.available is False
        assert result.status == StockStatus.OUT_OF_STOCK
