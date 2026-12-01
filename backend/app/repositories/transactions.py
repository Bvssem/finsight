"""Transaction repository.

Every query is scoped by ``user_id`` (IDOR protection). Amounts are stored as
BSON Decimal128; this layer never converts money to floats.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo.results import DeleteResult

from app.core.tokens import utcnow
from app.repositories.base import BaseRepository


class TransactionsRepository(BaseRepository):
    """Persistence for the ``transactions`` collection."""

    collection_name = "transactions"

    def insert(self, document: dict[str, Any]) -> dict[str, Any]:
        result = self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def find_by_id_for_user(
        self, transaction_id: ObjectId, user_id: ObjectId
    ) -> dict[str, Any] | None:
        return self._collection.find_one({"_id": transaction_id, "user_id": user_id})

    def list_for_user(
        self,
        user_id: ObjectId,
        *,
        type: str | None = None,
        category_id: ObjectId | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        """Paginated listing, newest first.

        Returns:
            ``(documents, total_matching)`` for the page metadata.
        """
        query: dict[str, Any] = {"user_id": user_id}
        if type is not None:
            query["type"] = type
        if category_id is not None:
            query["category_id"] = category_id
        if date_from is not None or date_to is not None:
            date_range: dict[str, datetime] = {}
            if date_from is not None:
                date_range["$gte"] = date_from
            if date_to is not None:
                date_range["$lte"] = date_to
            query["date"] = date_range

        total = self._collection.count_documents(query)
        documents = list(
            self._collection.find(query)
            .sort([("date", -1), ("_id", -1)])
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
        return documents, total

    def update_fields(
        self, transaction_id: ObjectId, user_id: ObjectId, fields: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Update fields, bump the version, return the updated document."""
        return self._collection.find_one_and_update(
            {"_id": transaction_id, "user_id": user_id},
            {
                "$set": {**fields, "updated_at": utcnow()},
                "$inc": {"version": 1},
            },
            return_document=True,
        )

    def delete_for_user(self, transaction_id: ObjectId, user_id: ObjectId) -> bool:
        result: DeleteResult = self._collection.delete_one(
            {"_id": transaction_id, "user_id": user_id}
        )
        return result.deleted_count == 1

    def count_for_category(self, user_id: ObjectId, category_id: ObjectId) -> int:
        return self._collection.count_documents({"user_id": user_id, "category_id": category_id})
