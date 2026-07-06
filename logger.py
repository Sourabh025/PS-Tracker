"""
logger.py - Centralized Loguru logging configuration.

Sets up console and file logging with daily rotation.
"""
from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger


def setup_logging(log_level: str = "INFO", log_dir: str = "logs") -> None:
    """
    Configure Loguru with console and rotating file sinks.

    Args:
        log_level: Minimum log level (DEBUG / INFO / WARNING / ERROR / CRITICAL).
        log_dir: Directory where rotating log files are stored.
    """
    # Remove any default Loguru handler
    logger.remove()

    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # ---- Console sink ----
    logger.add(
        sys.stdout,
        level=log_level,
        colorize=True,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{line}</cyan> | "
            "<level>{message}</level>"
        ),
        enqueue=True,
    )

    # ---- File sink (daily rotation) ----
    logger.add(
        log_path / "tracker_{time:YYYY-MM-DD}.log",
        level="DEBUG",                # File always captures everything
        rotation="00:00",             # New file each midnight
        retention="14 days",
        compression="zip",
        enqueue=True,
        format=(
            "{time:YYYY-MM-DD HH:mm:ss.SSS} | "
            "{level: <8} | "
            "{name}:{line} | "
            "{message}"
        ),
    )

    logger.info("Logging initialised — level={} dir={}", log_level, log_dir)


# Re-export the configured logger so callers can just `from logger import get_logger`
def get_logger(name: str = "ps5_tracker"):
    """Return a child logger bound to *name* for structured context."""
    return logger.bind(module=name)
