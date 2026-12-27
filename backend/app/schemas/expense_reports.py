"""Expense report schemas (notes de frais, Phase 7).

A report is a titled selection of the user's EXPENSE transactions, with an
optional "YYYY-MM" period label and a status machine
(draft -> submitted -> approved | rejected, rejected -> draft). The total is
computed server-side from the referenced transactions and stored as
Decimal128 (3 decimals, TND); it is never taken from the client.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from bson import ObjectId
from pydantic import BaseModel, Field, field_validator, model_validator

from app.constants import (
    EXPENSE_REPORT_MAX_TRANSACTIONS,
    EXPENSE_REPORT_STATUSES,
    EXPENSE_REPORTS_MAX_PAGE_SIZE,
)
from app.core.money import format_amount, from_decimal128
from app.schemas.categories import _validate_object_id

#: "YYYY-MM" period label (informational; it does not filter transactions).
PERIOD_RE = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")

#: All statuses accepted in the list filter.
ExpenseReportStatus = Literal["draft", "submitted", "approved", "rejected"]


def _clean_title(value: str) -> str:
    """Titles are stripped; blank titles never reach the database."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("title must not be blank")
    return cleaned


def _validate_transaction_ids(value: list[str]) -> list[str]:
    """Each id must be a valid ObjectId hex string, with no duplicates."""
    cleaned: list[str] = []
    for raw in value:
        parsed = _validate_object_id(raw)
        if parsed is None:
            raise ValueError("transaction ids must be valid ids")
        if parsed in cleaned:
            raise ValueError("transaction ids must not repeat")
        cleaned.append(parsed)
    if not cleaned:
        raise ValueError("at least one transaction is required")
    if len(cleaned) > EXPENSE_REPORT_MAX_TRANSACTIONS:
        raise ValueError(f"at most {EXPENSE_REPORT_MAX_TRANSACTIONS} transactions per report")
    return cleaned


def _validate_period(value: str | None) -> str | None:
    """The optional period label is a "YYYY-MM" month (or null)."""
    if value is None or value == "":
        return None
    if PERIOD_RE.match(value) is None:
        raise ValueError("period must use the YYYY-MM format")
    return value


class ExpenseReportCreate(BaseModel):
    """Payload for POST /expense-reports."""

    title: str = Field(min_length=1, max_length=120)
    period: str | None = None
    transaction_ids: list[str] = Field(min_length=1)

    @field_validator("title")
    @classmethod
    def _valid_title(cls, value: str) -> str:
        return _clean_title(value)

    @field_validator("period")
    @classmethod
    def _valid_period(cls, value: str | None) -> str | None:
        return _validate_period(value)

    @field_validator("transaction_ids")
    @classmethod
    def _valid_transaction_ids(cls, value: list[str]) -> list[str]:
        return _validate_transaction_ids(value)


class ExpenseReportUpdate(BaseModel):
    """Payload for PATCH /expense-reports/<id> — at least one field required.

    Applying an edit to a REJECTED report reopens it as a draft (the only
    ``rejected -> draft`` transition); submitted/approved reports refuse
    edits with 409.
    """

    title: str | None = Field(default=None, min_length=1, max_length=120)
    period: str | None = None
    transaction_ids: list[str] | None = Field(default=None, min_length=1)

    @field_validator("title")
    @classmethod
    def _valid_title(cls, value: str | None) -> str | None:
        return None if value is None else _clean_title(value)

    @field_validator("period", mode="before")
    @classmethod
    def _empty_period_is_none(cls, value: object) -> object:
        """An explicit null (or "" for convenience) clears the period."""
        if value == "":
            return None
        return value

    @field_validator("period")
    @classmethod
    def _valid_period(cls, value: str | None) -> str | None:
        return _validate_period(value)

    @field_validator("transaction_ids")
    @classmethod
    def _valid_transaction_ids(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else _validate_transaction_ids(value)

    @model_validator(mode="after")
    def _require_one_field(self) -> ExpenseReportUpdate:
        # ``model_fields_set`` distinguishes "field absent" from "field sent
        # as null": ``{"period": null}`` alone is a valid request (it clears
        # the period), while ``{}`` is not (nothing to change).
        if not self.model_fields_set:
            raise ValueError("at least one field is required")
        return self


class ExpenseReportListQuery(BaseModel):
    """Validated query parameters for GET /expense-reports."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=EXPENSE_REPORTS_MAX_PAGE_SIZE)
    status: ExpenseReportStatus | None = None


class ExpenseReportReject(BaseModel):
    """Optional payload for POST /expense-reports/<id>/reject."""

    reason: str | None = Field(default=None, max_length=300)

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ExpenseReportTransaction(BaseModel):
    """One referenced transaction, embedded in the report detail."""

    id: str
    date: datetime | None = None
    amount: str | None = None
    note: str | None = None
    category: str | None = None
    category_color: str | None = None
    missing: bool = False


class ExpenseReportPublic(BaseModel):
    """Report representation in API responses.

    ``total`` is the server-computed sum of the referenced transactions
    (Decimal128 -> string with exactly 3 decimals). The detail view embeds
    the referenced transactions; a transaction deleted after rejection is
    shown as ``missing`` instead of disappearing.
    """

    id: str
    title: str
    period: str | None
    status: str
    transaction_count: int
    total: str
    created_at: datetime
    updated_at: datetime
    version: int
    submitted_at: datetime | None = None
    decided_at: datetime | None = None
    decided_by: str | None = None
    rejection_reason: str | None = None
    transactions: list[ExpenseReportTransaction] | None = None


def expense_report_public(
    report: dict[str, Any],
    *,
    transactions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Serialize a stored report document.

    Args:
        report: the stored document (``total`` is a Decimal128).
        transactions: embedded transaction summaries for the detail view
            (``{"id", "date", "amount", "note", "category", "category_color",
            "missing"}``); ``None`` for the list view.
    """
    embedded: list[ExpenseReportTransaction] | None = None
    if transactions is not None:
        embedded = [
            ExpenseReportTransaction(
                id=item["id"],
                date=item.get("date"),
                amount=item.get("amount"),
                note=item.get("note"),
                category=item.get("category"),
                category_color=item.get("category_color"),
                missing=item.get("missing", False),
            )
            for item in transactions
        ]
    decided_by = report.get("decided_by")
    return ExpenseReportPublic(
        id=str(report["_id"]),
        title=report["title"],
        period=report.get("period"),
        status=report["status"],
        transaction_count=len(report["transaction_ids"]),
        total=format_amount(from_decimal128(report["total"])),
        created_at=report["created_at"],
        updated_at=report["updated_at"],
        version=report["version"],
        submitted_at=report.get("submitted_at"),
        decided_at=report.get("decided_at"),
        decided_by=str(decided_by) if decided_by is not None else None,
        rejection_reason=report.get("rejection_reason"),
        transactions=embedded,
    ).model_dump(mode="json")


def expense_report_status_or_none(value: str | None) -> str | None:
    """Validate a status filter value against the known statuses."""
    if value in (None, ""):
        return None
    if value not in EXPENSE_REPORT_STATUSES:
        raise ValueError("status must be one of draft, submitted, approved, rejected")
    return value


def to_object_ids(values: list[str]) -> list[ObjectId]:
    """Convert validated wire ids to ObjectIds (order preserved)."""
    return [ObjectId(value) for value in values]
