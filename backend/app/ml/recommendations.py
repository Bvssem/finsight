"""Deterministic budget recommendations over the user's own history (Phase 4).

Four rules, all computed from pre-fetched rows (no I/O here — the service
fetches, this module decides). Every rule is a plain deterministic
computation, not a learned model; the ordering of the output is stable
(risk first, then recurring, then suggestions, then savings) so tests and
UIs can rely on it.

Rules:

1. ``budget_overrun_risk`` — for each category with a budget this month,
   linearly extrapolate month-to-date spending to month end and compare
   with the budget amount; report when the projection exceeds it.
2. ``recurring_expense`` — notes that recur at a ~monthly cadence with a
   stable amount (median-based) are surfaced so the user can budget them.
3. ``budget_suggestion`` — categories without a budget that were present
   in at least 2 of the last 3 months get a suggested budget equal to the
   median of their monthly totals.
4. ``savings_hint`` — the top expense category of the last 3 months, with
   the monthly amount a 20 % reduction would free.

Amounts enter and leave as ``Decimal`` (TND, 3 decimals); serialization to
wire format happens in the schemas, not here.
"""

from __future__ import annotations

from calendar import monthrange
from datetime import datetime
from decimal import Decimal
from itertools import pairwise
from statistics import median
from typing import Any

from app.constants import (
    ML_MAX_RECOMMENDATIONS,
    ML_RECURRING_AMOUNT_TOLERANCE,
    ML_RECURRING_GAP_TOLERANCE_DAYS,
    ML_RECURRING_MIN_OCCURRENCES,
)

#: Monthly cadence the recurring rule looks for (days).
MONTH_DAYS = 30

#: Reduction factor of the savings hint.
SAVINGS_REDUCTION = Decimal("0.2")

#: Months the savings hint and budget suggestion consider.
LOOKBACK_MONTHS = 3

#: Months a category must appear in (of the last LOOKBACK_MONTHS) to earn a
#: budget suggestion.
SUGGESTION_MIN_MONTHS = 2

Recommendation = dict[str, Any]


def _month_key(moment: datetime) -> str:
    """YYYY-MM bucket key for a datetime."""
    return f"{moment.year:04d}-{moment.month:02d}"


def month_keys(now: datetime, count: int) -> list[str]:
    """The ``count`` month keys ending with the current month, oldest first."""
    keys: list[str] = []
    year, month = now.year, now.month
    for offset in range(count - 1, -1, -1):
        total = year * 12 + (month - 1) - offset
        keys.append(f"{total // 12:04d}-{total % 12 + 1:02d}")
    return keys


def overrun_risks(
    month_to_date: dict[str | None, Decimal],
    budgets: dict[str | None, Decimal],
    *,
    now: datetime,
) -> list[Recommendation]:
    """Rule 1: categories whose projected month-end spend exceeds the budget.

    ``month_to_date`` maps category id (str) or ``None`` (global budget) to
    the current month's spending; ``budgets`` maps the same keys to budget
    amounts for this month.
    """
    days_in_month = _days_in_month(now.year, now.month)
    elapsed = max(now.day, 1)
    if elapsed >= days_in_month:
        # Last day(s): month-to-date IS the month; no extrapolation needed.
        projected_ratio = Decimal(1)
    else:
        projected_ratio = Decimal(days_in_month) / Decimal(elapsed)

    risks: list[Recommendation] = []
    for key, budget in budgets.items():
        spent = month_to_date.get(key, Decimal("0"))
        if spent <= 0:
            continue
        projection = spent * projected_ratio
        if projection > budget and budget > 0:
            risks.append(
                {
                    "kind": "budget_overrun_risk",
                    "category_id": key,
                    "budget": budget,
                    "spent": spent,
                    "projection": projection.quantize(Decimal("0.001")),
                }
            )
    risks.sort(key=lambda item: (-(item["projection"] - item["budget"]), item["category_id"] or ""))
    return risks


