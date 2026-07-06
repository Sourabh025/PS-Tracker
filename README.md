# PS5 Stock Tracker 🎮

A production-quality, fully async Python application that monitors PlayStation 5 availability across major Indian retailers and sends instant multi-channel notifications when stock is detected.

---

## Features

- 🔄 **Concurrent scanning** of 5 retailers simultaneously (< 10s per cycle)
- 📲 **Telegram notification** with price, delivery, and direct buy link
- 🔔 **Desktop (OS-level) notification** via plyer
- 🔊 **Continuous alarm** until you press ENTER
- 🌐 **Auto-opens product page** in your browser on detection
- 🗄️ **SQLite history** for future analytics
- 📊 **Live terminal dashboard** with Rich
- 🔁 **State-change deduplication** — notifies only on transition, not every scan
- 🧩 **Extensible** — adding a new retailer = one new file

---

## Supported Retailers

| Retailer   | Pincode Support | Notes |
|------------|----------------|-------|
| Amazon     | Via IP/geo | Login required for reliable pincode |
| Flipkart   | Via IP/geo | Login required for reliable pincode |
| Blinkit    | Attempted | SPA — location modal |
| Croma      | ✅ Widget | Automated input |
| Vijay Sales | ✅ Widget | Automated input |

---

## Architecture

```
ps5-stock-tracker/
├── main.py              ← CLI entry + Rich terminal dashboard
├── scheduler.py         ← Async scan loop + notification dispatch
├── browser_pool.py      ← Playwright browser pool (reuse + recovery)
├── database.py          ← Async SQLite via aiosqlite
├── settings.py          ← Config loader (config.yaml + .env)
├── models.py            ← SiteResult, Product, ScanSummary dataclasses
├── exceptions.py        ← Custom exception hierarchy
├── constants.py         ← Signals, user-agents, DB schema
├── logger.py            ← Loguru setup (console + daily rotating file)
│
├── sites/               ← Retailer implementations (all inherit BaseSite)
│   ├── base.py          ← Abstract BaseSite (navigate, parse, error handling)
│   ├── amazon.py
│   ├── flipkart.py
│   ├── blinkit.py
│   ├── croma.py
│   └── vijaysales.py
│
├── detector/
│   ├── availability.py  ← Multi-signal OOS-first detection engine
│   └── parser.py        ← Reusable HTML parsing helpers
│
├── notifications/
│   ├── telegram.py      ← Telegram Bot API via httpx
│   ├── desktop.py       ← plyer native OS notifications
│   ├── sound.py         ← Looping alarm (playsound3 / OS audio / bell)
│   └── browser_launcher.py ← Open URL once per stock event
│
├── utils/
│   ├── retry.py         ← Exponential backoff (decorator + async runner)
│   ├── time.py          ← Datetime helpers
│   ├── helpers.py       ← Price extraction, text cleaning, etc.
│   └── html.py          ← BeautifulSoup helpers
│
├── tests/               ← pytest test suite
├── logs/                ← Daily rotating log files (auto-created)
├── database/            ← tracker.db (auto-created)
├── config.yaml          ← All runtime settings (commented)
└── products.yaml        ← Product URLs per retailer
```

---

## Quick Start

### 1. Clone / download

```bash
git clone https://github.com/yourname/ps5-stock-tracker.git
cd ps5-stock-tracker
```

### 2. Create a virtual environment

```bash
python3.12 -m venv .venv
source .venv/bin/activate   # macOS/Linux
# .venv\Scripts\activate    # Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Install Playwright browsers

```bash
playwright install chromium
playwright install-deps chromium   # Linux only
```

### 5. Configure environment

```bash
cp .env.example .env
# Edit .env and add your Telegram bot token + chat ID
```

### 6. Review settings

Open `config.yaml` and adjust as needed:

```yaml
pincode: "560067"         # Your delivery pincode
check_interval: 30        # Seconds between scans
headless: true            # false to see the browser
telegram_enabled: true
play_sound: true
open_browser: true
```

### 7. Run

```bash
python main.py
```

---

## Telegram Setup

1. Message **@BotFather** on Telegram → `/newbot` → follow prompts → copy the **Bot Token**
2. Start a chat with your new bot or add it to a group
3. Get your Chat ID:
   - Personal: message **@userinfobot**
   - Group: add **@getmyid_bot** to the group
4. Add to `.env`:
   ```
   TELEGRAM_BOT_TOKEN=1234567890:ABCdef...
   TELEGRAM_CHAT_ID=123456789
   ```

The notification looks like:

```
🎮 PS5 IN STOCK ALERT!

