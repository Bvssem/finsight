"""Offline synchronization service (Sprint 8).

Semantics:

* **Idempotent creates** — every queued create carries a ``client_id``;
  it is stored on the transaction (unique per user) and a replay reports
  ``duplicate`` instead of inserting twice. Survives crashes, retries and
  flaky mobile networks.
* **Per-item isolation** — each item is validated and applied on its own;
  a failing row gets ``status: "error"`` with the backend error code, and
  never blocks the rest of the queue.
* **Idempotent deletes** — deleting a transaction that is already gone
  reports ``noop`` (the outcome the offline client wanted is already true).
* **Incremental pulls** — ``GET /sync/pull?since=`` walks the user's
  transactions ordered by ``updated_at`` ascending; the response carries
  the next cursor (``server_time``). Deletions are not tombstoned in v1:
  a device syncing after a remote delete simply stops seeing the item.

All writes reuse :class:`TransactionService`, so the same TND money rules,
category/account checks and audit trail apply online and offline.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from flask import Request
from pydantic import ValidationError

from app.constants import AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.tokens import utcnow
from app.repositories.transactions import TransactionsRepository
from app.schemas.sync import SyncPullQuery, SyncPushItem, SyncPushRequest
from app.schemas.transactions import TransactionCreate, TransactionUpdate
from app.services.audit_service import AuditService
from app.services.transactions_service import TransactionService

STATUS_APPLIED = "applied"
STATUS_DUPLICATE = "duplicate"
STATUS_NOOP = "noop"
STATUS_ERROR = "error"


class SyncService:
    """Business logic for the offline queue."""

    def __init__(
        self,
        transactions_repo: TransactionsRepository,
        transactions: TransactionService,
        audit: AuditService,
    ) -> None:
        self._repo = transactions_repo
        self._transactions = transactions
        self._audit = audit

    # ------------------------------------------------------------------ push

    def push(
        self, *, user_id: ObjectId, payload: SyncPushRequest, request: Request
    ) -> dict[str, Any]:
        """Apply a batch of queued mutations, item by item."""
        create_client_ids = [item.client_id for item in payload.items if item.op == "create"]
        already_applied = self._repo.find_client_ids_for_user(user_id, create_client_ids)

        results: list[dict[str, Any]] = []
        for item in payload.items:
            results.append(self._apply_item(user_id, item, already_applied, request))

        applied = sum(1 for result in results if result["status"] == STATUS_APPLIED)
        failed = sum(1 for result in results if result["status"] == STATUS_ERROR)
        self._audit.log(
            AuditAction.SYNC_PUSH,
            user_id=user_id,
            request=request,
            items=len(payload.items),
            applied=applied,
            failed=failed,
        )
        return {
            "results": results,
            "applied": applied,
            "duplicates": sum(1 for result in results if result["status"] == STATUS_DUPLICATE),
            "noop": sum(1 for result in results if result["status"] == STATUS_NOOP),
            "failed": failed,
        }

    def _apply_item(
        self,
        user_id: ObjectId,
        item: SyncPushItem,
        already_applied: set[str],
        request: Request,
    ) -> dict[str, Any]:
        """Run one queued mutation; failures become per-item error results."""
        try:
            if item.op == "create":
                return self._apply_create(user_id, item, already_applied, request)
            return self._apply_write(user_id, item, request)
        except ApiError as exc:
            return self._error(item, exc.status_code, exc.code, exc.message)
        except ValidationError as exc:
            first = exc.errors()[0]
            field = ".".join(str(part) for part in first["loc"])
            return self._error(item, 422, ErrorCode.VALIDATION_ERROR, f"{field}: {first['msg']}")

    def _apply_create(
        self,
        user_id: ObjectId,
        item: SyncPushItem,
        already_applied: set[str],
        request: Request,
    ) -> dict[str, Any]:
        if item.data is None:
            return self._error(item, 422, ErrorCode.VALIDATION_ERROR, "data is required for create")
        if item.client_id in already_applied:
            return {
                "client_id": item.client_id,
                "op": item.op,
                "status": STATUS_DUPLICATE,
                "transaction": None,
            }
        created = self._transactions.create(
            user_id=user_id,
            data=TransactionCreate.model_validate(item.data),
            request=request,
            client_uuid=item.client_id,
        )
        already_applied.add(item.client_id)
        return {
            "client_id": item.client_id,
            "op": item.op,
            "status": STATUS_APPLIED,
            "transaction": created,
        }

    def _apply_write(
        self, user_id: ObjectId, item: SyncPushItem, request: Request
    ) -> dict[str, Any]:
        """Update or delete one queued mutation."""
        if item.transaction_id is None or not ObjectId.is_valid(item.transaction_id):
            return self._error(
                item, 422, ErrorCode.INVALID_ID, "transaction_id is required and must be valid"
            )
        transaction_id = ObjectId(item.transaction_id)

        if item.op == "update":
            if item.data is None:
                return self._error(
                    item, 422, ErrorCode.VALIDATION_ERROR, "data is required for update"
                )
            updated = self._transactions.update(
                user_id=user_id,
                transaction_id=transaction_id,
                data=TransactionUpdate.model_validate(item.data),
                request=request,
            )
            return {
                "client_id": item.client_id,
                "op": item.op,
                "status": STATUS_APPLIED,
                "transaction": updated,
            }

        # delete
        try:
            self._transactions.delete(
                user_id=user_id, transaction_id=transaction_id, request=request
            )
        except ApiError as exc:
            if exc.status_code == 404:
                return {
                    "client_id": item.client_id,
                    "op": item.op,
                    "status": STATUS_NOOP,
                    "transaction": None,
                }
            raise
        return {
            "client_id": item.client_id,
            "op": item.op,
            "status": STATUS_APPLIED,
            "transaction": None,
        }

    # ------------------------------------------------------------------ pull

    def pull(self, *, user_id: ObjectId, query: SyncPullQuery) -> dict[str, Any]:
        """Incremental page of the user's transactions, oldest update first.

        ``server_time`` is the cursor for the next call. It is serialized as
        ISO 8601 (Flask's default JSON encoder would emit an RFC 1123 string
        the client cannot echo back) and floored to whole milliseconds —
        BSON datetimes have millisecond precision, so a raw microsecond
        cursor could sit INSIDE a stored millisecond and skip a document;
        flooring errs on the re-delivery side (at-least-once sync).
        """
        documents, total = self._repo.list_updated_since(
            user_id,
            since=query.since,
            page=query.page,
            page_size=query.page_size,
        )
        now = utcnow()
        now = now.replace(microsecond=(now.microsecond // 1000) * 1000)
        return {
            "items": [self._transactions.serialize(user_id, document) for document in documents],
            "page": query.page,
            "page_size": query.page_size,
            "total": total,
            "since": query.since.isoformat() if query.since else None,
            "server_time": now.isoformat(),
        }

    # ---------------------------------------------------------------- helpers

    @staticmethod
    def _error(item: SyncPushItem, status: int, code: str, message: str) -> dict[str, Any]:
        return {
            "client_id": item.client_id,
            "op": item.op,
            "status": STATUS_ERROR,
            "error": {"status": status, "code": code, "message": message},
            "transaction": None,
        }
