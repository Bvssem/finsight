"""Branch repository (Sprint 8).

Read-only access to the sandbox demo catalog (branches + ATMs of the demo
bank provider). The catalog is global (not user-scoped); seeding happens in
the service layer on first use.
"""

from __future__ import annotations

from typing import Any

from app.repositories.base import BaseRepository


class BranchesRepository(BaseRepository):
    """Persistence for the ``branches`` collection."""

    collection_name = "branches"

    def count(self) -> int:
        return self._collection.count_documents({})

    def insert_many(self, documents: list[dict[str, Any]]) -> None:
        """Insert the seed catalog; duplicate keys are tolerated (idempotent)."""
        if not documents:
            return
        self._collection.insert_many(documents, ordered=False)

    def list_all(self) -> list[dict[str, Any]]:
        """The whole catalog (bounded: a few dozen demo entries)."""
        return list(self._collection.find({}).sort([("city", 1), ("name", 1)]))
