"""Journal entry repository (double-entry ledger, Sprint 7).

Entries are immutable (append-only): corrections are made with reversing
entries, never by rewriting history. The single update path is the Phase 6
``mark_reversed`` link metadata (``reversed_by``) — accounting content
(dates, lines, amounts) is never touched. All queries are scoped by
``user_id`` (IDOR protection).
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

    def mark_reversed(
        self, entry_id: ObjectId, user_id: ObjectId, reversal_id: ObjectId
    ) -> dict[str, Any] | None:
        """Atomically claim the reversal slot on one entry (Phase 6).

        The filter enforces the ledger rules — same user, not already
        reversed, not a reversal itself — so two concurrent callers can
        never both win; the loser gets ``None``. Only the link metadata
        (``reversed_by``) and its bookkeeping fields change; the accounting
        content (dates, lines, amounts) is never rewritten.
        """
        return self._collection.find_one_and_update(
            {
                "_id": entry_id,
                "user_id": user_id,
                "reversal_of": {"$exists": False},
                "reversed_by": {"$exists": False},
            },
            {
                "$set": {"reversed_by": reversal_id, "updated_at": utcnow()},
                "$inc": {"version": 1},
            },
            return_document=ReturnDocument.AFTER,
        )

    def delete_by_id_for_user(self, entry_id: ObjectId, user_id: ObjectId) -> bool:
        """Remove one entry (compensation when a reversal loses its race)."""
        result: DeleteResult = self._collection.delete_one({"_id": entry_id, "user_id": user_id})
        return result.deleted_count == 1

    def list_for_user(
        self,
        user_id: ObjectId,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        """Paginated listing, newest first (date, then insertion order)."""
        query: dict[str, Any] = {"user_id": user_id}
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

    # ------------------------------------------------------------ aggregations

    def balances_by_account(
        self,
        user_id: ObjectId,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Debit/credit sums per ledger account over a date window.

        ``[{"_id": account_id, "debit": Decimal128, "credit": Decimal128}, …]``.
        An open-ended window (``date_to`` only) drives the balance sheet; a
        bounded window drives the income statement.
        """
        match: dict[str, Any] = {"user_id": user_id}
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

    def flows_by_account_month(
        self, user_id: ObjectId, date_from: datetime, date_to: datetime
    ) -> list[dict[str, Any]]:
        """Debit/credit sums per (ledger account, calendar month) in a window.

        Phase 7 (cash-flow report): the service filters these rows down to
        the treasury (cash/bank) accounts, so a month's net flow is simply
        ``debit - credit`` summed over the class-5 accounts — internal
        transfers between two treasury accounts net to zero, as they should.
        """
        return list(
            self._collection.aggregate(
                [
                    {
                        "$match": {
                            "user_id": user_id,
                            "date": {"$gte": date_from, "$lt": date_to},
                        }
                    },
                    {"$unwind": "$lines"},
                    {
                        "$group": {
                            "_id": {
                                "account_id": "$lines.account_id",
                                "year": {"$year": "$date"},
                                "month": {"$month": "$date"},
                            },
                            "debit": {"$sum": "$lines.debit"},
                            "credit": {"$sum": "$lines.credit"},
                        }
                    },
                ]
            )
        )

    def vat_by_account_month(
        self, user_id: ObjectId, date_from: datetime, date_to: datetime
    ) -> list[dict[str, Any]]:
        """VAT amounts and bases per (account, rate, month) in a window.

        Only lines carrying a ``vat_rate`` are aggregated. The month comes
        from the ENTRY date (VAT is declared on the invoice date), and
        quarters are derived in the service layer. ``base_signed`` and
        ``vat_signed`` (Phase 6) carry the side sign so a reversing entry —
        same amounts, opposite sides — subtracts instead of adding.
        """
        return list(
            self._collection.aggregate(
                [
                    {
                        "$match": {
                            "user_id": user_id,
                            "date": {"$gte": date_from, "$lt": date_to},
                        }
                    },
                    {"$unwind": "$lines"},
                    {"$match": {"lines.vat_rate": {"$ne": None}}},
                    {
                        "$group": {
                            "_id": {
                                "account_id": "$lines.account_id",
                                "rate": "$lines.vat_rate",
                                "year": {"$year": "$date"},
                                "month": {"$month": "$date"},
                            },
                            "vat": {"$sum": "$lines.vat_amount"},
                            "debit": {"$sum": "$lines.debit"},
                            "credit": {"$sum": "$lines.credit"},
                            # Phase 6: signed sums — the side sign lets the
                            # service net reversing entries (sides swapped)
                            # instead of adding their VAT back.
                            "base_signed": {
                                "$sum": {"$subtract": ["$lines.credit", "$lines.debit"]}
                            },
                            "vat_signed": {
                                "$sum": {
                                    "$multiply": [
                                        "$lines.vat_amount",
                                        {"$cond": [{"$gt": ["$lines.credit", 0]}, 1, -1]},
                                    ]
                                }
                            },
                        }
                    },
                ]
            )
        )

    def count_all(self) -> int:
        """Total journal entries across all users (admin console)."""
        return self._collection.count_documents({})

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete EVERY document of the user (account deletion cascade)."""
        result: DeleteResult = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's full documents (data export; no pagination, no limit)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))
