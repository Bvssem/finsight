"""Offline synchronization schemas (Sprint 8).

The mobile app queues transaction mutations locally while offline and pushes
them in one batch when connectivity returns. Item-level failures are
reported per item (``status: "error"``) so one bad row never blocks the
whole queue; batch-level constraints (size cap, op enum, client id format)
reject the whole request with a 422.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.constants import SYNC_DEFAULT_PAGE_SIZE, SYNC_MAX_ITEMS


class SyncPushItem(BaseModel):
    """One queued mutation.

    * ``create``: ``data`` required (a TransactionCreate payload);
      ``client_id`` is stored on the transaction for idempotency — pushing
      the same item twice reports ``duplicate`` instead of creating twice.
    * ``update``: ``transaction_id`` + ``data`` required (a TransactionUpdate
      payload).
    * ``delete``: ``transaction_id`` required; deleting an already-deleted
      transaction reports ``noop`` (idempotent offline deletes).
    """

    op: Literal["create", "update", "delete"]
    client_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")
    transaction_id: str | None = None
    data: dict[str, Any] | None = None


class SyncPushRequest(BaseModel):
    """Payload for POST /sync/push."""

    items: list[SyncPushItem] = Field(min_length=1, max_length=SYNC_MAX_ITEMS)


class SyncPullQuery(BaseModel):
    """Validated query parameters for GET /sync/pull.

    ``since`` (ISO 8601 UTC) starts an incremental pull: only transactions
    with ``updated_at`` strictly greater than the cursor are returned,
    ordered oldest-first so the client can advance its cursor safely.
    Omitting it pulls the newest page (initial device sync).
    """

    since: datetime | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=SYNC_DEFAULT_PAGE_SIZE, ge=1, le=SYNC_DEFAULT_PAGE_SIZE)
