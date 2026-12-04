"""Budget service: monthly expense limits with exact TND progress.

All operations are user-scoped; a budget owned by another user is reported
as ``not_found`` (404) — no existence leak. Progress reuses the statistics
aggregations (``Decimal128`` sums over ``transactions``), so the dashboard,
the lists and this module always agree on the spend of a month.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from bson import ObjectId
from flask import Request

from app.constants import AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.money import format_amount, from_decimal128, to_decimal128
from app.core.tokens import utcnow
from app.repositories.budgets import BudgetsRepository
from app.repositories.categories import CategoriesRepository
from app.repositories.stats import StatsRepository
from app.schemas.budgets import (
    BudgetCreate,
    BudgetListQuery,
    BudgetUpdate,
    budget_public,
    current_month,
    month_bounds,
)
from app.services.audit_service import AuditService

#: Progress ratios are rounded to 4 decimal places (like dashboard shares).
PERCENTAGE_SCALE = Decimal("0.0001")

ZERO = Decimal("0.000")

STATE_OK = "ok"
STATE_WARNING = "warning"
STATE_EXCEEDED = "exceeded"


class MonthSpend:
    """Aggregated expenses of one month, ready for budget progress."""

    def __init__(self, total: Decimal, by_category: dict[str, Decimal]) -> None:
        self._total = total
        self._by_category = by_category

    def spent_for(self, category_id: ObjectId | None) -> Decimal:
        """Expenses of the month, all of them or one category's only."""
        if category_id is None:
            return self._total
        return self._by_category.get(str(category_id), ZERO)


