"""tests/conftest.py - Shared pytest fixtures."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock

from settings import Settings


@pytest.fixture
def settings() -> Settings:
    """Return a minimal Settings instance for tests."""
    return Settings(
        pincode="560067",
        check_interval=30,
        site_timeout=15,
        headless=True,
        browser_pool_size=1,
        telegram_enabled=False,
        play_sound=False,
        open_browser=False,
        products=[],
    )


@pytest.fixture
def amazon_out_of_stock_html() -> str:
    return """
    <html><body>
    <div id="availability">
        <span class="a-size-medium a-color-state">Currently unavailable</span>
    </div>
    </body></html>
    """


@pytest.fixture
def amazon_in_stock_html() -> str:
    return """
    <html><body>
    <div id="availability"><span>In Stock</span></div>
    <span class="a-price-whole">54,990</span>
    <div id="deliveryMessageMirId">Get it by Tomorrow</div>
    <input id="add-to-cart-button" value="Add to Cart" />
    </body></html>
    """


@pytest.fixture
def flipkart_in_stock_html() -> str:
    return """
    <html><body>
    <div class="_30jeq3._16Jk6d">₹54,990</div>
    <button class="_2KpZ6l._2U9uOA._3v1-ww">Buy Now</button>
    <span class="aMaAEs span">Delivery by Tomorrow</span>
    </body></html>
    """


@pytest.fixture
def flipkart_out_of_stock_html() -> str:
    return """
    <html><body>
    <div class="_16FRp0">Sold Out</div>
    </body></html>
    """
