"""Bank link repository.

Every query is scoped by ``user_id`` (IDOR protection). A unique index on
(user, provider, account) prevents double-linking the same account.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from pymongo.results import DeleteResult

from app.core.tokens import utcnow
from app.repositories.base import BaseRepository


class BankLinksRepository(BaseRepository):
    """Persistence for the ``bank_links`` collection."""

    collection_name = "bank_links"

    def insert(self, document: dict[str, Any]) -> dict[str, Any]:
        result = self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def find_by_id_for_user(self, link_id: ObjectId, user_id: ObjectId) -> dict[str, Any] | None:
        return self._collection.find_one({"_id": link_id, "user_id": user_id})

    def list_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """All links of the user, oldest first (stable UI order)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))

    def exists_for(self, user_id: ObjectId, provider: str, account_id: ObjectId) -> bool:
        return (
            self._collection.find_one(
                {"user_id": user_id, "provider": provider, "account_id": account_id},
                {"_id": 1},
            )
            is not None
        )

    def mark_synced(self, link_id: ObjectId, user_id: ObjectId) -> dict[str, Any] | None:
        """Update ``last_synced_at`` and bump the version."""
        return self._collection.find_one_and_update(
            {"_id": link_id, "user_id": user_id},
            {"$set": {"last_synced_at": utcnow(), "updated_at": utcnow()}, "$inc": {"version": 1}},
            return_document=True,
        )

    def delete_for_user(self, link_id: ObjectId, user_id: ObjectId) -> bool:
        result: DeleteResult = self._collection.delete_one({"_id": link_id, "user_id": user_id})
        return result.deleted_count == 1

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete EVERY document of the user (account deletion cascade)."""
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's full documents (data export; no pagination, no limit)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))
