"""Receipt text parser — pure functions, no I/O.

Turns raw OCR text from a Tunisian/French receipt into structured fields:
merchant name, date and total amount (TND, millimes). Every heuristic is
deliberately conservative: each field may be ``None`` and the scan ``status``
reports how much was understood, so the mobile app can always fall back to
manual entry ("parsed" >= 2 fields, "partial" = 1, otherwise "unparsed").
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from app.core.money import MAX_AMOUNT, TND_SCALE, InvalidAmount, parse_amount

#: Lines announcing the grand total (French receipts; "TTC" = VAT included).
_TOTAL_LINE_RE = re.compile(
    r"(?:net\s+\u00e0\s+payer|\u00e0\s+payer|a\s+payer|montant|total)",
    re.IGNORECASE,
)

#: A plausible money token: "45.500", "45,5", "1 250,500" (French thousands
#: space, ASCII space or NBSP), "1250". Currency markers are ignored.
_AMOUNT_RE = re.compile(r"(\d{1,3}(?:[ \u00a0]\d{3}){1,2}[.,]\d{1,3}|\d{1,9}[.,]\d{1,3}|\d{1,9})")

#: Date layouts seen on Tunisian receipts, most specific first.
_DATE_PATTERNS: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), ("year", "month", "day")),
    (re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b"), ("day", "month", "year")),
    (re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2})\b"), ("day", "month", "year2")),
)

MAX_TEXT_LENGTH = 4000
MAX_MERCHANT_LENGTH = 100


@dataclass(frozen=True, slots=True)
class ParsedReceipt:
    """Structured fields extracted from a receipt, with a confidence status."""

    merchant: str | None
    date: datetime | None
    amount: Decimal | None
    status: str


def _to_amount(token: str) -> Decimal | None:
    """Normalize an OCR money token to a TND Decimal (3 decimals), or None."""
    cleaned = token.replace("\u00a0", "").replace(" ", "").replace(",", ".")
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        return None
    if value <= 0 or value > MAX_AMOUNT:
        return None
    return value.quantize(TND_SCALE)


def _line_amounts(line: str) -> list[Decimal]:
    return [
        amount for amount in (_to_amount(m.group(1)) for m in _AMOUNT_RE.finditer(line)) if amount
    ]


def _looks_like_keyword_or_number(line: str) -> bool:
    """True for lines that cannot be a merchant name (dates, totals, numbers)."""
    if _TOTAL_LINE_RE.search(line):
        return True
    if any(pattern.search(line) for pattern, _ in _DATE_PATTERNS):
        return True
    letters = sum(char.isalpha() for char in line)
    return letters < 2


def _extract_merchant(lines: list[str]) -> str | None:
    """First plausible merchant line: the shop name sits at the top."""
    for line in lines:
        if len(line) < 3 or _looks_like_keyword_or_number(line):
            continue
        return line[:MAX_MERCHANT_LENGTH]
    return None


def _extract_date(text: str) -> datetime | None:
    """First valid calendar date in the text (2-digit years -> 20YY)."""
    best: tuple[int, datetime] | None = None
    for pattern, order in _DATE_PATTERNS:
        for match in pattern.finditer(text):
            parts = dict(zip(order, match.groups(), strict=False))
            try:
                year = int(parts["year"]) if "year" in parts else 2000 + int(parts["year2"])
                date = datetime(year, int(parts["month"]), int(parts["day"]), tzinfo=UTC)
            except ValueError:
                continue
            if best is None or match.start() < best[0]:
                best = (match.start(), date)
            break  # first match of this pattern is enough
    return best[1] if best else None


def _extract_amount(lines: list[str]) -> Decimal | None:
    """Grand total: prefer TTC/"à payer" lines, then plain total lines.

    Receipts print line items first and the grand total last, so the LAST
    keyword line wins within a priority class. Without any keyword, fall back
    to the largest amount found (line items never exceed their total).
    """
    best: tuple[int, int, Decimal] | None = None  # (priority, position, amount)
    overall_max: Decimal | None = None
    for position, line in enumerate(lines):
        amounts = _line_amounts(line)
        if not amounts:
            continue
        line_max = max(amounts)
        overall_max = line_max if overall_max is None else max(overall_max, line_max)
        if _TOTAL_LINE_RE.search(line):
            priority = 2 if ("ttc" in line.lower() or "payer" in line.lower()) else 1
            candidate = (priority, position, line_max)
            # Same or higher priority and further down the receipt wins.
            if best is None or candidate[:2] >= best[:2]:
                best = candidate
    if best is not None:
        return best[2]
    return overall_max


def parse_receipt_text(text: str) -> ParsedReceipt:
    """Parse raw OCR text into (merchant, date, amount) with a status.

    The status drives the mobile UI: "parsed" fields can prefill a new
    transaction, "partial" ones need manual completion, "unparsed" means the
    OCR output was unusable (the raw text is still stored for display).
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    merchant = _extract_merchant(lines)
    date = _extract_date(text)
    try:
        # Re-validate the extracted amount against the strict money rules;
        # parse_amount also rejects the zero/negative values OCR noise can
        # produce (e.g. a misread "0.000" total).
        amount = _extract_amount(lines)
        if amount is not None:
            amount = parse_amount(str(amount))
    except InvalidAmount:
        amount = None

    found = sum(field is not None for field in (merchant, date, amount))
    status = "parsed" if found >= 2 else "partial" if found == 1 else "unparsed"
    return ParsedReceipt(merchant=merchant, date=date, amount=amount, status=status)
