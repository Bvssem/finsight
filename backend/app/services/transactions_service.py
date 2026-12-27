"""Transaction service: CRUD with IDOR-scoped queries and TND amounts.

Money is handled as ``Decimal`` (3 decimal places) on the way in and stored as
BSON ``Decimal128`` — never floats. Every repository call filters on
``user_id``; a transaction owned by another user is reported as ``not_found``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from bson import ObjectId
from flask import Request, current_app

from app.constants import AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.money import to_decimal128
from app.core.tokens import utcnow
from app.repositories.accounts import AccountsRepository
from app.repositories.categories import CategoriesRepository
from app.repositories.expense_reports import ExpenseReportsRepository
from app.repositories.transactions import TransactionsRepository
from app.schemas.transactions import (
    TransactionCreate,
    TransactionListQuery,
    TransactionUpdate,
    transaction_public,
)
from app.services.audit_service import AuditService


class TransactionService:
    """Business logic for user transactions."""

    def __init__(
        self,
        transactions: TransactionsRepository,
        categories: CategoriesRepository,
        accounts: AccountsRepository,
        audit: AuditService,
        expense_reports: ExpenseReportsRepository | None = None,
    ) -> None:
        self._transactions = transactions
        self._categories = categories
        self._accounts = accounts
        self._audit = audit
        # Optional so non-HTTP construction sites (tests, tooling) stay
        # simple; the app wiring always provides it (Phase 7 deletion guard).
        self._expense_reports = expense_reports

    # ------------------------------------------------------------------ create

    def create(
        self,
        *,
        user_id: ObjectId,
        data: TransactionCreate,
        request: Request,
        client_uuid: str | None = None,
    ) -> dict[str, Any]:
        """Create one transaction.

        ``client_uuid`` (offline sync) is stored for idempotency: a queued
        mutation replayed after a flaky connection is recognized instead of
        being applied twice.
        """
        category_id = self._resolve_category(user_id, data.category_id, data.type)
        account_id = self._resolve_account(user_id, data.account_id)

        now = utcnow()
        document: dict[str, Any] = {
            "user_id": user_id,
            "type": data.type,
            "amount": to_decimal128(data.amount),
            "currency": "TND",
            "category_id": category_id,
            "account_id": account_id,
            "note": data.note,
            "date": data.date,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        if data.scope is not None:
            document["scope"] = data.scope
        if client_uuid is not None:
            document["client_uuid"] = client_uuid
        if data.latitude is not None:
            # The schema guarantees the pair is complete and in range.
            # Coordinates are quasi-identifiers: they are deliberately NOT
            # written to the audit log (only the field names are).
            document["latitude"] = data.latitude
            document["longitude"] = data.longitude
        transaction = self._transactions.insert(document)
        self._audit.log(
            AuditAction.TRANSACTION_CREATE,
            user_id=user_id,
            request=request,
            type=data.type,
            category_id=str(category_id) if category_id else None,
            account_id=str(account_id) if account_id else None,
        )
        return self._serialize(user_id, transaction)

    # ------------------------------------------------------------------ read

    def get(self, *, user_id: ObjectId, transaction_id: ObjectId) -> dict[str, Any]:
        transaction = self._transactions.find_by_id_for_user(transaction_id, user_id)
        if transaction is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Transaction not found.")
        return self._serialize(user_id, transaction)

    def list(self, *, user_id: ObjectId, query: TransactionListQuery) -> dict[str, Any]:
        page_size = min(query.page_size, current_app.config["TRANSACTIONS_MAX_PAGE_SIZE"])
        documents, total = self._transactions.list_for_user(
            user_id,
            type=query.type,
            category_id=ObjectId(query.category_id) if query.category_id else None,
            account_id=ObjectId(query.account_id) if query.account_id else None,
            date_from=query.date_from,
            date_to=query.date_to,
            scope=query.scope,
            has_location=query.has_location,
            q=query.q,
            page=query.page,
            page_size=page_size,
        )
        categories = self._categories_for(user_id, documents)
        accounts = self._accounts_for(user_id, documents)
        return {
            "items": [transaction_public(doc, categories, accounts) for doc in documents],
            "page": query.page,
            "page_size": page_size,
            "total": total,
            "total_pages": max(1, math.ceil(total / page_size)) if total > 0 else 0,
        }

    # ------------------------------------------------------------------ update

    def update(
        self,
        *,
        user_id: ObjectId,
        transaction_id: ObjectId,
        data: TransactionUpdate,
        request: Request,
    ) -> dict[str, Any]:
        existing = self._transactions.find_by_id_for_user(transaction_id, user_id)
        if existing is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Transaction not found.")

        fields: dict[str, Any] = {}
        provided = data.model_fields_set
        # The FINAL category must match the FINAL transaction type.
        final_type = data.type if "type" in provided and data.type else existing["type"]

        if "type" in provided and data.type != existing["type"]:
            fields["type"] = data.type
        if "amount" in provided and data.amount is not None:
            fields["amount"] = to_decimal128(data.amount)
        if "category_id" in provided:
            fields["category_id"] = self._resolve_category(user_id, data.category_id, final_type)
        elif final_type != existing["type"] and existing.get("category_id") is not None:
            # Type flip: the retained category must match the new type too.
            self._assert_category_matches_type(user_id, existing["category_id"], final_type)
        if "account_id" in provided:
            # Explicit set (or detach with ""/null); retained otherwise.
            fields["account_id"] = self._resolve_account(user_id, data.account_id)
        if "note" in provided and data.note != existing.get("note"):
            fields["note"] = data.note
        if "date" in provided and data.date is not None:
            fields["date"] = data.date.replace(microsecond=0)
        if "scope" in provided:
            # Explicit set, clear (""/null) or keep — mirrors account_id rules.
            fields["scope"] = data.scope

        # The schema guarantees the pair rule; ``None``/``None`` clears.
        # Like ``note``, an identical pair is not written (no version bump on
        # a no-op edit). Coordinate values are never audited (quasi-identifiers).
        location_touched = "latitude" in provided or "longitude" in provided
        if location_touched and (
            data.latitude != existing.get("latitude") or data.longitude != existing.get("longitude")
        ):
            fields["latitude"] = data.latitude
            fields["longitude"] = data.longitude

        if not fields:
            return self._serialize(user_id, existing)  # no-op keeps the version

        updated = self._transactions.update_fields(transaction_id, user_id, fields)
        if updated is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Transaction not found.")
        self._audit.log(
            AuditAction.TRANSACTION_UPDATE,
            user_id=user_id,
            request=request,
            fields=sorted(fields),
        )
        return self._serialize(user_id, updated)

    # ------------------------------------------------------------------ delete

    def delete(self, *, user_id: ObjectId, transaction_id: ObjectId, request: Request) -> None:
        # Phase 7: a transaction referenced by a non-rejected expense report
        # is part of a pending/decided note de frais — it must be removed from
        # the report (or the report deleted) first.
        if self._expense_reports is not None:
            report = self._expense_reports.find_non_rejected_containing(user_id, transaction_id)
            if report is not None:
                raise ApiError(
                    409,
                    ErrorCode.TRANSACTION_IN_EXPENSE_REPORT,
                    "The transaction is part of an expense report.",
                    details={"report_id": str(report["_id"]), "report_title": report["title"]},
                )
        deleted = self._transactions.delete_for_user(transaction_id, user_id)
        if not deleted:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Transaction not found.")
        self._audit.log(AuditAction.TRANSACTION_DELETE, user_id=user_id, request=request)

    # ------------------------------------------------------------------ helpers

    def serialize(self, user_id: ObjectId, transaction: dict[str, Any]) -> dict[str, Any]:
        """Public serialization of one transaction (sync pull, batch results)."""
        return self._serialize(user_id, transaction)

    def _resolve_category(
        self, user_id: ObjectId, category_id: str | None, expected_type: str
    ) -> ObjectId | None:
        """Validate the referenced category: owned, existing, matching kind."""
        if category_id is None:
            return None
        parsed = ObjectId(category_id)
        category = self._categories.find_by_id_for_user(parsed, user_id)
        if category is None:
            # Unknown or foreign: same error, no existence leak.
            raise ApiError(422, ErrorCode.CATEGORY_NOT_FOUND, "Unknown category.")
        if category["kind"] != expected_type:
            # An expense must use an expense category (and income likewise).
            raise ApiError(
                422,
                ErrorCode.CATEGORY_KIND_MISMATCH,
                "The category does not match the transaction type.",
            )
        return parsed

    def _assert_category_matches_type(
        self, user_id: ObjectId, category_id: ObjectId, expected_type: str
    ) -> None:
        """Re-validate a retained category when only the type changes."""
        category = self._categories.find_by_id_for_user(category_id, user_id)
        if category is not None and category["kind"] != expected_type:
            raise ApiError(
                422,
                ErrorCode.CATEGORY_KIND_MISMATCH,
                "The category does not match the transaction type.",
            )

    def _resolve_account(self, user_id: ObjectId, account_id: str | None) -> ObjectId | None:
        """Validate the referenced account: owned, existing, not archived.

        Archived accounts keep their history but no longer accept new or
        reassigned transactions (a closed account must stay frozen).
        """
        if account_id is None:
            return None
        parsed = ObjectId(account_id)
        account = self._accounts.find_by_id_for_user(parsed, user_id)
        if account is None:
            # Unknown or foreign: same error, no existence leak.
            raise ApiError(422, ErrorCode.ACCOUNT_NOT_FOUND, "Unknown account.")
        if account["archived"]:
            raise ApiError(
                422,
                ErrorCode.ACCOUNT_ARCHIVED,
                "This account is archived and no longer accepts transactions.",
            )
        return parsed

    def _categories_for(
        self, user_id: ObjectId, documents: Sequence[dict[str, Any]]
    ) -> dict[str, dict[str, Any]]:
        ids = [doc["category_id"] for doc in documents if doc.get("category_id") is not None]
        return self._categories.find_by_ids_for_user(user_id, ids)

    def _accounts_for(
        self, user_id: ObjectId, documents: Sequence[dict[str, Any]]
    ) -> dict[str, dict[str, Any]]:
        ids = [doc["account_id"] for doc in documents if doc.get("account_id") is not None]
        return self._accounts.find_by_ids_for_user(user_id, ids)

    def _serialize(self, user_id: ObjectId, transaction: dict[str, Any]) -> dict[str, Any]:
        categories = self._categories_for(user_id, [transaction])
        accounts = self._accounts_for(user_id, [transaction])
        return transaction_public(transaction, categories, accounts)
