"""Base repository with shared collection access."""

from __future__ import annotations

from pymongo.collection import Collection
from pymongo.database import Database


class BaseRepository:
    """Thin data-access wrapper over one MongoDB collection."""

    collection_name: str = ""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._collection: Collection = db[self.collection_name]

    @property
    def collection(self) -> Collection:
        """The underlying pymongo collection (used by tests for assertions)."""
        return self._collection
