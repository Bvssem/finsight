"""Insights service: anomaly detection and recommendations (Phase 4).

Both features are computed from the user's OWN history and nothing else —
no cross-user data, no global baselines, no external signals. The heavy
lifting happens in the pure modules (:mod:`app.ml.anomaly`,
:mod:`app.ml.recommendations`); this service fetches bounded windows,
converts ``Decimal128`` amounts, normalizes category keys and serializes.

Honesty notes (also recorded in docs/STATUS.md):

* Anomaly detection is a robust-statistics heuristic (median/MAD), not a
  trained model.
* Recommendations are deterministic rules over the last months of history,
  not learned preferences.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from bson import ObjectId
from bson.decimal128 import Decimal128

from app.constants import (
    ML_ANOMALY_MAX_RESULTS,
    ML_ANOMALY_WINDOW_DAYS,
    ML_RECOMMENDATION_MONTHS,
)
from app.core.money import from_decimal128
from app.core.tokens import utcnow
from app.ml.anomaly import detect_anomalies
from app.ml.recommendations import build_recommendations, month_keys
from app.repositories.budgets import BudgetsRepository
from app.repositories.categories import CategoriesRepository
from app.repositories.transactions import TransactionsRepository
from app.schemas.ml import anomaly_public, recommendation_public


class InsightsService:
    """Read-only orchestration for /ml/anomalies and /ml/recommendations."""

    def __init__(
        self,
        transactions: TransactionsRepository,
        categories: CategoriesRepository,
        budgets: BudgetsRepository,
    ) -> None:
        self._transactions = transactions
        self._categories = categories
        self._budgets = budgets

    # ------------------------------------------------------------- anomalies

    def anomalies(self, *, user_id: ObjectId, days: int = ML_ANOMALY_WINDOW_DAYS) -> dict[str, Any]:
        """Flag the user's recent expenses that are outliers for their category.

        The baseline is built inside the scan window itself: a category's
        first ``ML_ANOMALY_MIN_SAMPLES`` expenses in the window are never
        scored (they ARE the baseline).
        """
        now = utcnow()
        rows = self._transactions.expenses_since(user_id, date_from=now - timedelta(days=days))
        prepared = [_with_decimal_amount(row) for row in rows]
        found = detect_anomalies(prepared)[:ML_ANOMALY_MAX_RESULTS]

        categories = self._hydrate(user_id, found)
        items = [
            anomaly_public(anomaly, categories.get(str(anomaly["category_id"])))
            for anomaly in found
        ]
        return {"window_days": days, "scanned": len(prepared), "items": items}

    # ------------------------------------------------------ recommendations

    def recommendations(self, *, user_id: ObjectId) -> dict[str, Any]:
        """Four deterministic rules over the user's last months of expenses."""
        now = utcnow()
        current_month = month_keys(now, 1)[0]
        window_start = _month_floor(now) - timedelta(days=31 * (ML_RECOMMENDATION_MONTHS - 1))
        rows = self._transactions.expenses_since(user_id, date_from=window_start)
        prepared = [_with_decimal_amount(row) for row in rows]

        # Monthly totals per category, keyed by str(category_id); None
        # (uncategorized expenses) is a valid bucket everywhere downstream.
        monthly_totals: dict[str | None, dict[str, Decimal]] = {}
        for row in prepared:
            key = _category_key(row)
            bucket_key = f"{row['date'].year:04d}-{row['date'].month:02d}"
            bucket = monthly_totals.setdefault(key, {})
            bucket[bucket_key] = bucket.get(bucket_key, Decimal("0")) + row["amount"]

        month_to_date: dict[str | None, Decimal] = {
            key: bucket.get(current_month, Decimal("0")) for key, bucket in monthly_totals.items()
        }

        budget_rows = self._budgets.list_for_user(user_id, current_month)
        budgets: dict[str | None, Decimal] = {}
        budgeted_keys: set[str] = set()
        for budget in budget_rows:
            key = _category_key(budget)
            budgets[key] = from_decimal128(budget["amount_limit"])
            if key is not None:
                budgeted_keys.add(key)

        found = build_recommendations(
            month_to_date=month_to_date,
            budgets=budgets,
            transactions=prepared,
            monthly_totals=monthly_totals,
            budgeted_keys=budgeted_keys,
            now=now,
        )

        categories = self._hydrate(user_id, found)
        items = [
            recommendation_public(item, _lookup(categories, item.get("category_id")))
            for item in found
        ]
        return {"items": items}

    # -------------------------------------------------------------- helpers

    def _hydrate(
        self, user_id: ObjectId, records: list[dict[str, Any]]
    ) -> dict[str, dict[str, Any]]:
        """Fetch the categories referenced by ``records`` (owned + alive).

        Records arrive with either the raw ``ObjectId`` (anomalies) or its
        string form (recommendations); both are normalized here. The result
        is keyed by ``str(id)`` (the repository's convention).
        """
        ids = [
            ObjectId(record["category_id"])
            for record in records
            if record.get("category_id") is not None
        ]
        if not ids:
            return {}
        return self._categories.find_by_ids_for_user(user_id, ids)


def _category_key(row: dict[str, Any]) -> str | None:
    """Normalize a document's ``category_id`` (ObjectId | None) to a dict key."""
    value = row.get("category_id")
    return str(value) if value is not None else None


def _lookup(categories: dict[str, dict[str, Any]], key: str | None) -> dict[str, Any] | None:
    """Look a hydrated category up by its string id."""
    if key is None:
        return None
    return categories.get(key)


def _with_decimal_amount(row: dict[str, Any]) -> dict[str, Any]:
    """Copy a transaction row with its amount as a plain ``Decimal"."""
    prepared = dict(row)
    amount = prepared.get("amount")
    if isinstance(amount, Decimal128):
        prepared["amount"] = from_decimal128(amount)
    return prepared


def _month_floor(moment: datetime) -> datetime:
    """UTC midnight of the first day of ``moment``'s month."""
    return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
