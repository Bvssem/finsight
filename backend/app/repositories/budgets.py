"""Budget repository.

Every query is scoped by ``user_id`` (IDOR protection). ``amount_limit`` is
stored as BSON Decimal128; this layer never converts money to floats.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from pymongo.results import DeleteResult

from app.core.tokens import utcnow
from app.repositories.base import BaseRepository


class BudgetsRepository(BaseRepository):
    """Persistence for the ``budgets`` collection."""

    collection_name = "budgets"

    def insert(self, document: dict[str, Any]) -> dict[str, Any]:
        result = self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def find_by_id_for_user(self, budget_id: ObjectId, user_id: ObjectId) -> dict[str, Any] | None:
        return self._collection.find_one({"_id": budget_id, "user_id": user_id})

    def list_for_user(self, user_id: ObjectId, month: str) -> list[dict[str, Any]]:
        """All budgets of one month (stable _id order; sorting by category
        name happens in the service layer, which owns the category names)."""
        return list(self._collection.find({"user_id": user_id, "month": month}).sort("_id", 1))

    def exists_for(self, user_id: ObjectId, category_id: ObjectId | None, month: str) -> bool:
        """True when a budget already covers (category, month) for the user.

        ``category_id=None`` matches the "all expenses" budget of the month.
        """
        return (
            self._collection.find_one(
                {"user_id": user_id, "category_id": category_id, "month": month},
                {"_id": 1},
            )
            is not None
        )

    def update_fields(
        self, budget_id: ObjectId, user_id: ObjectId, fields: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Update fields, bump the version, return the updated document."""
        return self._collection.find_one_and_update(
            {"_id": budget_id, "user_id": user_id},
            {
                "$set": {**fields, "updated_at": utcnow()},
                "$inc": {"version": 1},
            },
            return_document=True,
        )

    def delete_for_user(self, budget_id: ObjectId, user_id: ObjectId) -> bool:
        result: DeleteResult = self._collection.delete_one({"_id": budget_id, "user_id": user_id})
        return result.deleted_count == 1

    def count_for_category(self, user_id: ObjectId, category_id: ObjectId) -> int:
        """Budgets referencing a category (blocks category deletion)."""
        return self._collection.count_documents({"user_id": user_id, "category_id": category_id})

    def count_all(self) -> int:
        """Total budgets across all users (admin console)."""
        return self._collection.count_documents({})

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete EVERY document of the user (account deletion cascade)."""
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's full documents (data export; no pagination, no limit)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))
