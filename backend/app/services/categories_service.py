"""Category service: CRUD plus default-category seeding.

All operations are user-scoped; a category owned by another user is reported
as ``not_found`` (404) — no existence leak.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from flask import Request

from app.constants import DEFAULT_CATEGORIES, DEFAULT_CATEGORY_COLORS, AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.tokens import utcnow
from app.repositories.budgets import BudgetsRepository
from app.repositories.categories import CategoriesRepository
from app.repositories.transactions import TransactionsRepository
from app.schemas.categories import CategoryCreate, CategoryUpdate, category_public
from app.services.audit_service import AuditService


def seed_default_categories(repository: CategoriesRepository, user_id: ObjectId) -> None:
    """Create the default French categories of a new account (8 categories)."""
    now = utcnow()
    documents = [
        {
            "user_id": user_id,
            "name": name,
            "kind": kind,
            "color": color,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        for name, kind, color in DEFAULT_CATEGORIES
    ]
    repository.seed_defaults(user_id, documents)


class CategoryService:
    """Business logic for user categories."""

    def __init__(
        self,
        categories: CategoriesRepository,
        transactions: TransactionsRepository,
        budgets: BudgetsRepository,
        audit: AuditService,
    ) -> None:
        self._categories = categories
        self._transactions = transactions
        self._budgets = budgets
        self._audit = audit

    # ------------------------------------------------------------------ create

    def create(
        self, *, user_id: ObjectId, data: CategoryCreate, request: Request
    ) -> dict[str, Any]:
        if self._categories.name_exists_for_user(user_id, data.name, data.kind):
            raise ApiError(
                409,
                ErrorCode.CATEGORY_NAME_TAKEN,
                "A category with this name already exists for this type.",
            )

        now = utcnow()
        document = {
            "user_id": user_id,
            "name": data.name,
            "kind": data.kind,
            "color": data.color or DEFAULT_CATEGORY_COLORS[data.kind],
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        category = self._categories.insert(document)
        self._audit.log(
            AuditAction.CATEGORY_CREATE, user_id=user_id, request=request, kind=data.kind
        )
        return category_public(category)

    # ------------------------------------------------------------------ read

    def list(self, *, user_id: ObjectId, kind: str | None = None) -> list[dict[str, Any]]:
        return [category_public(doc) for doc in self._categories.list_for_user(user_id, kind)]

    # ------------------------------------------------------------------ update

    def update(
        self,
        *,
        user_id: ObjectId,
        category_id: ObjectId,
        data: CategoryUpdate,
        request: Request,
    ) -> dict[str, Any]:
        category = self._categories.find_by_id_for_user(category_id, user_id)
        if category is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Category not found.")

        fields: dict[str, Any] = {}
        if data.name is not None and data.name != category["name"]:
            if self._categories.name_exists_for_user(
                user_id, data.name, category["kind"], exclude_id=category_id
            ):
                raise ApiError(
                    409,
                    ErrorCode.CATEGORY_NAME_TAKEN,
                    "A category with this name already exists for this type.",
                )
            fields["name"] = data.name
        if data.color is not None and data.color != category["color"]:
            fields["color"] = data.color

        if not fields:
            return category_public(category)  # no-op update keeps the version

        updated = self._categories.update_fields(category_id, user_id, fields)
        if updated is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Category not found.")
        self._audit.log(
            AuditAction.CATEGORY_UPDATE, user_id=user_id, request=request, fields=sorted(fields)
        )
        return category_public(updated)

    # ------------------------------------------------------------------ delete

    def delete(self, *, user_id: ObjectId, category_id: ObjectId, request: Request) -> None:
        category = self._categories.find_by_id_for_user(category_id, user_id)
        if category is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Category not found.")

        in_use = self._transactions.count_for_category(user_id, category_id)
        budget_count = self._budgets.count_for_category(user_id, category_id)
        if in_use > 0 or budget_count > 0:
            raise ApiError(
                409,
                ErrorCode.CATEGORY_IN_USE,
                "This category is used by one or more transactions or budgets.",
                details={"transaction_count": in_use, "budget_count": budget_count},
            )

        deleted = self._categories.delete_for_user(category_id, user_id)
        if not deleted:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Category not found.")
        self._audit.log(
            AuditAction.CATEGORY_DELETE,
            user_id=user_id,
            request=request,
            kind=category["kind"],
        )
