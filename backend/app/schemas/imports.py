"""Import module schemas (CSV/Excel imports and bank sync history).

Every import is persisted: successful ones can be rolled back (the created
transactions are deleted), failed ones keep the first row errors for the UI.
Amounts follow the TND rules of :mod:`app.core.money`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.categories import _validate_object_id

#: Import sources. ``csv``/``excel`` are file uploads, ``bank_sandbox`` is
#: produced by a sandbox bank synchronization (see the bank module).
IMPORT_SOURCES: tuple[str, ...] = ("csv", "excel", "bank_sandbox")

#: Import statuses. ``completed`` → rollback possible, ``failed`` → row
#: errors are kept, ``rolled_back`` → transactions were removed.
IMPORT_STATUSES: tuple[str, ...] = ("completed", "failed", "rolled_back")

#: Maximum number of row errors kept per import (UI display only).
MAX_ROW_ERRORS_KEPT = 20


class ImportCreateJson(BaseModel):
    """Payload for POST /imports with a JSON body (CSV text, mobile app).

    The multipart variant (uploaded file) is the primary path; the JSON
    variant lets the mobile app send CSV content typed or picked as text.
    """

    filename: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=2_000_000)
    account_id: str | None = None
    skip_duplicates: bool = True

    @field_validator("account_id")
    @classmethod
    def _valid_account_id(cls, value: str | None) -> str | None:
        return _validate_object_id(value)


class ImportListQuery(BaseModel):
    """Validated query parameters for GET /imports."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class RowErrorPublic(BaseModel):
    """One invalid row of a failed import (row numbers start at 2: 1 = header)."""

    row: int
    field: str | None = None
    message: str


class DuplicateFinding(BaseModel):
    """One row of a dry-run analysis flagged as a duplicate (row numbers start at 2)."""

    row: int
    reason: Literal["in_file", "existing"]
    date: datetime
    type: str
    amount: str
    category: str
    note: str | None = None


class ImportAnalyzeResult(BaseModel):
    """Dry-run analysis of a file: nothing is persisted, nothing is imported."""

    rows: int
    valid: int
    invalid: list[RowErrorPublic] = []
    duplicates: list[DuplicateFinding] = []
    fresh: int


class ImportCounts(BaseModel):
    """Row counters of an import.

    ``rows``: rows read from the file / fetched from the provider.
    ``imported``: transactions created.
    ``skipped``: rows ignored on purpose (bank sync external-id duplicates,
    or file-import duplicates when ``skip_duplicates`` is on).
    ``duplicates``: rows detected as duplicates of an earlier row in the same
    file or of an existing transaction (0 for bank sync, which dedupes on
    ``external_id`` and reports through ``skipped``).
    """

    rows: int
    imported: int
    skipped: int
    duplicates: int = 0


class AccountEmbedded(BaseModel):
    """Lightweight account reference inside an import (no computed balance)."""

    id: str
    name: str
    type: str
    currency: str


class ImportPublic(BaseModel):
    """Import representation in API responses."""

    id: str
    source: str
    filename: str
    account: AccountEmbedded | None = None
    status: str
    counts: ImportCounts
    row_errors: list[RowErrorPublic] = []
    created_at: datetime
    updated_at: datetime
    version: int


def import_public(imported: dict[str, Any]) -> dict[str, Any]:
    """Serialize an import document (account embedded from its stored copy)."""
    embedded: AccountEmbedded | None = None
    account = imported.get("account")
    if isinstance(account, dict) and {"_id", "name", "type", "currency"} <= set(account):
        embedded = AccountEmbedded(
            id=str(account["_id"]),
            name=account["name"],
            type=account["type"],
            currency=account["currency"],
        )
    counts = imported["counts"]
    return ImportPublic(
        id=str(imported["_id"]),
        source=imported["source"],
        filename=imported["filename"],
        account=embedded,
        status=imported["status"],
        counts=ImportCounts(
            rows=counts["rows"],
            imported=counts["imported"],
            skipped=counts["skipped"],
            duplicates=counts.get("duplicates", 0),
        ),
        row_errors=[
            RowErrorPublic(
                row=error["row"],
                field=error.get("field"),
                message=error["message"],
            )
            for error in imported.get("row_errors", [])
        ],
        created_at=imported["created_at"],
        updated_at=imported["updated_at"],
        version=imported["version"],
    ).model_dump(mode="json")
