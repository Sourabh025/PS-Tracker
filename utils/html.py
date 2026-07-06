"""
utils/html.py - HTML scraping utilities built on BeautifulSoup.
"""
from __future__ import annotations

import re
from typing import Optional

from bs4 import BeautifulSoup, Tag


def make_soup(html: str, parser: str = "lxml") -> BeautifulSoup:
    """
    Parse raw HTML into a BeautifulSoup object.

    Falls back to 'html.parser' if lxml is unavailable.
    """
    try:
        return BeautifulSoup(html, parser)
    except Exception:
        return BeautifulSoup(html, "html.parser")


def find_text(
    soup: BeautifulSoup,
    *selectors: str,
    default: str = "",
) -> str:
    """
    Attempt each CSS selector in order and return the first match's text.

    Args:
        soup: Parsed page.
        *selectors: CSS selectors to try in sequence.
        default: Value returned if nothing is found.
    """
    for sel in selectors:
        tag = soup.select_one(sel)
        if tag and tag.get_text(strip=True):
            return tag.get_text(strip=True)
    return default


def find_all_text(soup: BeautifulSoup, selector: str) -> list[str]:
    """Return the stripped text of every element matching *selector*."""
    return [
        tag.get_text(strip=True)
        for tag in soup.select(selector)
        if tag.get_text(strip=True)
    ]


def page_text(soup: BeautifulSoup) -> str:
    """Return all visible text from a page, joined with spaces."""
    return " ".join(soup.get_text(separator=" ", strip=True).split())


def contains_any(text: str, phrases: list[str], flags: int = re.IGNORECASE) -> bool:
    """
    Return True if *text* contains any phrase in *phrases* (case-insensitive).

    Phrases are treated as regex patterns so callers can use \\d+ etc.
    """
    for phrase in phrases:
        if re.search(phrase, text, flags):
            return True
    return False


def extract_attr(soup: BeautifulSoup, selector: str, attr: str) -> str:
    """Extract an HTML attribute value from the first matching element."""
    tag: Optional[Tag] = soup.select_one(selector)
    if tag is None:
        return ""
    val = tag.get(attr, "")
    return str(val).strip() if val else ""


def remove_tags(html: str, *tags: str) -> str:
    """
    Remove specified HTML tags and their contents from raw HTML.

    Useful for stripping scripts, styles before text extraction.
    """
    soup = make_soup(html)
    for tag_name in tags:
        for tag in soup.find_all(tag_name):
            tag.decompose()
    return str(soup)
