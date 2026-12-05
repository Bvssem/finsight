"""Audit log repository.

Reads are paginated and filterable for the admin console (Sprint 8); the
``ix_audit_logs_ts`` / ``ix_audit_logs_user_ts`` indexes back the sort and
the per-user filter.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId

from app.repositories.base import BaseRepository


class AuditLogsRepository(BaseRepository):
    """Persistence for the ``audit_logs`` collection."""

    collection_name = "audit_logs"

    def insert(self, entry: dict[str, Any]) -> None:
        self._collection.insert_one(entry)

    def count_all(self) -> int:
        return self._collection.count_documents({})

    def list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        action: str | None = None,
        user_id: ObjectId | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        """Newest-first paginated entries with optional filters.

        Returns:
            ``(entries, total_matching)`` for the page metadata.
        """
        query: dict[str, Any] = {}
        if action:
            query["action"] = action
        if user_id is not None:
            query["user_id"] = user_id
        total = self._collection.count_documents(query)
        entries = list(
            self._collection.find(query)
            .sort([("ts", -1), ("_id", -1)])
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
        return entries, total
