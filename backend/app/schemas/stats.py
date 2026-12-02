"""Statistics module schemas (dashboard aggregations).

All money values follow the TND rules of :mod:`app.core.money`: exactly 3
decimal places, serialized as strings. Shares are ratios in ``[0, 1]``
rounded to 4 decimal places.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

#: Neutral color used for the "uncategorized" bucket in the dashboard.
UNCATEGORIZED_COLOR = "#94A3B8"


class StatsQuery(BaseModel):
    """Validated query parameters for GET /stats/summary."""

    months: int = Field(default=6, ge=1, le=12)


class PeriodBounds(BaseModel):
    """Inclusive start / exclusive end of the aggregation window."""

    date_from: datetime
    date_to: datetime


class StatsTotals(BaseModel):
    """Period totals (TND, 3-decimal strings)."""

    income: str
    expense: str
    balance: str


class CategoryBucket(BaseModel):
    """Amounts grouped by category for one transaction kind."""

    category_id: str | None
    name: str
    color: str
    total: str
    count: int
    share: float


class MonthlyPoint(BaseModel):
    """One calendar month of the trend series (``month`` is "YYYY-MM")."""

    month: str
    income: str
    expense: str
    balance: str


class StatsSummary(BaseModel):
    """Response of GET /stats/summary."""

    currency: str
    months: int
    period: PeriodBounds
    totals: StatsTotals
    by_category: dict[str, list[CategoryBucket]]
    monthly: list[MonthlyPoint]


def stats_summary(
    *,
    months: int,
    date_from: datetime,
    date_to: datetime,
    totals: dict[str, str],
    by_category: dict[str, list[dict[str, Any]]],
    monthly: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate and serialize a computed summary through the response model.

    Args:
        months: window size that was requested.
        date_from: inclusive window start (first day of the first month).
        date_to: exclusive window end (first day of the month after the last).
        totals: ``{"income": "…", "expense": "…", "balance": "…"}``.
        by_category: buckets per kind, each an already-serialized dict.
        monthly: trend points, each an already-serialized dict.
    """
    return StatsSummary(
        currency="TND",
        months=months,
        period=PeriodBounds(date_from=date_from, date_to=date_to),
        totals=StatsTotals(**totals),
        by_category={
            kind: [CategoryBucket(**bucket) for bucket in buckets]
            for kind, buckets in by_category.items()
        },
        monthly=[MonthlyPoint(**point) for point in monthly],
    ).model_dump(mode="json")