class BudgetsService:
    """Business logic for user budgets."""

    def __init__(
        self,
        budgets: BudgetsRepository,
        categories: CategoriesRepository,
        stats: StatsRepository,
        audit: AuditService,
    ) -> None:
        self._budgets = budgets
        self._categories = categories
        self._stats = stats
        self._audit = audit

    # ------------------------------------------------------------------ create

    def create(self, *, user_id: ObjectId, data: BudgetCreate, request: Request) -> dict[str, Any]:
        category_id = None
        if data.category_id is not None:
            category_id = self._resolve_expense_category(user_id, data.category_id)

        if self._budgets.exists_for(user_id, category_id, data.month):
            raise ApiError(
                409,
                ErrorCode.BUDGET_EXISTS,
                "A budget already exists for this category and month.",
            )

        now = utcnow()
        document = {
            "user_id": user_id,
            "category_id": category_id,
            "month": data.month,
            "amount_limit": to_decimal128(data.amount_limit),
            "alert_threshold": data.alert_threshold,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        budget = self._budgets.insert(document)
        self._audit.log(
            AuditAction.BUDGET_CREATE,
            user_id=user_id,
            request=request,
            month=data.month,
            category_id=str(category_id) if category_id is not None else None,
        )
        return self._serialize(user_id, budget)

    # ------------------------------------------------------------------ read

    def list(self, *, user_id: ObjectId, query: BudgetListQuery) -> dict[str, Any]:
        month = query.month or current_month()
        documents = self._budgets.list_for_user(user_id, month)
        spend = self._month_spend(user_id, month)

        categories = self._categories_for(user_id, documents)
        # "All expenses" budget first, then category budgets by name.
        documents.sort(
            key=lambda doc: (
                doc["category_id"] is not None,
                categories.get(str(doc["category_id"]), {}).get("name", ""),
            )
        )
        items = [
            self._serialize(user_id, doc, spend=spend, categories=categories) for doc in documents
        ]
        return {"month": month, "items": items}

    def get(self, *, user_id: ObjectId, budget_id: ObjectId) -> dict[str, Any]:
        budget = self._budgets.find_by_id_for_user(budget_id, user_id)
        if budget is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Budget not found.")
        return self._serialize(user_id, budget)

    # ------------------------------------------------------------------ update

    def update(
        self,
        *,
        user_id: ObjectId,
        budget_id: ObjectId,
        data: BudgetUpdate,
        request: Request,
    ) -> dict[str, Any]:
        existing = self._budgets.find_by_id_for_user(budget_id, user_id)
        if existing is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Budget not found.")

        fields: dict[str, Any] = {}
        if data.amount_limit is not None:
            fields["amount_limit"] = to_decimal128(data.amount_limit)
        if data.alert_threshold is not None:
            fields["alert_threshold"] = data.alert_threshold

        if not fields:
            return self._serialize(user_id, existing)  # no-op keeps the version

        updated = self._budgets.update_fields(budget_id, user_id, fields)
        if updated is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Budget not found.")
        self._audit.log(
            AuditAction.BUDGET_UPDATE,
            user_id=user_id,
            request=request,
            month=updated["month"],
            fields=sorted(fields),
        )
        return self._serialize(user_id, updated)

    # ------------------------------------------------------------------ delete

    def delete(self, *, user_id: ObjectId, budget_id: ObjectId, request: Request) -> None:
        deleted = self._budgets.delete_for_user(budget_id, user_id)
        if not deleted:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Budget not found.")
        self._audit.log(AuditAction.BUDGET_DELETE, user_id=user_id, request=request)

    # ------------------------------------------------------------------ helpers

    def _resolve_expense_category(self, user_id: ObjectId, category_id: str) -> ObjectId:
        """Validate the referenced category: owned, existing, expense kind."""
        parsed = ObjectId(category_id)
        category = self._categories.find_by_id_for_user(parsed, user_id)
        if category is None:
            # Unknown or foreign: same error, no existence leak.
            raise ApiError(422, ErrorCode.CATEGORY_NOT_FOUND, "Unknown category.")
        if category["kind"] != "expense":
            # Budgets cap spending; income categories make no sense here.
            raise ApiError(
                422,
                ErrorCode.CATEGORY_KIND_MISMATCH,
                "Budgets require an expense category.",
            )
        return parsed

    def _month_spend(self, user_id: ObjectId, month: str) -> MonthSpend:
        """Aggregate the month's expenses (total and per category)."""
        date_from, date_to = month_bounds(month)

        total = ZERO
        for row in self._stats.totals_by_type(user_id, date_from, date_to):
            if row["_id"] == "expense":
                total = from_decimal128(row["total"])

        by_category: dict[str, Decimal] = {}
        for row in self._stats.totals_by_category(user_id, date_from, date_to):
            if row["_id"]["type"] != "expense":
                continue
            category_id = row["_id"]["category_id"]
            if category_id is not None:
                by_category[str(category_id)] = from_decimal128(row["total"])

        return MonthSpend(total, by_category)

    def _categories_for(
        self, user_id: ObjectId, documents: Sequence[dict[str, Any]]
    ) -> dict[str, dict[str, Any]]:
        ids = [doc["category_id"] for doc in documents if doc.get("category_id") is not None]
        return self._categories.find_by_ids_for_user(user_id, ids)

    def _serialize(
        self,
        user_id: ObjectId,
        budget: dict[str, Any],
        *,
        spend: MonthSpend | None = None,
        categories: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        month = budget["month"]
        if spend is None:
            spend = self._month_spend(user_id, month)
        if categories is None:
            categories = self._categories_for(user_id, [budget])

        raw_category_id = budget.get("category_id")
        category = categories.get(str(raw_category_id)) if raw_category_id is not None else None
        progress = self._progress(
            spent=spend.spent_for(raw_category_id),
            limit=from_decimal128(budget["amount_limit"]),
            threshold=budget["alert_threshold"],
        )
        return budget_public(budget, category, progress)

    @staticmethod
    def _progress(*, spent: Decimal, limit: Decimal, threshold: int) -> dict[str, Any]:
        """Spend-to-limit progress: exact amounts + state machine."""
        if limit <= 0:  # Defensive; the schema enforces strictly positive.
            ratio = Decimal("0.0000")
        else:
            ratio = (spent / limit).quantize(PERCENTAGE_SCALE, rounding=ROUND_HALF_UP)

        if spent >= limit:
            state = STATE_EXCEEDED
        elif ratio >= Decimal(threshold) / Decimal(100):
            state = STATE_WARNING
        else:
            state = STATE_OK

        return {
            "spent": format_amount(spent),
            "remaining": format_amount(limit - spent),
            "percentage": float(ratio),
            "state": state,
        }
