"""Unit tests for the TND money helpers (app.core.money)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from bson import Decimal128

from app.core.money import (
    MAX_AMOUNT,
    format_amount,
    from_decimal128,
    parse_amount,
    to_decimal128,
)


class TestParseAmount:
    def test_string_amounts(self):
        assert parse_amount("12.5") == Decimal("12.500")
        assert parse_amount("125.500") == Decimal("125.500")
        assert parse_amount("0.001") == Decimal("0.001")  # one millime
        assert parse_amount("1000") == Decimal("1000.000")

    def test_trailing_zeros_are_accepted(self):
        assert parse_amount("1.2000") == Decimal("1.200")

    def test_numeric_json_values(self):
        assert parse_amount(12.5) == Decimal("12.500")
        assert parse_amount(7) == Decimal("7.000")

    def test_whitespace_is_stripped(self):
        assert parse_amount(" 42.123 ") == Decimal("42.123")

    def test_more_than_three_decimals_rejected(self):
        with pytest.raises(ValueError, match="3 decimal places"):
            parse_amount("1.2345")

    def test_zero_and_negative_rejected(self):
        with pytest.raises(ValueError, match="strictly positive"):
            parse_amount("0")
        with pytest.raises(ValueError, match="strictly positive"):
            parse_amount("0.000")
        with pytest.raises(ValueError, match="strictly positive"):
            parse_amount("-5.000")

    def test_over_maximum_rejected(self):
        with pytest.raises(ValueError, match="maximum"):
            parse_amount(str(MAX_AMOUNT + Decimal("0.001")))

    def test_non_numeric_rejected(self):
        with pytest.raises(ValueError, match="number or numeric string"):
            parse_amount("abc")
        with pytest.raises(ValueError, match="number or numeric string"):
            parse_amount("12,500")  # comma is not a decimal separator

    def test_nan_and_infinity_rejected(self):
        with pytest.raises(ValueError, match="finite"):
            parse_amount("NaN")
        with pytest.raises(ValueError, match="finite"):
            parse_amount("Infinity")

    def test_boolean_rejected(self):
        with pytest.raises(ValueError, match="number or numeric string"):
            parse_amount(True)  # type: ignore[arg-type]


class TestFormatAmount:
    def test_always_three_decimals(self):
        assert format_amount(Decimal("12.5")) == "12.500"
        assert format_amount(Decimal("0.001")) == "0.001"
        assert format_amount(Decimal("999999999.999")) == "999999999.999"


class TestDecimal128RoundTrip:
    def test_round_trip_preserves_value_and_scale(self):
        original = parse_amount("1234.567")
        stored = to_decimal128(original)
        assert isinstance(stored, Decimal128)
        assert from_decimal128(stored) == Decimal("1234.567")
        assert format_amount(from_decimal128(stored)) == "1234.567"
