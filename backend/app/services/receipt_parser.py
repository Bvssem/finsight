"""Receipt text parser — pure functions, no I/O.

Turns raw OCR text from a Tunisian/French receipt into structured fields:
merchant name, date, total amount and VAT (TVA), all in TND millimes. Every
heuristic is deliberately conservative: each field may be ``None`` and the
scan ``status`` reports how much was understood, so the mobile app can always
fall back to manual entry ("parsed" >= 2 fields, "partial" = 1, otherwise
"unparsed").

Each field is extracted with a *method* (keyword line, fallback, …) that
yields a per-field confidence score; :func:`scan_confidence` blends those
scores with the OCR engine's word confidence into one 0-100 integer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from app.core.money import MAX_AMOUNT, TND_SCALE, InvalidAmount, parse_amount

#: Lines announcing the grand total (French receipts; "TTC" = VAT included).
_TOTAL_LINE_RE = re.compile(
    r"(?:net\s+\u00e0\s+payer|\u00e0\s+payer|a\s+payer|montant|total)",
    re.IGNORECASE,
)

#: VAT total lines ("TOTAL TVA", "TVA TOTALE") — the authoritative amount.
_VAT_TOTAL_LINE_RE = re.compile(r"(?:total\s+tva|tva\s+totale)", re.IGNORECASE)

#: Any line mentioning TVA (per-rate lines: "TVA 19% 0.640").
_VAT_LINE_RE = re.compile(r"tva", re.IGNORECASE)

#: "TVA incluse/inclus" markers — such lines announce the GRAND total (VAT
#: included), never the VAT amount itself.
_VAT_INCLUSIVE_RE = re.compile(r"inclu", re.IGNORECASE)

#: A percentage rate marker: "19%", "19 %", "13,000 %". Capture the integer.
_VAT_RATE_RE = re.compile(r"(\d{1,2})(?:[.,]\d+)?\s*%")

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

#: Plausible VAT rate bounds (Tunisian rates are 7 / 13 / 19 %, but receipts
#: may print exempt or rounding artefacts — anything outside 1-30 is noise).
_VAT_RATE_MIN = 1
_VAT_RATE_MAX = 30


@dataclass(frozen=True, slots=True)
class ParsedReceipt:
    """Structured fields extracted from a receipt, with confidence scores.

    ``field_scores`` maps each field name (``amount``, ``date``, ``merchant``,
    ``vat``) to a 0-1 score reflecting *how* it was found (a field read from
    an explicit keyword line scores higher than a fallback guess). Missing
    fields score 0.
    """

    merchant: str | None
    date: datetime | None
    amount: Decimal | None
    status: str
    vat: Decimal | None = None
    vat_rate: int | None = None
    field_scores: dict[str, float] = field(default_factory=dict)


#: Per-field weights of the overall extraction score (sum to 1).
FIELD_WEIGHTS: dict[str, float] = {
    "amount": 0.35,
    "date": 0.25,
    "merchant": 0.25,
    "vat": 0.15,
}


def scan_confidence(field_scores: dict[str, float], ocr_confidence: int | None) -> int:
    """Blend extraction scores and OCR word confidence into one 0-100 int.

    * ``field_score`` (0-1): weighted mean of the per-field scores — how
      much of the receipt the parser actually understood.
    * ``ocr_confidence`` (0-100): Tesseract's mean word confidence — how
      well the image itself was read (``None`` when unavailable, e.g. a
      monkeypatched engine in tests or an empty recognition).

    The overall score is the 50/50 mean of both components; without OCR data
    it degrades to the field score alone (x 100).
    """
    field_score = sum(FIELD_WEIGHTS[name] * field_scores.get(name, 0.0) for name in FIELD_WEIGHTS)
    if ocr_confidence is None:
        return round(field_score * 100)
    return round(0.5 * field_score * 100 + 0.5 * ocr_confidence)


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


def _line_amounts_without_rates(line: str) -> list[Decimal]:
    """Money tokens of a line, with ``X%`` rate markers stripped first.

    On a line like "TVA 19% 0.640" the bare ``19`` would otherwise be read
    as a money token and could pass sanity checks on large receipts.
    """
    return _line_amounts(_VAT_RATE_RE.sub(" ", line))


def _rate_of(line: str) -> int | None:
    """The integer percentage of a VAT line, within plausible bounds."""
    match = _VAT_RATE_RE.search(line)
    if match is None:
        return None
    rate = int(match.group(1))
    return rate if _VAT_RATE_MIN <= rate <= _VAT_RATE_MAX else None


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


def _is_vat_amount_line(line: str) -> bool:
    """True for lines announcing a VAT amount (never the grand total).

    ``TVA 19% 0.640`` or ``TOTAL TVA 0.640`` carry the tax, while
    ``TOTAL TVA INCLUSE 45.500`` carries the grand total — the "inclu"
    marker flips the meaning.
    """
    return bool(_VAT_LINE_RE.search(line)) and not _VAT_INCLUSIVE_RE.search(line)


def _extract_amount(lines: list[str]) -> tuple[Decimal | None, float]:
    """Grand total: prefer TTC/"à payer" lines, then plain total lines.

    Receipts print line items first and the grand total last, so the LAST
    keyword line wins within a priority class. Without any keyword, fall back
    to the largest amount found (line items never exceed their total). VAT
    lines are excluded from both: their bare rate ("19") would otherwise
    outsize real totals, and "TOTAL TVA" is not the amount to pay.

    Returns ``(amount, score)`` where the score reflects the extraction
    method (keyword line 0.95/0.85, fallback 0.5, nothing 0).
    """
    best: tuple[int, int, Decimal] | None = None  # (priority, position, amount)
    overall_max: Decimal | None = None
    for position, line in enumerate(lines):
        if _is_vat_amount_line(line):
            continue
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
        return best[2], 0.95 if best[0] == 2 else 0.85
    if overall_max is not None:
        return overall_max, 0.5
    return None, 0.0


def _extract_vat(
    lines: list[str], amount: Decimal | None
) -> tuple[Decimal | None, int | None, float]:
    """VAT (TVA) amount, optional rate and the extraction-method score.

    Priority: an explicit ``TOTAL TVA`` line; otherwise the per-rate lines
    ("TVA 7% 0.100") are summed (a rate printed on several lines counts
    once); a single TVA line is taken as-is. The rate marker is stripped
    before money tokens are read. Sanity: the VAT must be strictly positive
    and smaller than the grand total (when the total was parsed).
    """
    total_lines: list[Decimal] = []
    rate_lines: list[tuple[int | None, Decimal]] = []
    for line in lines:
        if not _is_vat_amount_line(line):
            continue
        amounts = _line_amounts_without_rates(line)
        if not amounts:
            continue
        if _VAT_TOTAL_LINE_RE.search(line):
            total_lines.extend(amounts)
        else:
            rate_lines.append((_rate_of(line), max(amounts)))

    def _ok(value: Decimal) -> bool:
        if value <= 0 or value > MAX_AMOUNT:
            return False
        return amount is None or value < amount

    if total_lines:
        # The LAST total line wins (same convention as the grand total).
        candidate = total_lines[-1]
        return (candidate, None, 0.9) if _ok(candidate) else (None, None, 0.0)

    if rate_lines:
        # One line: its amount and rate. Several lines (per-rate breakdown):
        # sum the amounts (distinct rates only), rate stays unknown.
        if len(rate_lines) == 1:
            rate, candidate = rate_lines[0]
            return (candidate, rate, 0.8) if _ok(candidate) else (None, None, 0.0)
        by_rate: dict[int | None, Decimal] = {}
        for rate, candidate in rate_lines:
            if rate is None:
                # Unlabelled repeats of the same amount would double-count;
                # ignore them (the labelled lines carry the breakdown).
                continue
            by_rate[rate] = by_rate.get(rate, Decimal(0)) + candidate
        if not by_rate:
            return None, None, 0.0
        total = sum(by_rate.values(), Decimal(0))
        return (total, None, 0.7) if _ok(total) else (None, None, 0.0)

    return None, None, 0.0


def parse_receipt_text(text: str) -> ParsedReceipt:
    """Parse raw OCR text into (merchant, date, amount, VAT) with scores.

    The status drives the mobile UI: "parsed" fields can prefill a new
    transaction, "partial" ones need manual completion, "unparsed" means the
    OCR output was unusable (the raw text is still stored for display).
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    merchant = _extract_merchant(lines)
    date = _extract_date(text)
    try:
        # Re-validate the extracted amounts against the strict money rules;
        # parse_amount also rejects the zero/negative values OCR noise can
        # produce (e.g. a misread "0.000" total).
        amount, amount_score = _extract_amount(lines)
        if amount is not None:
            amount = parse_amount(str(amount))
    except InvalidAmount:
        amount, amount_score = None, 0.0
    vat, vat_rate, vat_score = _extract_vat(lines, amount)

    found = sum(
        field is not None for field in (merchant, date, amount, vat if vat_score > 0 else None)
    )
    status = "parsed" if found >= 2 else "partial" if found == 1 else "unparsed"
    return ParsedReceipt(
        merchant=merchant,
        date=date,
        amount=amount,
        status=status,
        vat=vat,
        vat_rate=vat_rate,
        field_scores={
            "amount": amount_score if amount is not None else 0.0,
            "date": 0.9 if date is not None else 0.0,
            "merchant": 0.8 if merchant is not None else 0.0,
            "vat": vat_score if vat is not None else 0.0,
        },
    )
