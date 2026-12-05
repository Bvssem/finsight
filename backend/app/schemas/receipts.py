"""Receipt OCR schemas: scan results, suggested matches, attach/draft."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.schemas.categories import _validate_object_id
from app.schemas.documents import DocumentPublic, document_public
from app.schemas.transactions import Amount, TransactionPublic, transaction_public


class ReceiptScanPublic(BaseModel):
    """One OCR scan of a receipt document (latest wins)."""

    document: DocumentPublic
    status: str
    merchant: str | None = None
    date: datetime | None = None
    amount: str | None = None
    vat: str | None = None
    vat_rate: int | None = None
    confidence: int = 0
    ocr_confidence: int | None = None
    text: str
    scanned_at: datetime
    matches: list[TransactionPublic] = []


class AttachRequest(BaseModel):
    """Payload for POST /documents/<id>/attach — link a receipt to a transaction."""

    transaction_id: str

    @field_validator("transaction_id")
    @classmethod
    def _valid_transaction_id(cls, value: str) -> str:
        if not _validate_object_id(value):
            raise ValueError("must be a valid id")
        return value


class DraftConfirmRequest(BaseModel):
    """Optional overrides for POST /receipts/<id>/draft/confirm.

    Every field is optional: omitted fields fall back to the frozen draft
    values. Amounts follow the strict TND rules (3 decimals); category and
    account ownership/kind is validated by the transaction creation path.
    """

    amount: Amount | None = None
    date: datetime | None = None
    note: str | None = Field(default=None, max_length=500)
    category_id: str | None = None
    account_id: str | None = None

    @field_validator("category_id")
    @classmethod
    def _valid_category_id(cls, value: str | None) -> str | None:
        if value in (None, ""):
            return None
        if not _validate_object_id(value):
            raise ValueError("must be a valid id")
        return value

    @field_validator("account_id")
    @classmethod
    def _valid_account_id(cls, value: str | None) -> str | None:
        if value in (None, ""):
            return None
        if not _validate_object_id(value):
            raise ValueError("must be a valid id")
        return value

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


def receipt_scan_public(
    document: dict[str, Any],
    scan: dict[str, Any],
    matches: list[dict[str, Any]],
    categories_by_id: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Serialize a scanned document with its parsed fields and match candidates."""
    return ReceiptScanPublic(
        document=DocumentPublic(**document_public(document)),
        status=scan["status"],
        merchant=scan.get("merchant"),
        date=scan.get("date"),
        amount=scan.get("amount"),
        vat=scan.get("vat"),
        vat_rate=scan.get("vat_rate"),
        confidence=scan.get("confidence", 0),
        ocr_confidence=scan.get("ocr_confidence"),
        text=scan.get("text", ""),
        scanned_at=scan["scanned_at"],
        matches=[
            TransactionPublic(**transaction_public(match, categories_by_id)) for match in matches
        ],
    ).model_dump(mode="json")


class ReportCategoryItem(BaseModel):
    """One category line of the monthly expense report."""

    category_id: str | None
    name: str
    color: str
    count: int
    total: str
    share: float


class ExpenseReportPublic(BaseModel):
    """Monthly expense report (JSON model for the app)."""

    month: str
    month_title: str
    currency: str
    period: dict[str, datetime]
    total: str
    count: int
    categories: list[ReportCategoryItem]
    generated_at: datetime


def expense_report_public(report: dict[str, Any]) -> dict[str, Any]:
    """Serialize the report so datetimes become ISO strings (not HTTP dates)."""
    return ExpenseReportPublic(**report).model_dump(mode="json")


class ReportQuery(BaseModel):
    """Validated query parameters for the report endpoints.

    ``month`` uses the same "YYYY-MM" format and window rules as budgets.
    """

    month: str | None = Field(default=None, max_length=7)

    @field_validator("month")
    @classmethod
    def _valid_month(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        from app.schemas.budgets import _validate_month

        return _validate_month(value)
