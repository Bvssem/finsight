"""Money helpers: TND amounts with exactly 3 decimal places.

The Tunisian dinar divides into 1000 millimes, so every amount is handled as a
``Decimal`` quantized to 3 decimal places and persisted as BSON ``Decimal128``
(never as a float). The API wire format is a string such as ``"125.500"`` to
avoid IEEE-754 precision loss in JSON.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from bson import Decimal128

#: 1 TND = 1000 millimes -> exactly 3 fractional digits.
TND_SCALE = Decimal("0.001")

#: Upper bound for a single amount (~1 billion dinars).
MAX_AMOUNT = Decimal("999999999.999")

#: Amounts may arrive as JSON strings (preferred), integers or floats.
AmountInput = str | int | float


class InvalidAmount(ValueError):
    """Raised when an amount cannot be represented as TND with 3 decimals."""


def parse_amount(value: AmountInput) -> Decimal:
    """Parse and validate an incoming amount.

    Rules:
      * strings are the canonical format ("12.5", "12,500" is rejected);
      * integers and floats are tolerated (converted via ``str``);
      * NaN / Infinity and non-numeric input are rejected;
      * values with more than 3 significant fractional digits are rejected
        (never silently rounded — money must be exact);
      * must satisfy ``0 < amount <= 999999999.999``.

    Returns:
        The amount quantized to exactly 3 decimal places.

    Raises:
        InvalidAmount: when any rule above is violated.
    """
    if isinstance(value, bool):  # bool is an int subclass; reject explicitly
        raise InvalidAmount("amount must be a number or numeric string")

    try:
        parsed = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise InvalidAmount("amount must be a number or numeric string") from exc

    if parsed.is_nan() or parsed.is_infinite():
        raise InvalidAmount("amount must be finite")

    if parsed <= 0:
        raise InvalidAmount("amount must be strictly positive")

    if parsed > MAX_AMOUNT:
        raise InvalidAmount("amount exceeds the maximum of 999999999.999 TND")

    # Reject more than 3 fractional digits (trailing zeros such as "1.2000"
    # are fine: they do not change the value).
    if parsed != parsed.quantize(TND_SCALE):
        raise InvalidAmount("amount supports at most 3 decimal places (millimes)")

    return parsed.quantize(TND_SCALE)


def format_amount(value: Decimal) -> str:
    """Serialize an amount for API responses with exactly 3 decimals."""
    return f"{value.quantize(TND_SCALE):.3f}"


def to_decimal128(value: Decimal) -> Decimal128:
    """Persist an amount as BSON Decimal128 (quantized to 3 decimals)."""
    return Decimal128(value.quantize(TND_SCALE))


def from_decimal128(value: Decimal128 | Decimal) -> Decimal:
    """Read an amount back from storage as a ``Decimal``."""
    if isinstance(value, Decimal128):
        return value.to_decimal()
    return value
