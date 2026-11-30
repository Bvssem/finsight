"""Audit log repository."""

from __future__ import annotations

from typing import Any

from app.repositories.base import BaseRepository


class AuditLogsRepository(BaseRepository):
    """Persistence for the ``audit_logs`` collection."""

    collection_name = "audit_logs"

    def insert(self, entry: dict[str, Any]) -> None:
        self._collection.insert_one(entry)