def recurring_expenses(transactions: list[dict[str, Any]]) -> list[Recommendation]:
    """Rule 2: ~monthly notes with a stable amount.

    ``transactions`` are the user's expenses (any window), oldest first,
    each with ``note``, ``amount`` (Decimal) and ``date``. Notes are compared
    case-insensitively after tokenization-like normalization (strip + lower
    + collapse inner whitespace) — the same literal note across months.
    """
    series: dict[str, list[dict[str, Any]]] = {}
    for transaction in transactions:
        note = transaction.get("note")
        if not note:
            continue
        key = " ".join(note.strip().lower().split())
        if not key:
            continue
        series.setdefault(key, []).append(transaction)

    found: list[Recommendation] = []
    for note_key, entries in series.items():
        if len(entries) < ML_RECURRING_MIN_OCCURRENCES:
            continue
        entries.sort(key=lambda entry: entry["date"])
        gaps = [(later["date"] - earlier["date"]).days for earlier, later in pairwise(entries)]
        if not gaps or any(abs(gap - MONTH_DAYS) > ML_RECURRING_GAP_TOLERANCE_DAYS for gap in gaps):
            continue
        amounts = [entry["amount"] for entry in entries]
        center = median(amounts)
        if center <= 0:
            continue
        tolerance = center * Decimal(str(ML_RECURRING_AMOUNT_TOLERANCE))
        if any(abs(amount - center) > tolerance for amount in amounts):
            continue
        found.append(
            {
                "kind": "recurring_expense",
                "note": entries[-1].get("note") or note_key,
                "amount": center.quantize(Decimal("0.001")),
                "occurrences": len(entries),
            }
        )
    found.sort(key=lambda item: (-item["occurrences"], item["note"]))
    return found


def budget_suggestions(
    monthly_totals: dict[str | None, dict[str, Decimal]],
    budgeted_keys: set[str],
    *,
    now: datetime,
) -> list[Recommendation]:
    """Rule 3: unbudgeted categories with a stable spend get a median budget.

    ``monthly_totals`` maps category id -> {month key -> total}; months with
    no spending are simply absent from the inner dict. The uncategorized
    bucket (``None``) is skipped: a budget needs a category.
    """
    recent = set(month_keys(now, LOOKBACK_MONTHS))
    suggestions: list[Recommendation] = []
    for category_id, per_month in monthly_totals.items():
        if category_id is None or category_id in budgeted_keys:
            continue
        present = [per_month[key] for key in recent if key in per_month and per_month[key] > 0]
        if len(present) < SUGGESTION_MIN_MONTHS:
            continue
        suggested = median(present).quantize(Decimal("0.001"))
        if suggested <= 0:
            continue
        suggestions.append(
            {
                "kind": "budget_suggestion",
                "category_id": category_id,
                "amount": suggested,
                "months_present": len(present),
            }
        )
    suggestions.sort(key=lambda item: (-item["amount"], item["category_id"]))
    return suggestions


def savings_hint(
    monthly_totals: dict[str | None, dict[str, Decimal]], *, now: datetime
) -> list[Recommendation]:
    """Rule 4: cutting the top expense category by 20 % frees ``amount``/month.

    Based on the mean monthly total over the last LOOKBACK_MONTHS; the mean
    (not the median) because the hint is about the actual money flowing out.
    The uncategorized bucket is skipped — "spend less uncategorized money"
    is not actionable advice.
    """
    recent = month_keys(now, LOOKBACK_MONTHS)
    totals: dict[str, Decimal] = {}
    for category_id, per_month in monthly_totals.items():
        if category_id is None:
            continue
        values = [per_month.get(key, Decimal("0")) for key in recent]
        if sum(values) <= 0:
            continue
        totals[category_id] = sum(values) / Decimal(len(recent))
    if not totals:
        return []
    top = max(totals.items(), key=lambda pair: (pair[1], pair[0]))
    freed = (top[1] * SAVINGS_REDUCTION).quantize(Decimal("0.001"))
    if freed <= 0:
        return []
    return [
        {
            "kind": "savings_hint",
            "category_id": top[0],
            "amount": freed,
            "monthly_total": top[1].quantize(Decimal("0.001")),
        }
    ]


def build_recommendations(
    *,
    month_to_date: dict[str | None, Decimal],
    budgets: dict[str | None, Decimal],
    transactions: list[dict[str, Any]],
    monthly_totals: dict[str | None, dict[str, Decimal]],
    budgeted_keys: set[str],
    now: datetime,
) -> list[Recommendation]:
    """Run all four rules and cap the merged, deterministically ordered list."""
    merged: list[Recommendation] = []
    merged.extend(overrun_risks(month_to_date, budgets, now=now))
    merged.extend(recurring_expenses(transactions))
    merged.extend(budget_suggestions(monthly_totals, budgeted_keys, now=now))
    merged.extend(savings_hint(monthly_totals, now=now))
    return merged[:ML_MAX_RECOMMENDATIONS]


def _days_in_month(year: int, month: int) -> int:
    """Calendar days in a month (February honours leap years)."""
    return monthrange(year, month)[1]
