"""Import repository.

Every query is scoped by ``user_id`` (IDOR protection). Import documents
carry their own account snapshot, so no join is needed for listings.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId

from app.core.tokens import utcnow
from app.repositories.base import BaseRepository


class ImportsRepository(BaseRepository):
    """Persistence for the ``imports`` collection (import history)."""

    collection_name = "imports"

    def insert(self, document: dict[str, Any]) -> dict[str, Any]:
        result = self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def find_by_id_for_user(self, import_id: ObjectId, user_id: ObjectId) -> dict[str, Any] | None:
        return self._collection.find_one({"_id": import_id, "user_id": user_id})

    def list_for_user(
        self, user_id: ObjectId, *, page: int = 1, page_size: int = 20
    ) -> tuple[list[dict[str, Any]], int]:
        """Paginated listing, newest first.

        Returns:
            ``(documents, total_matching)`` for the page metadata.
        """
        query = {"user_id": user_id}
        total = self._collection.count_documents(query)
        documents = list(
            self._collection.find(query)
            .sort("created_at", -1)
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
        return documents, total

    def mark_rolled_back(self, import_id: ObjectId, user_id: ObjectId) -> dict[str, Any] | None:
        """Set the status to ``rolled_back`` and bump the version."""
        return self._collection.find_one_and_update(
            {"_id": import_id, "user_id": user_id, "status": "completed"},
            {"$set": {"status": "rolled_back", "updated_at": utcnow()}, "$inc": {"version": 1}},
            return_document=True,
        )

    def count_all(self) -> int:
        """Total imports across all users (admin console)."""
        return self._collection.count_documents({})

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete EVERY document of the user (account deletion cascade)."""
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's full documents (data export; no pagination, no limit)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))
