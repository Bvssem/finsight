"""Budget module schemas (monthly expense limits, TND).

A budget caps the expenses of one calendar month — either for a single
expense category (``category_id`` set) or for all expenses of the month
(``category_id`` null). Amounts follow the TND rules of
:mod:`app.core.money`: exactly 3 decimal places, never a float.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.constants import BUDGET_MONTHS_FUTURE, BUDGET_MONTHS_PAST
from app.core.money import format_amount, from_decimal128
from app.core.tokens import utcnow
from app.schemas.categories import _validate_object_id
from app.schemas.transactions import Amount, CategoryEmbedded

#: "YYYY-MM" with a real calendar month (01-12).
MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")


def _parse_month(month: str) -> tuple[int, int]:
    """Split a "YYYY-MM" string into ``(year, month)``; ValueError if invalid."""
    match = MONTH_RE.match(month)
    if match is None:
        raise ValueError("month must use the YYYY-MM format")
    year, mon = int(match[1]), int(match[2])
    if not 1 <= mon <= 12:
        raise ValueError("month must be a valid calendar month")
    return year, mon


def _month_index(year: int, mon: int) -> int:
    """Linear month index (year * 12 + month) used for window arithmetic."""
    return year * 12 + (mon - 1)


def current_month(now: datetime | None = None) -> str:
    """The current UTC month as "YYYY-MM"."""
    now = now or utcnow()
    return f"{now.year:04d}-{now.month:02d}"


def month_bounds(month: str) -> tuple[datetime, datetime]:
    """Inclusive start / exclusive end of a "YYYY-MM" month (UTC midnight)."""
    year, mon = _parse_month(month)
    start = datetime(year, mon, 1, tzinfo=UTC)
    next_year, next_mon = divmod(_month_index(year, mon) + 1, 12)
    end = datetime(next_year, next_mon + 1, 1, tzinfo=UTC)
    return start, end


def _validate_month(value: str) -> str:
    """Format + window check: at most ``BUDGET_MONTHS_PAST`` months back and
    ``BUDGET_MONTHS_FUTURE`` months ahead of the current UTC month."""
    year, mon = _parse_month(value)
    now = utcnow()
    current = _month_index(now.year, now.month)
    index = _month_index(year, mon)
    if index < current - BUDGET_MONTHS_PAST or index > current + BUDGET_MONTHS_FUTURE:
        raise ValueError(
            f"month must be within {BUDGET_MONTHS_PAST} months in the past "
            f"and {BUDGET_MONTHS_FUTURE} months in the future"
        )
    return value


class BudgetCreate(BaseModel):
    """Payload for POST /budgets."""

    #: null = a single budget over ALL expenses of the month.
    category_id: str | None = None
    month: str
    amount_limit: Amount
    alert_threshold: int = Field(default=80, ge=1, le=100)

    @field_validator("category_id")
    @classmethod
    def _valid_category_id(cls, value: str | None) -> str | None:
        return _validate_object_id(value)

    @field_validator("month")
    @classmethod
    def _valid_month(cls, value: str) -> str:
        return _validate_month(value)


class BudgetUpdate(BaseModel):
    """Payload for PATCH /budgets/<id> — at least one field required.

    The category and the month are immutable: changing them would silently
    move money caps around, so clients delete and recreate instead.
    """

    amount_limit: Amount | None = None
    alert_threshold: int | None = Field(default=None, ge=1, le=100)

    @model_validator(mode="after")
    def _require_one_field(self) -> BudgetUpdate:
        if self.amount_limit is None and self.alert_threshold is None:
            raise ValueError("at least one field is required")
        return self


class BudgetListQuery(BaseModel):
    """Validated query parameters for GET /budgets."""

    month: str | None = None

    @field_validator("month")
    @classmethod
    def _valid_month(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None  # default: the current month, resolved by the service
        return _validate_month(value)


class BudgetPublic(BaseModel):
    """Budget representation in API responses (progress included).

    ``state`` is ``ok`` (below the alert threshold), ``warning`` (at or above
    the threshold) or ``exceeded`` (spend reached or passed the limit).
    ``percentage`` is the spend-to-limit ratio rounded to 4 decimal places
    and may exceed 1 when the budget is overspent.
    """

    id: str
    month: str
    category: CategoryEmbedded | None
    amount_limit: str
    alert_threshold: int
    spent: str
    remaining: str
    percentage: float
    state: str
    created_at: datetime
    updated_at: datetime
    version: int


def budget_public(
    budget: dict[str, Any],
    category: dict[str, Any] | None,
    progress: dict[str, Any],
) -> dict[str, Any]:
    """Serialize a budget document with its computed progress.

    Args:
        budget: the stored document (``amount_limit`` is a Decimal128).
        category: the referenced category document, when the budget targets one.
        progress: ``{"spent": str, "remaining": str, "percentage": float,
            "state": str}`` — computed by :class:`BudgetsService`.
    """
    embedded: CategoryEmbedded | None = None
    if category is not None:
        embedded = CategoryEmbedded(
            id=str(category["_id"]),
            name=category["name"],
            kind=category["kind"],
            color=category["color"],
        )
    return BudgetPublic(
        id=str(budget["_id"]),
        month=budget["month"],
        category=embedded,
        amount_limit=format_amount(from_decimal128(budget["amount_limit"])),
        alert_threshold=budget["alert_threshold"],
        spent=progress["spent"],
        remaining=progress["remaining"],
        percentage=progress["percentage"],
        state=progress["state"],
        created_at=budget["created_at"],
        updated_at=budget["updated_at"],
        version=budget["version"],
    ).model_dump(mode="json")
