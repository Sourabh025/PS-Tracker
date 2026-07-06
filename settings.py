"""
settings.py - Application settings loader.

Merges config.yaml and .env into a single typed Settings dataclass.
Settings are loaded once at startup and shared across the application.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

from exceptions import ConfigurationError
from models import Product


# Load .env file (tolerates missing file gracefully)
_env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=_env_path, override=False)


@dataclass
class Settings:
    """Typed application configuration derived from config.yaml + .env."""

    # ---- Location ----
    pincode: str = "560067"

    # ---- Scan timing ----
    check_interval: int = 30
    site_timeout: int = 15

    # ---- Browser ----
    headless: bool = True
    browser_pool_size: int = 3

    # ---- Notifications ----
    telegram_enabled: bool = True
    desktop_notifications: bool = True
    play_sound: bool = True
    open_browser: bool = True

    # ---- Retry ----
    max_retries: int = 3
    retry_base_delay: float = 1.0

    # ---- Logging ----
    log_level: str = "INFO"
    log_dir: str = "logs"
    log_retention_days: int = 14

    # ---- Database ----
    database_path: str = "database/tracker.db"

    # ---- Telegram credentials (from .env) ----
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # ---- Products list ----
    products: list[Product] = field(default_factory=list)

    @property
    def telegram_configured(self) -> bool:
        """True if Telegram credentials are present and notifications enabled."""
        return (
            self.telegram_enabled
            and bool(self.telegram_bot_token)
            and bool(self.telegram_chat_id)
        )


def _load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML file and return its contents as a dict."""
    if not path.exists():
        raise ConfigurationError(f"Configuration file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return data


def _load_products(products_path: Path) -> list[Product]:
    """Parse products.yaml and return a list of Product instances."""
    if not products_path.exists():
        raise ConfigurationError(f"Products file not found: {products_path}")
    data = _load_yaml(products_path)
    raw_products: list[dict] = data.get("products", [])
    result: list[Product] = []
    for item in raw_products:
        result.append(
            Product(
                name=item.get("name", "Unknown Product"),
                amazon=item.get("amazon", ""),
                flipkart=item.get("flipkart", ""),
                blinkit=item.get("blinkit", ""),
                croma=item.get("croma", ""),
                vijaysales=item.get("vijaysales", ""),
            )
        )
    return result


def load_settings(
    config_path: str = "config.yaml",
    products_path: str = "products.yaml",
) -> Settings:
    """
    Load and merge settings from config.yaml, .env, and environment variables.

    Environment variables override config.yaml values using the PS5_ prefix.
    For example, PS5_PINCODE overrides the `pincode` key.

    Args:
        config_path: Path to the main YAML config file.
        products_path: Path to the products YAML file.

    Returns:
        A fully populated Settings instance.

    Raises:
        ConfigurationError: If required files are missing or values are invalid.
    """
    base_dir = Path(__file__).parent
    cfg = _load_yaml(base_dir / config_path)
    products = _load_products(base_dir / products_path)

    # Resolve env overrides (PS5_ prefix)
    def _env(key: str, default: Any) -> Any:
        return os.environ.get(f"PS5_{key.upper()}", cfg.get(key, default))

    def _bool(val: Any) -> bool:
        if isinstance(val, bool):
            return val
        return str(val).lower() in ("true", "1", "yes")

    settings = Settings(
        pincode=str(_env("pincode", "560067")),
        check_interval=int(_env("check_interval", 30)),
        site_timeout=int(_env("site_timeout", 15)),
        headless=_bool(_env("headless", True)),
        browser_pool_size=int(_env("browser_pool_size", 3)),
        telegram_enabled=_bool(_env("telegram_enabled", True)),
        desktop_notifications=_bool(_env("desktop_notifications", True)),
        play_sound=_bool(_env("play_sound", True)),
        open_browser=_bool(_env("open_browser", True)),
        max_retries=int(_env("max_retries", 3)),
        retry_base_delay=float(_env("retry_base_delay", 1.0)),
        log_level=str(_env("log_level", "INFO")).upper(),
        log_dir=str(_env("log_dir", "logs")),
        log_retention_days=int(_env("log_retention_days", 14)),
        database_path=str(_env("database_path", "database/tracker.db")),
        telegram_bot_token=os.environ.get("TELEGRAM_BOT_TOKEN", ""),
        telegram_chat_id=os.environ.get("TELEGRAM_CHAT_ID", ""),
        products=products,
    )

    return settings
