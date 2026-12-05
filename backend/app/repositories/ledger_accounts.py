"""Ledger account repository (chart of accounts, Sprint 7).

Every query is scoped by ``user_id`` (IDOR protection). Accounts are seeded
at registration and immutable afterwards — the chart is the backbone of the
double-entry journal, so renaming or deleting an account in place would
silently rewrite accounting history.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId

from app.repositories.base import BaseRepository


class LedgerAccountsRepository(BaseRepository):
    """Persistence for the ``ledger_accounts`` collection."""

    collection_name = "ledger_accounts"

    def seed_defaults(self, user_id: ObjectId, documents: list[dict[str, Any]]) -> None:
        """Bulk-insert the default chart of a freshly registered user."""
        if documents:
            self._collection.insert_many(documents)

    def list_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's chart of accounts, ordered by code."""
        return list(self._collection.find({"user_id": user_id}).sort("code", 1))

    def find_by_id_for_user(self, account_id: ObjectId, user_id: ObjectId) -> dict[str, Any] | None:
        return self._collection.find_one({"_id": account_id, "user_id": user_id})

    def find_by_ids_for_user(
        self, user_id: ObjectId, account_ids: list[ObjectId]
    ) -> dict[str, dict[str, Any]]:
        """Fetch several accounts in one query; maps ``str(id) -> document``."""
        if not account_ids:
            return {}
        documents = self._collection.find({"user_id": user_id, "_id": {"$in": account_ids}})
        return {str(doc["_id"]): doc for doc in documents}

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete EVERY document of the user (account deletion cascade)."""
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's full documents (data export; no pagination, no limit)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))
