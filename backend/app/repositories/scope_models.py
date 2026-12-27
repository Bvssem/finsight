"""Scope model metadata repository (task 9).

The ``scope_models`` collection stores one document per **retrain** of a
user's scope classifier: an incrementing ``version``, the data snapshot
counts, the held-out metrics of the 80/20 stratified split and the estimator
description. The model itself is rebuilt deterministically from the user's
transactions (fixed seeds — same data, same model), so no binary artifact and
no pickle is ever persisted: nothing to deserialise, nothing to poison.

Every query is scoped by ``user_id`` (IDOR protection) — one user's model
metadata is never visible to another.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId

from app.repositories.base import BaseRepository


class ScopeModelsRepository(BaseRepository):
    """Persistence for the ``scope_models`` collection."""

    collection_name = "scope_models"

    def insert(self, document: dict[str, Any]) -> dict[str, Any]:
        result = self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def latest_for_user(self, user_id: ObjectId) -> dict[str, Any] | None:
        """The user's most recent model metadata (highest version)."""
        return self._collection.find_one({"user_id": user_id}, sort=[("version", -1)])

    def count_for_user(self, user_id: ObjectId) -> int:
        """How many retrained versions the user has (all of them, any state)."""
        return self._collection.count_documents({"user_id": user_id})

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete EVERY document of the user (account deletion cascade)."""
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's full documents (data export; no pagination, no limit)."""
        return list(self._collection.find({"user_id": user_id}).sort("version", 1))
