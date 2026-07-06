"""
constants.py - Application-wide constants for PS5 Stock Tracker.
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# Availability signal phrases
# ---------------------------------------------------------------------------
# These text fragments are searched inside page HTML to determine stock status.
# Listed by priority: IN_STOCK signals first, then OUT_OF_STOCK signals.

IN_STOCK_SIGNALS: list[str] = [
    # English generic
    "buy now",
    "add to cart",
    "add to bag",
    "in stock",
    "available",
    "order now",
    "shop now",
    "only \\d+ left",
    "only \\d+ in stock",
    "\\d+ left in stock",
    "ships in",
    "delivery by",
    "arrives by",
    "get it by",
    "get it tomorrow",
    "deliver tomorrow",
    "delivery tomorrow",
    "dispatched from",
    "fulfilled by",
    "eligible for",
    # Amazon-specific
    "add to cart",
    "1-click ordering",
    "prime delivery",
    "free delivery",
    "delivering to",
    # Flipkart-specific
    "buy now",
    "₹",                 # Price present usually implies in stock
    # Blinkit-specific
    "add",
    "minutes delivery",
    "deliver in",
    # Croma-specific
    "check pincode",
    "add to cart",
    # Vijay Sales-specific
    "buy now",
    "add to cart",
]

OUT_OF_STOCK_SIGNALS: list[str] = [
    "out of stock",
    "currently unavailable",
    "currently out of stock",
    "not available",
    "notify me",
    "coming soon",
    "sold out",
    "temporarily out of stock",
    "join waitlist",
    "join the waitlist",
    "sign up for updates",
    "we'll notify you",
    "item is unavailable",
    "unavailable in your area",
    "not serviceable",
    "delivery not available",
]

# ---------------------------------------------------------------------------
# Browser / scraping constants
# ---------------------------------------------------------------------------

USER_AGENTS: list[str] = [
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) "
        "Gecko/20100101 Firefox/133.0"
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) "
        "Version/17.4 Safari/605.1.15"
    ),
]

# Injected into every browser context to reduce automation fingerprinting.
STEALTH_INIT_SCRIPT: str = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
window.chrome = { runtime: {} };
Object.defineProperty(navigator, 'languages', { get: () => ['en-IN', 'en'] });
"""

VIEWPORTS: list[dict[str, int]] = [
    {"width": 1920, "height": 1080},
    {"width": 1440, "height": 900},
    {"width": 1366, "height": 768},
    {"width": 1280, "height": 800},
    {"width": 1600, "height": 900},
]

# ---------------------------------------------------------------------------
# Retry constants
# ---------------------------------------------------------------------------

RETRY_DELAYS_SECONDS: list[float] = [1.0, 2.0, 5.0]

# ---------------------------------------------------------------------------
# Dashboard display
# ---------------------------------------------------------------------------

DASHBOARD_SEPARATOR: str = "=" * 60

# ---------------------------------------------------------------------------
# Telegram message template
# ---------------------------------------------------------------------------

TELEGRAM_MESSAGE_TEMPLATE: str = (
    "🎮 *PS5 IN STOCK ALERT!*\n\n"
    "🛒 *Retailer:* {website}\n"
    "📦 *Product:* {product}\n"
    "💰 *Price:* {price}\n"
    "🚚 *Delivery:* {delivery}\n"
    "⏰ *Time:* {time}\n\n"
    "🔗 [Buy Now]({url})\n\n"
    "_DO NOT share this message. Stock may sell out fast!_"
)

# ---------------------------------------------------------------------------
# DB schema
# ---------------------------------------------------------------------------

DB_CREATE_TABLE_SQL: str = """
CREATE TABLE IF NOT EXISTS stock_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   TEXT    NOT NULL,
    website     TEXT    NOT NULL,
    product_name TEXT   NOT NULL,
    status      TEXT    NOT NULL,
    available   INTEGER NOT NULL,
    price       TEXT,
    delivery    TEXT,
    latency     REAL,
    status_message TEXT,
    error       TEXT,
    url         TEXT
);

CREATE INDEX IF NOT EXISTS idx_stock_events_timestamp
    ON stock_events (timestamp);

CREATE INDEX IF NOT EXISTS idx_stock_events_website
    ON stock_events (website);
"""
