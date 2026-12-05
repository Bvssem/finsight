"""Notification repository (Sprint 8).

Every query is scoped by ``user_id`` (IDOR protection). The unique
``(user_id, dedupe_key)`` index backs the "one alert per budget, month and
level" rule — a race between two concurrent evaluations cannot duplicate a
notification.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from pymongo.results import UpdateResult

from app.core.tokens import utcnow
from app.repositories.base import BaseRepository


class NotificationsRepository(BaseRepository):
    """Persistence for the ``notifications`` collection."""

    collection_name = "notifications"

    def insert(self, document: dict[str, Any]) -> dict[str, Any]:
        result = self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def insert_if_new(self, document: dict[str, Any]) -> dict[str, Any] | None:
        """Insert unless the ``(user_id, dedupe_key)`` pair already exists.

        Returns the stored document, or ``None`` when a concurrent writer
        raised the same alert first (unique index arbitration).
        """
        try:
            result = self._collection.insert_one(document)
        except DuplicateKeyError:
            return None
        document["_id"] = result.inserted_id
        return document

    def find_by_dedupe_key(self, user_id: ObjectId, dedupe_key: str) -> dict[str, Any] | None:
        return self._collection.find_one({"user_id": user_id, "dedupe_key": dedupe_key})

    def list_for_user(
        self, user_id: ObjectId, *, unread_only: bool = False, limit: int = 20
    ) -> list[dict[str, Any]]:
        """Newest notifications first."""
        query: dict[str, Any] = {"user_id": user_id}
        if unread_only:
            query["read_at"] = None
        return list(
            self._collection.find(query).sort([("created_at", -1), ("_id", -1)]).limit(limit)
        )

    def find_by_id_for_user(
        self, notification_id: ObjectId, user_id: ObjectId
    ) -> dict[str, Any] | None:
        return self._collection.find_one({"_id": notification_id, "user_id": user_id})

    def mark_read(self, notification_id: ObjectId, user_id: ObjectId) -> dict[str, Any] | None:
        """Set ``read_at`` (idempotent); returns the updated document."""
        return self._collection.find_one_and_update(
            {"_id": notification_id, "user_id": user_id, "read_at": None},
            {"$set": {"read_at": utcnow()}},
            return_document=True,
        )

    def mark_all_read(self, user_id: ObjectId) -> int:
        """Mark every unread notification read; returns the updated count."""
        result: UpdateResult = self._collection.update_many(
            {"user_id": user_id, "read_at": None}, {"$set": {"read_at": utcnow()}}
        )
        return result.modified_count

    def count_unread(self, user_id: ObjectId) -> int:
        return self._collection.count_documents({"user_id": user_id, "read_at": None})

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete EVERY notification of the user (account deletion cascade)."""
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's full notification history (data export; no pagination)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))


class NotificationSettingsRepository(BaseRepository):
    """Persistence for the per-user ``notification_settings`` collection."""

    collection_name = "notification_settings"

    def find_for_user(self, user_id: ObjectId) -> dict[str, Any] | None:
        return self._collection.find_one({"user_id": user_id})

    def upsert(self, user_id: ObjectId, fields: dict[str, Any]) -> dict[str, Any]:
        """Create or patch the settings document; returns the final state."""
        document = self._collection.find_one_and_update(
            {"user_id": user_id},
            {
                "$set": {**fields, "user_id": user_id, "updated_at": utcnow()},
                "$setOnInsert": {"created_at": utcnow()},
            },
            upsert=True,
            return_document=True,
        )
        assert document is not None  # upsert=True always returns a document
        return document

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete the settings document (account deletion cascade)."""
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The settings documents of the user (0 or 1; uniform export shape)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))
