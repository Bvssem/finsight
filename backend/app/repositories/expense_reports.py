"""Expense report repository (notes de frais, Phase 7).

Every owner query is scoped by ``user_id`` (IDOR protection). ``total`` is
stored as BSON Decimal128; this layer never converts money to floats.

The ``claimed_transaction_ids`` mirror field backs the unique partial index
``ux_expense_reports_claims``: while a report is NOT rejected it mirrors
``transaction_ids`` so the database itself enforces "one transaction in at
most one non-rejected report"; rejecting a report $unset-s the field, which
releases its transactions for another report.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from pymongo.results import DeleteResult

from app.core.tokens import utcnow
from app.repositories.base import BaseRepository

#: Statuses that keep claiming their transactions.
CLAIMING_STATUSES: tuple[str, ...] = ("draft", "submitted", "approved")


class ExpenseReportsRepository(BaseRepository):
    """Persistence for the ``expense_reports`` collection."""

    collection_name = "expense_reports"

    def insert(self, document: dict[str, Any]) -> dict[str, Any]:
        result = self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def find_by_id_for_user(self, report_id: ObjectId, user_id: ObjectId) -> dict[str, Any] | None:
        return self._collection.find_one({"_id": report_id, "user_id": user_id})

    def find_by_id(self, report_id: ObjectId) -> dict[str, Any] | None:
        """Any owner (admin approve/reject looks the report up globally)."""
        return self._collection.find_one({"_id": report_id})

    def list_for_user(
        self,
        user_id: ObjectId,
        *,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        """Paginated listing, newest first.

        Returns:
            ``(documents, total_matching)`` for the page metadata.
        """
        query: dict[str, Any] = {"user_id": user_id}
        if status is not None:
            query["status"] = status
        total = self._collection.count_documents(query)
        documents = list(
            self._collection.find(query)
            .sort([("created_at", -1), ("_id", -1)])
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
        return documents, total

    def update_fields(
        self, report_id: ObjectId, user_id: ObjectId, fields: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Update fields, bump the version, return the updated document."""
        return self._collection.find_one_and_update(
            {"_id": report_id, "user_id": user_id},
            {
                "$set": {**fields, "updated_at": utcnow()},
                "$inc": {"version": 1},
            },
            return_document=True,
        )

    def delete_for_user(self, report_id: ObjectId, user_id: ObjectId) -> bool:
        result: DeleteResult = self._collection.delete_one({"_id": report_id, "user_id": user_id})
        return result.deleted_count == 1

    # ------------------------------------------------------- status machine

    def submit(
        self, report_id: ObjectId, user_id: ObjectId, fields: dict[str, Any]
    ) -> dict[str, Any] | None:
        """draft -> submitted, guarded on the current status inside the update
        (two concurrent submits can never both win)."""
        return self._collection.find_one_and_update(
            {"_id": report_id, "user_id": user_id, "status": "draft"},
            {
                "$set": {**fields, "status": "submitted", "updated_at": utcnow()},
                "$inc": {"version": 1},
            },
            return_document=True,
        )

    def reopen_and_update(
        self, report_id: ObjectId, user_id: ObjectId, fields: dict[str, Any]
    ) -> dict[str, Any] | None:
        """rejected -> draft while applying the edit (the only path out of
        ``rejected``); still guarded on the status atomically."""
        return self._collection.find_one_and_update(
            {"_id": report_id, "user_id": user_id, "status": "rejected"},
            {
                "$set": {**fields, "status": "draft", "updated_at": utcnow()},
                "$unset": {"decided_at": "", "decided_by": "", "rejection_reason": ""},
                "$inc": {"version": 1},
            },
            return_document=True,
        )

    def decide(
        self,
        report_id: ObjectId,
        *,
        exclude_owner: ObjectId,
        decision: str,
        fields: dict[str, Any],
        release_claims: bool,
    ) -> dict[str, Any] | None:
        """submitted -> approved | rejected, for an admin who is NOT the owner.

        The ``exclude_owner`` guard is part of the same atomic update as the
        status transition: an admin can never decide their own report, even
        under a concurrent role change. ``release_claims`` frees the claimed
        transactions (rejection) so another report may reference them.
        """
        update: dict[str, Any] = {
            "$set": {**fields, "status": decision, "updated_at": utcnow()},
            "$inc": {"version": 1},
        }
        if release_claims:
            update["$unset"] = {"claimed_transaction_ids": ""}
        return self._collection.find_one_and_update(
            {
                "_id": report_id,
                "status": "submitted",
                "user_id": {"$ne": exclude_owner},
            },
            update,
            return_document=True,
        )

    # --------------------------------------------------------- claim queries

    def count_non_rejected_for_transactions(
        self,
        user_id: ObjectId,
        transaction_ids: list[ObjectId],
        *,
        exclude_report_id: ObjectId | None = None,
    ) -> int:
        """Non-rejected reports (other than ``exclude_report_id``) already
        referencing any of ``transaction_ids`` — the pre-check that produces a
        precise error message; the unique index stays the real guarantee."""
        query: dict[str, Any] = {
            "user_id": user_id,
            "transaction_ids": {"$in": transaction_ids},
            "status": {"$ne": "rejected"},
        }
        if exclude_report_id is not None:
            query["_id"] = {"$ne": exclude_report_id}
        return self._collection.count_documents(query)

    def find_non_rejected_containing(
        self, user_id: ObjectId, transaction_id: ObjectId
    ) -> dict[str, Any] | None:
        """One non-rejected report referencing the transaction (deletion guard)."""
        return self._collection.find_one(
            {
                "user_id": user_id,
                "transaction_ids": transaction_id,
                "status": {"$ne": "rejected"},
            },
            {"_id": 1, "title": 1},
        )

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete EVERY document of the user (account deletion cascade)."""
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's full documents (data export; no pagination, no limit)."""
        return list(self._collection.find({"user_id": user_id}).sort("_id", 1))
