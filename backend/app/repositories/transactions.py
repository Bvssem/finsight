"""Transaction repository.

Every query is scoped by ``user_id`` (IDOR protection). Amounts are stored as
BSON Decimal128; this layer never converts money to floats.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import Decimal128, ObjectId
from pymongo.results import DeleteResult

from app.constants import TRANSACTION_SCOPES
from app.core.text import contains_pattern, normalize_text
from app.core.tokens import utcnow
from app.repositories.base import BaseRepository


class TransactionsRepository(BaseRepository):
    """Persistence for the ``transactions`` collection.

    Every write keeps the ``note_norm`` search copy in sync with ``note``
    (casefolded, accents stripped) so the ``q`` text search works regardless
    of case or diacritics — MongoDB collations are ignored by ``$regex``.
    """

    collection_name = "transactions"

    def insert(self, document: dict[str, Any]) -> dict[str, Any]:
        document["note_norm"] = normalize_text(document.get("note"))
        result = self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def insert_many(self, documents: list[dict[str, Any]]) -> list[ObjectId]:
        """Bulk insert (imports, bank sync); returns the inserted ids in order."""
        if not documents:
            return []
        for document in documents:
            document["note_norm"] = normalize_text(document.get("note"))
        result = self._collection.insert_many(documents)
        return list(result.inserted_ids)

    def find_by_id_for_user(
        self, transaction_id: ObjectId, user_id: ObjectId
    ) -> dict[str, Any] | None:
        return self._collection.find_one({"_id": transaction_id, "user_id": user_id})

    def find_by_ids_for_user(
        self, user_id: ObjectId, transaction_ids: list[ObjectId]
    ) -> list[dict[str, Any]]:
        """Fetch several transactions in one query (expense reports, Phase 7).

        Only the user's own documents are returned — a foreign id simply
        stays missing from the result (IDOR-safe by construction).
        """
        if not transaction_ids:
            return []
        return list(self._collection.find({"user_id": user_id, "_id": {"$in": transaction_ids}}))

    def list_for_user(
        self,
        user_id: ObjectId,
        *,
        type: str | None = None,
        category_id: ObjectId | None = None,
        account_id: ObjectId | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        scope: str | None = None,
        has_location: bool | None = None,
        q: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        """Paginated listing, newest first.

        ``has_location`` restricts the page to geolocated (``True``) or
        non-geolocated (``False``) transactions — the map screen uses
        ``True`` so unlocated rows never waste a page slot.

        ``q`` is a substring text search over the note, case- and
        accent-insensitive: it is normalized the same way as the stored
        ``note_norm`` copy and matched as an escaped regex.

        Returns:
            ``(documents, total_matching)`` for the page metadata.
        """
        query: dict[str, Any] = {"user_id": user_id}
        if type is not None:
            query["type"] = type
        if category_id is not None:
            query["category_id"] = category_id
        if account_id is not None:
            query["account_id"] = account_id
        if scope is not None:
            query["scope"] = scope

        if has_location is True:
            # $ne: None matches only documents with a stored, non-null pair.
            query["latitude"] = {"$ne": None}
        elif has_location is False:
            query["latitude"] = None

        if q:
            query["note_norm"] = {"$regex": contains_pattern(q)}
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
        """Update fields, bump the version, return the updated document.

        A ``note`` change also refreshes its ``note_norm`` search copy.
        """
        update: dict[str, Any] = {**fields}
        if "note" in update:
            update["note_norm"] = normalize_text(update.get("note"))
        return self._collection.find_one_and_update(
            {"_id": transaction_id, "user_id": user_id},
            {
                "$set": {**update, "updated_at": utcnow()},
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

    def count_for_account(self, user_id: ObjectId, account_id: ObjectId) -> int:
        return self._collection.count_documents({"user_id": user_id, "account_id": account_id})

    def count_all(self) -> int:
        return self._collection.count_documents({})

    # ------------------------------------------------- imports & bank (Sprint 5)

    def delete_by_import_for_user(self, user_id: ObjectId, import_id: ObjectId) -> int:
        """Delete every transaction created by one import (rollback).

        Returns the number of deleted documents.
        """
        result: DeleteResult = self._collection.delete_many(
            {"user_id": user_id, "import_id": import_id}
        )
        return result.deleted_count

    def ids_for_import(self, user_id: ObjectId, import_id: ObjectId) -> list[ObjectId]:
        """Ids of the transactions one import created (rollback guard, Phase 7)."""
        return [
            document["_id"]
            for document in self._collection.find(
                {"user_id": user_id, "import_id": import_id}, {"_id": 1}
            )
        ]

    def existing_external_ids(self, user_id: ObjectId, external_ids: list[str]) -> set[str]:
        """Which of ``external_ids`` already exist for this user (sync dedupe)."""
        if not external_ids:
            return set()
        cursor = self._collection.find(
            {"user_id": user_id, "external_id": {"$in": external_ids}},
            {"external_id": 1},
        )
        return {document["external_id"] for document in cursor}

    def existing_duplicate_keys(
        self,
        user_id: ObjectId,
        dates: list[datetime],
    ) -> set[tuple[Any, ...]]:
        """Duplicate-detection key tuples of this user's transactions on ``dates``.

        A key is ``(account_id, date, type, amount, category_id)`` with the
        amount as an exact ``Decimal`` (TND, 3 decimals). The query is scoped
        by ``user_id`` (IDOR: another user's identical transaction is never a
        duplicate) and uses the ``ix_transactions_user_date`` index prefix.
        """
        if not dates:
            return set()
        cursor = self._collection.find(
            {"user_id": user_id, "date": {"$in": dates}},
            {"account_id": 1, "date": 1, "type": 1, "amount": 1, "category_id": 1, "_id": 0},
        )
        keys: set[tuple[Any, ...]] = set()
        for document in cursor:
            amount = document["amount"]
            keys.add(
                (
                    document.get("account_id"),
                    document["date"],
                    document["type"],
                    amount.to_decimal() if isinstance(amount, Decimal128) else amount,
                    document.get("category_id"),
                )
            )
        return keys

    # ------------------------------------------- offline sync & ML (Sprint 8)

    def find_client_ids_for_user(self, user_id: ObjectId, client_ids: list[str]) -> set[str]:
        """Which offline-queued ``client_uuid`` values were already applied."""
        if not client_ids:
            return set()
        cursor = self._collection.find(
            {"user_id": user_id, "client_uuid": {"$in": client_ids}},
            {"client_uuid": 1},
        )
        return {document["client_uuid"] for document in cursor}

    def list_updated_since(
        self,
        user_id: ObjectId,
        *,
        since: datetime | None = None,
        page: int = 1,
        page_size: int = 100,
    ) -> tuple[list[dict[str, Any]], int]:
        """Transactions ordered by ``updated_at`` ASC for incremental pulls.

        ``since`` excluded (strictly greater than) so a client replaying its
        cursor never sees the boundary document twice. Omitting ``since``
        returns the newest page (initial device sync).
        """
        query: dict[str, Any] = {"user_id": user_id}
        if since is not None:
            query["updated_at"] = {"$gt": since}
        total = self._collection.count_documents(query)
        documents = list(
            self._collection.find(query)
            .sort([("updated_at", 1), ("_id", 1)])
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
        return documents, total

    def training_samples(self, user_id: ObjectId, *, limit: int = 2000) -> list[dict[str, Any]]:
        """Newest labelled transactions (note + category + type) for ML."""
        return list(
            self._collection.find(
                {
                    "user_id": user_id,
                    "note": {"$nin": [None, ""]},
                    "category_id": {"$ne": None},
                },
                {"note": 1, "category_id": 1, "type": 1, "_id": 0},
            )
            .sort("_id", -1)
            .limit(limit)
        )

    def scope_training_samples(
        self, user_id: ObjectId, *, limit: int = 2000
    ) -> list[dict[str, Any]]:
        """Newest scope-labelled transactions (note + scope) for the classifier.

        Task 9: only transactions that carry BOTH a note (the TF-IDF input)
        and a scope (the label) train the per-user model. Scoped by
        ``user_id`` like every other query — another user's transactions are
        never part of a model.
        """
        return list(
            self._collection.find(
                {
                    "user_id": user_id,
                    "note": {"$nin": [None, ""]},
                    "scope": {"$in": list(TRANSACTION_SCOPES)},
                },
                {"note": 1, "scope": 1, "_id": 0},
            )
            .sort("_id", -1)
            .limit(limit)
        )

    def unlabeled_for_user(self, user_id: ObjectId, *, limit: int = 100) -> list[dict[str, Any]]:
        """Newest uncategorized transactions that still carry a note.

        Auto-label input (Phase 4): a transaction without a note cannot be
        classified, and one already categorized needs no help.
        """
        return list(
            self._collection.find(
                {
                    "user_id": user_id,
                    "category_id": None,
                    "note": {"$nin": [None, ""]},
                }
            )
            .sort([("date", -1), ("_id", -1)])
            .limit(limit)
        )

    def expenses_since(
        self, user_id: ObjectId, *, date_from: datetime, limit: int = 2000
    ) -> list[dict[str, Any]]:
        """The user's expenses since ``date_from``, OLDEST FIRST.

        The anomaly detector and the recommendation rules walk history in
        chronological order; the sort happens here so the service layer
        never re-sorts unbounded data.
        """
        return list(
            self._collection.find(
                {"user_id": user_id, "type": "expense", "date": {"$gte": date_from}}
            )
            .sort([("date", 1), ("_id", 1)])
            .limit(limit)
        )

    def expenses_between(
        self, user_id: ObjectId, *, date_from: datetime, date_to: datetime, limit: int = 2000
    ) -> list[dict[str, Any]]:
        """The user's expenses with ``date_from <= date < date_to``, OLDEST FIRST.

        Assistant questions (Task 8) work on one calendar month at a time;
        the half-open window matches :func:`app.schemas.budgets.month_bounds`.
        """
        return list(
            self._collection.find(
                {
                    "user_id": user_id,
                    "type": "expense",
                    "date": {"$gte": date_from, "$lt": date_to},
                }
            )
            .sort([("date", 1), ("_id", 1)])
            .limit(limit)
        )

    def count_by_user(self) -> dict[str, int]:
        """user_id -> transaction count (one aggregation, admin console)."""
        rows = self._collection.aggregate(
            [{"$group": {"_id": "$user_id", "count": {"$sum": 1}}}],
        )
        return {str(row["_id"]): int(row["count"]) for row in rows}

    # ----------------------------------------------------- receipt matching (Sprint 6)

    def list_amount_matches(
        self,
        user_id: ObjectId,
        amount: Any,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Expense transactions matching an OCR amount exactly (TND).

        ``amount`` is a BSON Decimal128. The optional date window (inclusive)
        comes from the receipt matching tolerance; the service re-ranks the
        candidates by date proximity.
        """
        query: dict[str, Any] = {"user_id": user_id, "type": "expense", "amount": amount}
        if date_from is not None or date_to is not None:
            query["date"] = {}
            if date_from is not None:
                query["date"]["$gte"] = date_from
            if date_to is not None:
                query["date"]["$lte"] = date_to
        return list(self._collection.find(query).sort("date", -1).limit(limit))

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete EVERY document of the user (account deletion cascade)."""
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's full documents (data export; no pagination, no limit)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))
