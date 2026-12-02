"""Statistics service: dashboard aggregations with exact TND amounts.

The window is ``months`` calendar months ending with the current one (UTC).
Every amount is summed as Decimal128 by MongoDB, read back as ``Decimal``
and serialized with exactly 3 decimal places — the dashboard never sees a
float. All queries are user-scoped (IDOR protection).
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from bson import ObjectId
from flask import current_app

from app.core.money import format_amount, from_decimal128
from app.core.tokens import utcnow
from app.repositories.categories import CategoriesRepository
from app.repositories.stats import StatsRepository
from app.schemas.stats import UNCATEGORIZED_COLOR, stats_summary

#: Share precision: ratios rounded to 4 decimal places (e.g. 0.5882).
SHARE_SCALE = Decimal("0.0001")

ZERO = Decimal("0.000")

TRANSACTION_KINDS = ("income", "expense")


def _shift_months(year: int, month: int, delta: int) -> tuple[int, int]:
    """Shift a (year, month) pair by ``delta`` months (delta may be negative)."""
    total = year * 12 + (month - 1) + delta
    return total // 12, total % 12 + 1


def _month_start(year: int, month: int) -> datetime:
    return datetime(year, month, 1, tzinfo=UTC)


class StatsService:
    """Business logic for GET /stats/summary."""

    def __init__(self, stats: StatsRepository, categories: CategoriesRepository) -> None:
        self._stats = stats
        self._categories = categories

    def summary(self, *, user_id: ObjectId, months: int) -> dict[str, Any]:
        """Aggregate the dashboard summary for the last ``months`` months."""
        months = min(months, int(current_app.config["STATS_MAX_MONTHS"]))

        now = utcnow()
        first_year, first_month = _shift_months(now.year, now.month, -(months - 1))
        date_from = _month_start(first_year, first_month)
        end_year, end_month = _shift_months(now.year, now.month, 1)
        date_to = _month_start(end_year, end_month)

        totals_rows = self._stats.totals_by_type(user_id, date_from, date_to)
        category_rows = self._stats.totals_by_category(user_id, date_from, date_to)
        month_rows = self._stats.totals_by_month(user_id, date_from, date_to)

        totals = self._period_totals(totals_rows)
        by_category = self._category_buckets(user_id, category_rows, totals)
        monthly = self._monthly_series(months, first_year, first_month, month_rows)

        return stats_summary(
            months=months,
            date_from=date_from,
            date_to=date_to,
            totals={kind: format_amount(totals[kind]) for kind in TRANSACTION_KINDS}
            | {"balance": format_amount(totals["income"] - totals["expense"])},
            by_category=by_category,
            monthly=monthly,
        )

    # ------------------------------------------------------------------ parts

    def _period_totals(self, rows: list[dict[str, Any]]) -> dict[str, Decimal]:
        totals = {"income": ZERO, "expense": ZERO}
        for row in rows:
            kind = row["_id"]
            if kind in totals:
                totals[kind] = from_decimal128(row["total"])
        return totals

    def _category_buckets(
        self,
        user_id: ObjectId,
        rows: list[dict[str, Any]],
        totals: dict[str, Decimal],
    ) -> dict[str, list[dict[str, Any]]]:
        """Buckets per kind, sorted by descending total (uncategorized last)."""
        # Resolve category names/colors in one query.
        category_ids = [
            row["_id"]["category_id"] for row in rows if row["_id"]["category_id"] is not None
        ]
        categories = self._categories.find_by_ids_for_user(user_id, category_ids)

        buckets: dict[str, list[dict[str, Any]]] = {"income": [], "expense": []}
        for row in rows:
            kind = row["_id"]["type"]
            category_id = row["_id"]["category_id"]
            category = categories.get(str(category_id)) if category_id is not None else None
            total = from_decimal128(row["total"])
            buckets[kind].append(
                {
                    "category_id": str(category_id) if category_id is not None else None,
                    "name": category["name"] if category else "Sans catégorie",
                    "color": category["color"] if category else UNCATEGORIZED_COLOR,
                    "total": format_amount(total),
                    "count": int(row["count"]),
                    "share": float(self._share(total, totals[kind])),
                }
            )

        for kind in buckets:
            # Highest spend first; uncategorized sinks on ties by name.
            buckets[kind].sort(key=lambda bucket: (-Decimal(bucket["total"]), bucket["name"]))
        return buckets

    def _monthly_series(
        self,
        months: int,
        first_year: int,
        first_month: int,
        rows: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Continuous month grid (empty months filled with zero amounts)."""
        by_key: dict[tuple[int, int, str], Decimal] = {}
        for row in rows:
            key = (row["_id"]["year"], row["_id"]["month"], row["_id"]["type"])
            by_key[key] = from_decimal128(row["total"])

        series: list[dict[str, Any]] = []
        for index in range(months):
            year, month = _shift_months(first_year, first_month, index)
            income = by_key.get((year, month, "income"), ZERO)
            expense = by_key.get((year, month, "expense"), ZERO)
            series.append(
                {
                    "month": f"{year:04d}-{month:02d}",
                    "income": format_amount(income),
                    "expense": format_amount(expense),
                    "balance": format_amount(income - expense),
                }
            )
        return series

    @staticmethod
    def _share(part: Decimal, whole: Decimal) -> Decimal:
        """Ratio of a bucket within its kind, rounded to 4 decimal places."""
        if whole <= 0:
            return Decimal("0.0000")
        return (part / whole).quantize(SHARE_SCALE, rounding=ROUND_HALF_UP)
