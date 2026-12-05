"""Asset repository (immobilisations, Sprint 7).

Every query is scoped by ``user_id`` (IDOR protection). Depreciation is
never stored — it is recomputed from (purchase_value, salvage_value,
purchase_date, useful_years) so the schedule can never drift from the
asset's definition.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from pymongo.results import DeleteResult, InsertOneResult

from app.repositories.base import BaseRepository


class AssetsRepository(BaseRepository):
    """Persistence for the ``assets`` collection."""

    collection_name = "assets"

    def insert(self, document: dict[str, Any]) -> dict[str, Any]:
        result: InsertOneResult = self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def find_by_id_for_user(self, asset_id: ObjectId, user_id: ObjectId) -> dict[str, Any] | None:
        return self._collection.find_one({"_id": asset_id, "user_id": user_id})

    def list_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's assets, newest purchase first."""
        return list(
            self._collection.find({"user_id": user_id}).sort([("purchase_date", -1), ("_id", -1)])
        )

    def name_exists_for_user(
        self, user_id: ObjectId, name: str, exclude_id: ObjectId | None = None
    ) -> bool:
        query: dict[str, Any] = {"user_id": user_id, "name": name}
        if exclude_id is not None:
            query["_id"] = {"$ne": exclude_id}
        return self._collection.find_one(query, {"_id": 1}) is not None

    def delete_for_user(self, asset_id: ObjectId, user_id: ObjectId) -> bool:
        result: DeleteResult = self._collection.delete_one({"_id": asset_id, "user_id": user_id})
        return result.deleted_count == 1

    def count_all(self) -> int:
        """Total assets across all users (admin console)."""
        return self._collection.count_documents({})

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete EVERY document of the user (account deletion cascade)."""
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's full documents (data export; no pagination, no limit)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))
