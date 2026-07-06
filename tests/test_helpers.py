"""tests/test_helpers.py - Tests for utility helper functions."""
from __future__ import annotations

import pytest

from utils.helpers import (
    clean_text,
    extract_price,
    normalize_price,
    truncate,
    flatten,
    safe_get,
)


class TestCleanText:

    def test_collapses_whitespace(self):
        assert clean_text("hello   world") == "hello world"

    def test_strips_leading_trailing(self):
        assert clean_text("  hello  ") == "hello"

    def test_handles_tabs_and_newlines(self):
        assert clean_text("hello\t\nworld") == "hello world"

    def test_empty_string(self):
        assert clean_text("") == ""


class TestExtractPrice:

    def test_extracts_rupee_sign_price(self):
        assert extract_price("Price: ₹54,990") == "₹54,990"

    def test_extracts_rs_prefix(self):
        result = extract_price("Sale price Rs. 49999")
        assert "49999" in result

    def test_returns_empty_for_no_price(self):
        assert extract_price("No price available here") == ""

    def test_handles_decimal_price(self):
        result = extract_price("₹54,990.00")
        assert "54,990" in result


class TestNormalizePrice:

    def test_converts_rupee_string_to_float(self):
        assert normalize_price("₹54,990") == 54990.0

    def test_converts_rs_prefix(self):
        # 'Rs. 49999' — space after dot avoids decimal ambiguity
        assert normalize_price("Rs. 49999") == 49999.0

    def test_returns_none_for_invalid(self):
        assert normalize_price("N/A") is None

    def test_handles_decimal(self):
        assert normalize_price("₹1,290.50") == pytest.approx(1290.50)


class TestTruncate:

    def test_no_truncation_when_short(self):
        assert truncate("hello", 10) == "hello"

    def test_truncates_with_ellipsis(self):
        result = truncate("hello world", 8)
        assert len(result) == 8
        assert result.endswith("…")

    def test_custom_suffix(self):
        result = truncate("abcdefg", 5, suffix="...")
        assert result.endswith("...")


class TestFlatten:

    def test_flattens_nested_list(self):
        assert flatten([[1, 2], [3, [4, 5]]]) == [1, 2, 3, 4, 5]

    def test_flat_list_unchanged(self):
        assert flatten([1, 2, 3]) == [1, 2, 3]

    def test_empty_list(self):
        assert flatten([]) == []


class TestSafeGet:

    def test_returns_nested_value(self):
        d = {"a": {"b": {"c": 42}}}
        assert safe_get(d, "a", "b", "c") == 42

    def test_returns_default_for_missing_key(self):
        d = {"a": {}}
        assert safe_get(d, "a", "b", "c", default="N/A") == "N/A"

    def test_handles_non_dict_intermediate(self):
        d = {"a": "string"}
        assert safe_get(d, "a", "b", default=0) == 0