🛒 Retailer: Amazon
📦 Product: PS5 Slim Disc Edition
💰 Price: ₹54,990
🚚 Delivery: Get it by Tomorrow
⏰ Time: 2024-01-15 14:32:11

🔗 Buy Now
```

---

## Adding a New Retailer

1. Create `sites/mynewstore.py`
2. Inherit from `BaseSite`
3. Implement `initialize()`, `check_stock()`, `parse()`, `close()`
4. Register in `scheduler.py` inside `start()`
5. Add URLs to `products.yaml`

That's it. The rest (concurrency, retries, dashboard, DB, notifications) is automatic.

---

## Running Tests

```bash
pytest tests/ -v
```

Expected output:
```
tests/test_availability.py::TestAvailabilityDetector::... PASSED
tests/test_helpers.py::TestCleanText::...                 PASSED
tests/test_parser.py::TestAmazonParse::...                PASSED
tests/test_retry.py::TestRetryAsync::...                  PASSED
```

---

## Terminal Dashboard

```
╭──────── 🎮  PS5 Stock Tracker ─────────────────────────────╮
│  Retailer    Product                Status  Price     Latency│
│  ─────────────────────────────────────────────────────────  │
│  Amazon      PS5 Slim Disc Edition  ❌      —         3.2s  │
│  Flipkart    PS5 Slim Disc Edition  ❌      —         4.1s  │
│  Blinkit     PS5 Slim Disc Edition  ❌      —         2.8s  │
│  Croma       PS5 Slim Disc Edition  ❌      —         3.5s  │
│  VijaySales  PS5 Slim Disc Edition  ❌      —         2.9s  │
╰── 📍 560067 │ 🕐 2024-01-15 14:32 │ Scan #12 │ ⏱ 5.47s ───╯
```

---

## Pincode Limitations

| Retailer   | Pincode Method | Limitation |
|------------|---------------|------------|
| Amazon     | IP geolocation | Cannot set without login; shows what Amazon resolves |
| Flipkart   | IP geolocation | Same as Amazon |
| Blinkit    | Location modal | SPA attempts PIN input; may fail on modal variants |
| Croma      | Widget input   | Works via automated Playwright interaction |
| Vijay Sales | Widget input  | Works via automated Playwright interaction |

---

## Logging

Logs are written to `logs/tracker_YYYY-MM-DD.log` (daily rotation, 14-day retention).

Console output level is controlled by `log_level` in `config.yaml`.

---

## Database Schema

```sql
stock_events (
  id, timestamp, website, product_name,
  status, available, price, delivery,
  latency, status_message, error, url
)
```

Use any SQLite browser or Python to query history:

```python
import sqlite3
con = sqlite3.connect("database/tracker.db")
rows = con.execute("SELECT * FROM stock_events WHERE available=1").fetchall()
```

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `playwright install` fails | Run `playwright install-deps` first (Linux) |
| Telegram not sending | Check bot token, chat ID, and that you messaged the bot first |
| All sites return ERROR | Check internet connection; try `headless: false` |
| `playsound3` fails | On Linux install `libgstreamer`/`pulseaudio`; on macOS it uses `afplay` |
| Browser crashes immediately | Downgrade to `playwright install chromium --with-deps` |
| Amazon shows wrong location | Expected — Amazon requires login for pincode personalisation |

---

## Future Roadmap

- [ ] Email notifications (SMTP)
- [ ] Webhook support (Discord, Slack)
- [ ] Price history charts
- [ ] REST API for status queries
- [ ] Docker container with pre-configured Chromium
- [ ] LLM-assisted page parsing for resilience against layout changes
- [ ] PS5 accessories monitoring (headsets, charging docks)
- [ ] CAPTCHA detection and backoff
- [ ] Proxy rotation support

---

## Disclaimer

This tool is for **personal use only** to receive stock availability notifications. It does **not** automate purchases, does not add to cart, and does not interact with checkout flows. Use responsibly and respect retailers' Terms of Service.
