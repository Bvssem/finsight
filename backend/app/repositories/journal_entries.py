"""Journal entry repository (double-entry ledger, Sprint 7).

Entries are immutable (append-only): corrections are made with reversing
entries, never by updating history. The only mutation is the two-way
reversal link (:meth:`mark_reversed`), which never touches the lines. All
queries are scoped by ``user_id`` (IDOR protection).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.results import DeleteResult, InsertOneResult

from app.core.tokens import utcnow
from app.repositories.base import BaseRepository


class JournalEntriesRepository(BaseRepository):
    """Persistence + aggregations for the ``journal_entries`` collection."""

    collection_name = "journal_entries"

    def insert(self, document: dict[str, Any]) -> dict[str, Any]:
        result: InsertOneResult = self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def find_by_id_for_user(self, entry_id: ObjectId, user_id: ObjectId) -> dict[str, Any] | None:
        return self._collection.find_one({"_id": entry_id, "user_id": user_id})

    def list_for_user(
        self,
        user_id: ObjectId,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        entity_id: ObjectId | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        """Paginated listing, newest first (date, then insertion order)."""
        query: dict[str, Any] = {"user_id": user_id}
        if entity_id is not None:
            query["entity_id"] = entity_id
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

    # ------------------------------------------------------------- reversal

    def mark_reversed(
        self, entry_id: ObjectId, user_id: ObjectId, reversal_id: ObjectId
    ) -> dict[str, Any] | None:
        """Atomically claim the reversal slot on an entry (two-way link).

        The ``reversed_by`` field is set only when it does not exist yet, so
        two concurrent reversals cannot both win; the loser gets ``None``.
        The lines of the entry stay untouched — only the link, ``updated_at``
        and ``version`` change.
        """
        return self._collection.find_one_and_update(
            {"_id": entry_id, "user_id": user_id, "reversed_by": {"$exists": False}},
            {
                "$set": {"reversed_by": reversal_id, "updated_at": utcnow()},
                "$inc": {"version": 1},
            },
            return_document=ReturnDocument.AFTER,
        )

    def delete_by_id_for_user(self, entry_id: ObjectId, user_id: ObjectId) -> bool:
        """Remove one entry (compensation when a reversal loses its race)."""
        result: DeleteResult = self._collection.delete_one(
            {"_id": entry_id, "user_id": user_id}
        )
        return result.deleted_count == 1

    # ------------------------------------------- generated entries (Phase 6)

    def existing_transaction_ids(
        self, user_id: ObjectId, transaction_ids: list[ObjectId]
    ) -> set[ObjectId]:
        """Ids of transactions that already have a generated entry."""
        if not transaction_ids:
            return set()
        cursor = self._collection.find(
            {"user_id": user_id, "transaction_id": {"$in": transaction_ids}},
            {"transaction_id": 1},
        )
        return {doc["transaction_id"] for doc in cursor}

    # ------------------------------------------------------------ aggregations

    def balances_by_account(
        self,
        user_id: ObjectId,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        entity_id: ObjectId | None = None,
    ) -> list[dict[str, Any]]:
        """Debit/credit sums per ledger account over a date window.

        ``[{"_id": account_id, "debit": Decimal128, "credit": Decimal128}, …]``.
        An open-ended window (``date_to`` only) drives the balance sheet; a
        bounded window drives the income statement.
        """
        match: dict[str, Any] = {"user_id": user_id}
        if entity_id is not None:
            match["entity_id"] = entity_id
        if date_from is not None or date_to is not None:
            date_range: dict[str, datetime] = {}
            if date_from is not None:
                date_range["$gte"] = date_from
            if date_to is not None:
                date_range["$lt"] = date_to
            match["date"] = date_range
        return list(
            self._collection.aggregate(
                [
                    {"$match": match},
                    {"$unwind": "$lines"},
                    {
                        "$group": {
                            "_id": "$lines.account_id",
                            "debit": {"$sum": "$lines.debit"},
                            "credit": {"$sum": "$lines.credit"},
                        }
                    },
                ]
            )
        )

    def vat_by_account_month(
        self,
        user_id: ObjectId,
        date_from: datetime,
        date_to: datetime,
        entity_id: ObjectId | None = None,
    ) -> list[dict[str, Any]]:
        """VAT amounts and bases per (account, rate, month, side) in a window.

        Only lines carrying a ``vat_rate`` are aggregated. The month comes
        from the ENTRY date (VAT is declared on the invoice date), and
        quarters are derived in the service layer. ``side`` is "D" when the
        line sits on the debit side and "C" on the credit side — a reversing
        entry mirrors the sides, so the service can subtract reversed VAT
        (signed aggregation, Phase 6).
        """
        match: dict[str, Any] = {
            "user_id": user_id,
            "date": {"$gte": date_from, "$lt": date_to},
        }
        if entity_id is not None:
            match["entity_id"] = entity_id
        return list(
            self._collection.aggregate(
                [
                    {"$match": match},
                    {"$unwind": "$lines"},
                    {"$match": {"lines.vat_rate": {"$ne": None}}},
                    {
                        "$group": {
                            "_id": {
                                "account_id": "$lines.account_id",
                                "rate": "$lines.vat_rate",
                                "year": {"$year": "$date"},
                                "month": {"$month": "$date"},
                                "side": {
                                    "$cond": [{"$gt": ["$lines.debit", 0]}, "D", "C"]
                                },
                            },
                            "vat": {"$sum": "$lines.vat_amount"},
                            "debit": {"$sum": "$lines.debit"},
                            "credit": {"$sum": "$lines.credit"},
                        }
                    },
                ]
            )
        )

    def monthly_account_flows(
        self,
        user_id: ObjectId,
        account_ids: list[ObjectId],
        date_from: datetime,
        date_to: datetime,
        entity_id: ObjectId | None = None,
    ) -> list[dict[str, Any]]:
        """Monthly debit/credit sums over a set of accounts (cash-flow).

        ``[{"_id": {"year": int, "month": int}, "debit": Decimal128,
        "credit": Decimal128}, …]`` — months without movements are absent.
        """
        match: dict[str, Any] = {
            "user_id": user_id,
            "date": {"$gte": date_from, "$lt": date_to},
        }
        if entity_id is not None:
            match["entity_id"] = entity_id
        return list(
            self._collection.aggregate(
                [
                    {"$match": match},
                    {"$unwind": "$lines"},
                    {"$match": {"lines.account_id": {"$in": account_ids}}},
                    {
                        "$group": {
                            "_id": {"year": {"$year": "$date"}, "month": {"$month": "$date"}},
                            "debit": {"$sum": "$lines.debit"},
                            "credit": {"$sum": "$lines.credit"},
                        }
                    },
                ]
            )
        )

    def account_sums(
        self,
        user_id: ObjectId,
        account_ids: list[ObjectId],
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        entity_id: ObjectId | None = None,
    ) -> dict[str, Any]:
        """Total debit/credit sums over a set of accounts in a window.

        Returns ``{"debit": Decimal128, "credit": Decimal128}`` or an empty
        dict when nothing moved (cash-flow opening balance).
        """
        match: dict[str, Any] = {
            "user_id": user_id,
            "lines.account_id": {"$in": account_ids},
        }
        if entity_id is not None:
            match["entity_id"] = entity_id
        if date_from is not None or date_to is not None:
            date_range: dict[str, datetime] = {}
            if date_from is not None:
                date_range["$gte"] = date_from
            if date_to is not None:
                date_range["$lt"] = date_to
            match["date"] = date_range
        rows = list(
            self._collection.aggregate(
                [
                    {"$match": match},
                    {"$unwind": "$lines"},
                    {"$match": {"lines.account_id": {"$in": account_ids}}},
                    {
                        "$group": {
                            "_id": None,
                            "debit": {"$sum": "$lines.debit"},
                            "credit": {"$sum": "$lines.credit"},
                        }
                    },
                ]
            )
        )
        return rows[0] if rows else {}

    def count_all(self) -> int:
        """Total journal entries across all users (admin console)."""
        return self._collection.count_documents({})

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete EVERY document of the user (account deletion cascade)."""
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's full documents (data export; no pagination, no limit)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))
