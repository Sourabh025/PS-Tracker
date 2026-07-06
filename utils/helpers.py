"""
utils/helpers.py - General purpose helper functions.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Optional


def clean_text(text: str) -> str:
    """
    Normalise whitespace and strip leading/trailing spaces from *text*.

    Also converts unicode punctuation to ASCII equivalents where possible.
    """
    text = unicodedata.normalize("NFKD", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_price(text: str) -> str:
    """
    Extract a price string from raw scraped text.

    Looks for Indian Rupee patterns like '₹54,990' or 'Rs. 54990'.

    Returns:
        Cleaned price string (e.g. '₹54,990'), or empty string if not found.
    """
    # Primary: Unicode Rupee sign
    match = re.search(r"₹[\s]?[\d,]+(?:\.\d{1,2})?", text)
    if match:
        return match.group(0).replace(" ", "")
    # Fallback: Rs. pattern
    match = re.search(r"Rs\.?\s*[\d,]+(?:\.\d{1,2})?", text, re.IGNORECASE)
    if match:
        cleaned = re.sub(r"\s+", "", match.group(0))
        return cleaned
    return ""


def normalize_price(price: str) -> Optional[float]:
    """
    Convert a price string like '₹54,990' or 'Rs. 49999' to a float (54990.0).
    Returns None if the price cannot be parsed.
    """
    # Remove currency symbols and prefixes, keep only digits, commas, and ONE decimal dot
    # Strip everything up to and including the last non-digit prefix character
    import re as _re
    # Find the first digit in the string
    m = _re.search(r"\d", price)
    if not m:
        return None
    # Take only the substring from first digit onward
    numeric_part = price[m.start():]
    # Remove commas (thousands separators), keep only digits and first dot
    digits = numeric_part.replace(",", "")
    # Only keep digits and the first decimal dot
    cleaned = _re.sub(r"[^\d.]", "", digits)
    # Remove extra dots (keep first only)
    parts = cleaned.split(".")
    if len(parts) > 2:
        cleaned = parts[0] + "." + "".join(parts[1:])
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def truncate(text: str, max_length: int = 80, suffix: str = "…") -> str:
    """Truncate *text* to *max_length* characters, appending *suffix* if truncated."""
    if len(text) <= max_length:
        return text
    return text[: max_length - len(suffix)] + suffix


def flatten(nested: list[Any]) -> list[Any]:
    """Recursively flatten a nested list."""
    result: list[Any] = []
    for item in nested:
        if isinstance(item, list):
            result.extend(flatten(item))
        else:
            result.append(item)
    return result


def safe_get(d: dict, *keys: str, default: Any = None) -> Any:
    """
    Safely traverse a nested dict using a sequence of keys.

    Returns *default* if any key is missing.

    Example::

        safe_get(data, "a", "b", "c", default="N/A")
    """
    current: Any = d
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key, default)
    return current
