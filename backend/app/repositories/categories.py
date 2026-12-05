"""Category repository.

Every query is scoped by ``user_id`` (IDOR protection): a category that does
not belong to the requesting user is indistinguishable from a missing one.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from pymongo.results import DeleteResult, InsertOneResult

from app.core.tokens import utcnow
from app.repositories.base import BaseRepository


class CategoriesRepository(BaseRepository):
    """Persistence for the ``categories`` collection."""

    collection_name = "categories"

    def insert(self, document: dict[str, Any]) -> dict[str, Any]:
        result: InsertOneResult = self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def seed_defaults(self, user_id: ObjectId, documents: list[dict[str, Any]]) -> None:
        """Bulk-insert the default categories of a freshly registered user."""
        if documents:
            self._collection.insert_many(documents)

    def find_by_id_for_user(
        self, category_id: ObjectId, user_id: ObjectId
    ) -> dict[str, Any] | None:
        return self._collection.find_one({"_id": category_id, "user_id": user_id})

    def list_for_user(self, user_id: ObjectId, kind: str | None = None) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"user_id": user_id}
        if kind is not None:
            query["kind"] = kind
        return list(self._collection.find(query).sort([("kind", 1), ("name", 1)]))

    def name_exists_for_user(
        self,
        user_id: ObjectId,
        name: str,
        kind: str,
        exclude_id: ObjectId | None = None,
    ) -> bool:
        """True when (user, kind, name) already exists (uniqueness pre-check)."""
        query: dict[str, Any] = {"user_id": user_id, "kind": kind, "name": name}
        if exclude_id is not None:
            query["_id"] = {"$ne": exclude_id}
        return self._collection.find_one(query, {"_id": 1}) is not None

    def update_fields(
        self, category_id: ObjectId, user_id: ObjectId, fields: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Update fields, bump the version, return the updated document."""
        return self._collection.find_one_and_update(
            {"_id": category_id, "user_id": user_id},
            {
                "$set": {**fields, "updated_at": utcnow()},
                "$inc": {"version": 1},
            },
            return_document=True,
        )

    def delete_for_user(self, category_id: ObjectId, user_id: ObjectId) -> bool:
        result: DeleteResult = self._collection.delete_one({"_id": category_id, "user_id": user_id})
        return result.deleted_count == 1

    def find_by_ids_for_user(
        self, user_id: ObjectId, category_ids: list[ObjectId]
    ) -> dict[str, dict[str, Any]]:
        """Fetch several categories in one query; maps ``str(id) -> document``."""
        if not category_ids:
            return {}
        documents = self._collection.find({"user_id": user_id, "_id": {"$in": category_ids}})
        return {str(doc["_id"]): doc for doc in documents}

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete EVERY document of the user (account deletion cascade)."""
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's full documents (data export; no pagination, no limit)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))
