"""
detector/parser.py - Site-agnostic HTML parsing utilities for stock detection.

Provides structured extraction helpers so each site implementation can call
into a common parsing layer for price, delivery, and signal extraction.
"""
from __future__ import annotations

import re
from typing import Optional

from bs4 import BeautifulSoup

from utils.helpers import clean_text, extract_price
from utils.html import make_soup, page_text, find_text, contains_any


class PageParser:
    """
    Encapsulates parsed page state and provides targeted extraction methods.

    Usage::

        parser = PageParser(html)
        price = parser.find_price(["span.price", ".amount"])
        delivery = parser.find_delivery(["div.delivery"])
        has_add_btn = parser.has_button("Add to Cart")
    """

    def __init__(self, html: str) -> None:
        self._html = html
        self._soup: BeautifulSoup = make_soup(html)
        self._full_text: str = page_text(self._soup)

    @property
    def full_text(self) -> str:
        """All visible page text, whitespace-normalised."""
        return self._full_text

    @property
    def soup(self) -> BeautifulSoup:
        """Parsed BeautifulSoup tree."""
        return self._soup

    def find_price(self, selectors: list[str]) -> str:
        """
        Attempt to extract a price from the given CSS selectors.
        Falls back to regex extraction from the full page text.
        """
        for sel in selectors:
            tag = self._soup.select_one(sel)
            if tag:
                text = tag.get_text(strip=True)
                if text and re.search(r"[\d,]+", text):
                    # Ensure it starts with ₹
                    if not text.startswith("₹"):
                        text = f"₹{text.lstrip('Rs. ').lstrip('₹')}"
                    return clean_text(text)
        # Regex fallback on full page text
        return extract_price(self._full_text)

    def find_delivery(self, selectors: list[str]) -> str:
        """Extract a delivery estimate string from the given selectors."""
        for sel in selectors:
            tag = self._soup.select_one(sel)
            if tag:
                text = tag.get_text(strip=True)
                if text:
                    return clean_text(text)
        return ""

    def has_button(self, *labels: str) -> bool:
        """
        Return True if the page contains a button or link with one of the
        given text labels (case-insensitive substring match).
        """
        buttons = self._soup.find_all(["button", "a", "input"])
        for btn in buttons:
            text = btn.get_text(strip=True).lower()
            for label in labels:
                if label.lower() in text:
                    return True
        return False

    def has_text_any(self, phrases: list[str]) -> bool:
        """
        Return True if any phrase exists in the full page text.
        Phrases are treated as regex patterns.
        """
        return contains_any(self._full_text, phrases)

    def meta_title(self) -> str:
        """Return the page <title> tag content."""
        tag = self._soup.find("title")
        return tag.get_text(strip=True) if tag else ""

    def structured_data(self) -> Optional[str]:
        """Return the first application/ld+json script block, if any."""
        script = self._soup.find("script", {"type": "application/ld+json"})
        if script:
            return script.get_text(strip=True)
        return None
