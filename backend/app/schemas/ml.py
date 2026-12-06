"""ML smart categorization schemas (Sprint 8) and ML insights (Phase 4).

The suggestion endpoint takes a free-text note (what the user is typing in
the mobile form) and returns the categories the per-user Naive Bayes model
considers most likely, with a softmax confidence in ``[0, 1]``.

Phase 4 adds the wire formats of the three insight endpoints: auto-label
results, anomaly flags and budget recommendations. All amounts are
serialized through :func:`app.core.money.format_amount` (TND, exactly 3
decimals).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.constants import ML_MAX_SUGGESTIONS
from app.core.money import format_amount


class MlSuggestQuery(BaseModel):
    """Validated query parameters for GET /ml/suggest."""

    note: str
    type: Literal["income", "expense"] | None = None
    limit: int = Field(default=ML_MAX_SUGGESTIONS, ge=1, le=ML_MAX_SUGGESTIONS)

    @field_validator("note")
    @classmethod
    def _valid_note(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 3:
            raise ValueError("note must contain at least 3 characters")
        if len(stripped) > 500:
            raise ValueError("note must not exceed 500 characters")
        return stripped


class SuggestionPublic(BaseModel):
    """One suggested category with its confidence."""

    category_id: str
    name: str
    color: str
    kind: str
    confidence: float


def suggestion_public(category: dict[str, Any], confidence: float) -> dict[str, Any]:
    """Serialize one suggestion from a category document."""
    return SuggestionPublic(
        category_id=str(category["_id"]),
        name=category["name"],
        color=category["color"],
        kind=category["kind"],
        confidence=round(confidence, 4),
    ).model_dump(mode="json")


class AutoLabelQuery(BaseModel):
    """Payload for POST /ml/auto-label (all fields optional)."""

    dry_run: bool = False


class AutoLabelItem(BaseModel):
    """One applied (or previewed) auto-label assignment."""

    transaction_id: str
    note: str
    type: str
    date: str
    category_id: str
    category_name: str
    confidence: float


def auto_label_item(
    transaction: dict[str, Any], category: dict[str, Any], confidence: float
) -> dict[str, Any]:
    """Serialize one assignment from the transaction and category documents."""
    return AutoLabelItem(
        transaction_id=str(transaction["_id"]),
        note=transaction.get("note") or "",
        type=transaction["type"],
        date=transaction["date"].isoformat(),
        category_id=str(category["_id"]),
        category_name=category["name"],
        confidence=round(confidence, 4),
    ).model_dump(mode="json")


class AnomalyPublic(BaseModel):
    """One flagged expense (amounts as 3-decimal strings, z-score rounded)."""

    transaction_id: str
    category_id: str | None
    category_name: str | None
    note: str | None
    date: str
    amount: str
    median: str
    sample_size: int
    z_score: float
    severity: str


def anomaly_public(anomaly: dict[str, Any], category: dict[str, Any] | None) -> dict[str, Any]:
    """Serialize one anomaly from the detector record + hydrated category."""
    category_id = anomaly.get("category_id")
    return AnomalyPublic(
        transaction_id=str(anomaly["transaction_id"]),
        category_id=str(category_id) if category_id is not None else None,
        category_name=category["name"] if category is not None else None,
        note=anomaly.get("note"),
        date=anomaly["date"].isoformat(),
        amount=format_amount(anomaly["amount"]),
        median=format_amount(anomaly["median"]),
        sample_size=anomaly["sample_size"],
        z_score=round(float(anomaly["z_score"]), 2),
        severity=anomaly["severity"],
    ).model_dump(mode="json")


class RecommendationPublic(BaseModel):
    """One recommendation; the shape depends on ``kind``."""

    kind: str
    category_id: str | None
    category_name: str | None
    note: str | None
    budget: str | None
    spent: str | None
    projection: str | None
    amount: str | None
    monthly_total: str | None
    occurrences: int | None
    months_present: int | None


def recommendation_public(item: dict[str, Any], category: dict[str, Any] | None) -> dict[str, Any]:
    """Serialize one recommendation from the rule output + hydrated category.

    Amount fields are optional per ``kind`` (e.g. only ``budget_overrun_risk``
    carries ``budget``/``spent``/``projection``); each is rendered through
    ``format_amount`` when present.
    """
    category_id = item.get("category_id")
    return RecommendationPublic(
        kind=item["kind"],
        category_id=str(category_id) if category_id is not None else None,
        category_name=category["name"] if category is not None else None,
        note=item.get("note"),
        budget=_money(item.get("budget")),
        spent=_money(item.get("spent")),
        projection=_money(item.get("projection")),
        amount=_money(item.get("amount")),
        monthly_total=_money(item.get("monthly_total")),
        occurrences=item.get("occurrences"),
        months_present=item.get("months_present"),
    ).model_dump(mode="json")


def _money(value: Any) -> str | None:
    """Render an optional Decimal amount as a 3-decimal string."""
    return format_amount(value) if value is not None else None
