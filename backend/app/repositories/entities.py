"""Entity repository.

Every query is scoped by ``user_id`` (IDOR protection).
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from pymongo.results import DeleteResult

from app.core.tokens import utcnow
from app.repositories.base import BaseRepository


class EntitiesRepository(BaseRepository):
    """Persistence for the ``entities`` collection."""

    collection_name = "entities"

    def insert(self, document: dict[str, Any]) -> dict[str, Any]:
        result = self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def find_by_id_for_user(self, entity_id: ObjectId, user_id: ObjectId) -> dict[str, Any] | None:
        return self._collection.find_one({"_id": entity_id, "user_id": user_id})

    def list_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """All entities of the user, alphabetically (stable for the UI)."""
        return list(self._collection.find({"user_id": user_id}).sort("name", 1))

    def name_taken(
        self, user_id: ObjectId, name: str, *, exclude_id: ObjectId | None = None
    ) -> bool:
        """True when another entity of the user already uses ``name``."""
        query: dict[str, Any] = {"user_id": user_id, "name": name}
        if exclude_id is not None:
            query["_id"] = {"$ne": exclude_id}
        return self._collection.find_one(query, {"_id": 1}) is not None

    def find_by_ids_for_user(
        self, user_id: ObjectId, ids: list[ObjectId]
    ) -> dict[str, dict[str, Any]]:
        """Map of ``str(_id) -> entity document`` for the given ids."""
        if not ids:
            return {}
        return {
            str(doc["_id"]): doc
            for doc in self._collection.find({"user_id": user_id, "_id": {"$in": ids}})
        }

    def update_fields(
        self, entity_id: ObjectId, user_id: ObjectId, fields: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Update fields, bump the version, return the updated document."""
        return self._collection.find_one_and_update(
            {"_id": entity_id, "user_id": user_id},
            {
                "$set": {**fields, "updated_at": utcnow()},
                "$inc": {"version": 1},
            },
            return_document=True,
        )

    def delete_for_user(self, entity_id: ObjectId, user_id: ObjectId) -> bool:
        result: DeleteResult = self._collection.delete_one({"_id": entity_id, "user_id": user_id})
        return result.deleted_count == 1

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete EVERY document of the user (account deletion cascade)."""
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's full documents (data export; no pagination, no limit)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))
