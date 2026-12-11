"""VAT-rate settings repository (Phase 6).

Every query is scoped by ``user_id`` (IDOR protection). One document per
user holding the configurable VAT rates; absent document means the default
Tunisian rates (:data:`app.constants.VAT_RATES`) apply.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument

from app.core.tokens import utcnow
from app.repositories.base import BaseRepository


class VatSettingsRepository(BaseRepository):
    """Persistence for the ``vat_settings`` collection."""

    collection_name = "vat_settings"

    def find_for_user(self, user_id: ObjectId) -> dict[str, Any] | None:
        return self._collection.find_one({"user_id": user_id})

    def upsert_rates(self, user_id: ObjectId, rates: list[int]) -> dict[str, Any]:
        """Insert or replace the user's rates; return the stored document."""
        now = utcnow()
        document: dict[str, Any] | None = self._collection.find_one_and_update(
            {"user_id": user_id},
            {
                "$set": {"rates": rates, "updated_at": now},
                "$setOnInsert": {"user_id": user_id, "created_at": now},
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        if document is None:  # pragma: no cover - upsert always returns a document
            raise RuntimeError("VAT settings upsert failed")
        return document

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete the user's settings (account deletion cascade)."""
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's documents (data export; at most one)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))
