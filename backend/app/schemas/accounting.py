"""Accounting schemas (Sprint 7 + Phase 6): chart, journal entries,
reversals, statements, trial balance, cash-flow, VAT rates, generation."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.constants import (
    CASHFLOW_MONTHS_DEFAULT,
    CASHFLOW_MONTHS_MAX,
    CASHFLOW_MONTHS_MIN,
)
from app.core.money import format_amount, from_decimal128
from app.schemas.categories import _validate_object_id
from app.schemas.transactions import Amount

ZERO = Decimal("0.000")


def _valid_entity_id(value: str | None) -> str | None:
    """Optional entity id: valid ObjectId string or absent."""
    if value in (None, ""):
        return None
    if not _validate_object_id(value):
        raise ValueError("must be a valid id")
    return value


class LedgerAccountPublic(BaseModel):
    """One account of the user's chart of accounts."""

    id: str
    code: str
    name: str
    type: str


def ledger_account_public(document: dict[str, Any]) -> dict[str, Any]:
    """Serialize a chart-of-accounts document."""
    return LedgerAccountPublic(
        id=str(document["_id"]),
        code=document["code"],
        name=document["name"],
        type=document["type"],
    ).model_dump(mode="json")


class JournalLineIn(BaseModel):
    """One line of a journal entry creation payload.

    Exactly one side must be positive: ``debit > 0`` xor ``credit > 0``.
    VAT is optional; when ``vat_rate`` is set, ``vat_amount`` is required.
    """

    account_id: str
    label: str | None = Field(default=None, max_length=120)
    debit: Amount = Field(default_factory=lambda: Decimal("0.000"))
    credit: Amount = Field(default_factory=lambda: Decimal("0.000"))
    vat_rate: int | None = None
    vat_amount: Amount | None = None

    @field_validator("account_id")
    @classmethod
    def _valid_account_id(cls, value: str) -> str:
        if not _validate_object_id(value):
            raise ValueError("must be a valid id")
        return value


class JournalCreate(BaseModel):
    """Payload for POST /journal-entries."""

    date: datetime
    reference: str | None = Field(default=None, max_length=40)
    note: str | None = Field(default=None, max_length=500)
    entity_id: str | None = None
    lines: list[JournalLineIn]

    @field_validator("entity_id")
    @classmethod
    def _valid_entity(cls, value: str | None) -> str | None:
        return _valid_entity_id(value)


class ReversalCreate(BaseModel):
    """Optional body of POST /journal-entries/<id>/reverse (Phase 6).

    Without a date the reversal is booked today; reference/note default to
    an "EXT-…" marker so the pair is recognisable in the journal.
    """

    date: datetime | None = None
    reference: str | None = Field(default=None, max_length=40)
    note: str | None = Field(default=None, max_length=500)


class JournalLinePublic(BaseModel):
    account_id: str
    code: str
    name: str
    label: str | None
    debit: str
    credit: str
    vat_rate: int | None
    vat_amount: str | None


class JournalEntryPublic(BaseModel):
    """One immutable double-entry (accounts embedded per line)."""

    id: str
    date: datetime
    reference: str | None
    note: str | None
    entity_id: str | None
    lines: list[JournalLinePublic]
    total: str
    reversal_of: str | None
    reversed_by: str | None
    transaction_id: str | None
    created_at: datetime
    version: int


def journal_entry_public(
    entry: dict[str, Any], accounts_by_id: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """Serialize an entry; ``accounts_by_id`` maps str(id) -> ledger account."""
    lines: list[JournalLinePublic] = []
    total = ZERO
    for line in entry["lines"]:
        account = accounts_by_id.get(str(line["account_id"]), {})
        debit = from_decimal128(line["debit"])
        credit = from_decimal128(line["credit"])
        total += debit
        lines.append(
            JournalLinePublic(
                account_id=str(line["account_id"]),
                code=account.get("code", "?"),
                name=account.get("name", "?"),
                label=line.get("label"),
                debit=format_amount(debit),
                credit=format_amount(credit),
                vat_rate=line.get("vat_rate"),
                vat_amount=(
                    format_amount(from_decimal128(line["vat_amount"]))
                    if line.get("vat_amount") is not None
                    else None
                ),
            )
        )
    return JournalEntryPublic(
        id=str(entry["_id"]),
        date=entry["date"],
        reference=entry.get("reference"),
        note=entry.get("note"),
        entity_id=(str(entry["entity_id"]) if entry.get("entity_id") is not None else None),
        lines=lines,
        total=format_amount(total),
        reversal_of=(str(entry["reversal_of"]) if entry.get("reversal_of") is not None else None),
        reversed_by=(str(entry["reversed_by"]) if entry.get("reversed_by") is not None else None),
        transaction_id=(
            str(entry["transaction_id"]) if entry.get("transaction_id") is not None else None
        ),
        created_at=entry["created_at"],
        version=entry["version"],
    ).model_dump(mode="json")


class MonthQuery(BaseModel):
    """``?month=YYYY-MM`` — same window rules as budgets/reports."""

    month: str | None = Field(default=None, max_length=7)
    entity_id: str | None = None

    @field_validator("month")
    @classmethod
    def _valid_month(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        from app.schemas.budgets import _validate_month

        return _validate_month(value)

    @field_validator("entity_id")
    @classmethod
    def _valid_entity(cls, value: str | None) -> str | None:
        return _valid_entity_id(value)


class YearQuery(BaseModel):
    """``?year=YYYY`` for the income statement and VAT summary."""

    year: int | None = Field(default=None, ge=2000, le=2100)
    entity_id: str | None = None

    @field_validator("year", mode="before")
    @classmethod
    def _empty_to_none(cls, value: object) -> object:
        if value in ("", None):
            return None
        return value

    @field_validator("entity_id")
    @classmethod
    def _valid_entity(cls, value: str | None) -> str | None:
        return _valid_entity_id(value)


class JournalListQuery(BaseModel):
    """Filters of GET /journal-entries."""

    date_from: datetime | None = None
    date_to: datetime | None = None
    entity_id: str | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @field_validator("entity_id")
    @classmethod
    def _valid_entity(cls, value: str | None) -> str | None:
        return _valid_entity_id(value)


class CashFlowQuery(BaseModel):
    """``?months=N`` for the cash-flow report (Phase 6)."""

    months: int = Field(
        default=CASHFLOW_MONTHS_DEFAULT, ge=CASHFLOW_MONTHS_MIN, le=CASHFLOW_MONTHS_MAX
    )
    entity_id: str | None = None

    @field_validator("entity_id")
    @classmethod
    def _valid_entity(cls, value: str | None) -> str | None:
        return _valid_entity_id(value)


class AssetCreate(BaseModel):
    """Payload for POST /assets."""

    name: str = Field(min_length=1, max_length=60)
    description: str | None = Field(default=None, max_length=300)
    purchase_value: Amount
    salvage_value: Amount | None = None
    purchase_date: datetime
    useful_years: int = Field(ge=1, le=50)


class AssetPublic(BaseModel):
    """One asset with its computed depreciation summary."""

    id: str
    name: str
    description: str | None
    purchase_value: str
    salvage_value: str
    purchase_date: datetime
    useful_years: int
    annual_depreciation: str
    accumulated_depreciation: str
    book_value: str
    created_at: datetime
    version: int


def asset_public(asset: dict[str, Any], summary: dict[str, Any]) -> dict[str, Any]:
    """Serialize an asset; ``summary`` carries the computed depreciation."""
    return AssetPublic(
        id=str(asset["_id"]),
        name=asset["name"],
        description=asset.get("description"),
        purchase_value=format_amount(from_decimal128(asset["purchase_value"])),
        salvage_value=format_amount(from_decimal128(asset["salvage_value"])),
        purchase_date=asset["purchase_date"],
        useful_years=asset["useful_years"],
        annual_depreciation=summary["annual"],
        accumulated_depreciation=summary["accumulated"],
        book_value=summary["book_value"],
        created_at=asset["created_at"],
        version=asset["version"],
    ).model_dump(mode="json")


class StatementLine(BaseModel):
    """One account line of a statement (balance sheet / income statement)."""

    code: str
    name: str
    balance: str


class BalanceSheetPublic(BaseModel):
    """Balance sheet (bilan) as of a month end."""

    month: str
    month_title: str
    currency: str
    period: dict[str, datetime]
    assets: list[StatementLine]
    liabilities: list[StatementLine]
    equity: list[StatementLine]
    result: dict[str, str]
    totals: dict[str, str]
    balanced: bool


class IncomeStatementPublic(BaseModel):
    """Income statement (compte de résultat) for one year."""

    year: int
    currency: str
    period: dict[str, datetime]
    income: list[StatementLine]
    expenses: list[StatementLine]
    totals: dict[str, str]


class VatRateLine(BaseModel):
    """VAT base and amounts for one rate over the year."""

    rate: int
    base_collected: str
    vat_collected: str
    base_deductible: str
    vat_deductible: str


class VatQuarterLine(BaseModel):
    """Quarterly VAT balance (Tunisian quarterly declaration)."""

    quarter: int
    collected: str
    deductible: str
    payable: str


class VatSummaryPublic(BaseModel):
    """Annual VAT summary with per-rate detail and quarterly balances."""

    year: int
    currency: str
    period: dict[str, datetime]
    rates: list[VatRateLine]
    quarters: list[VatQuarterLine]
    totals: dict[str, str]


# ------------------------------------------------------------------ Phase 6


class TrialBalanceLine(BaseModel):
    """One account row of the trial balance (balance des comptes)."""

    code: str
    name: str
    type: str
    debit: str
    credit: str
    balance: str


class TrialBalancePublic(BaseModel):
    """Cumulative trial balance as of a month end (Phase 6)."""

    month: str
    month_title: str
    currency: str
    period: dict[str, datetime]
    items: list[TrialBalanceLine]
    totals: dict[str, str]
    balanced: bool


class CashFlowMonthLine(BaseModel):
    """One month of the cash-flow report (complete calendar months)."""

    month: str
    month_title: str
    inflow: str
    outflow: str
    net: str


class CashFlowPublic(BaseModel):
    """Cash-flow report + simple forecast (Phase 6).

    Method: treasury accounts are the chart's class-5 asset accounts
    (531/532); the window is the last ``months`` COMPLETE months; the
    forecast for the running month is the arithmetic mean of those nets.
    """

    months: int
    currency: str
    method: str
    cash_accounts: list[str]
    period: dict[str, datetime]
    opening_balance: str
    monthly: list[CashFlowMonthLine]
    closing_balance: str
    forecast: dict[str, str]


class VatRatesPayload(BaseModel):
    """Payload for PUT /accounting/vat/rates (Phase 6)."""

    rates: list[int] = Field(min_length=1, max_length=8)

    @field_validator("rates")
    @classmethod
    def _valid_rates(cls, value: list[int]) -> list[int]:
        if any(rate < 1 or rate > 100 for rate in value):
            raise ValueError("each rate must be between 1 and 100")
        if len(set(value)) != len(value):
            raise ValueError("rates must be unique")
        return sorted(value)


class CategoryMappingLine(BaseModel):
    """One user-confirmed rule: transactions of this category post to this
    ledger account."""

    category_id: str
    ledger_account_id: str

    @field_validator("category_id", "ledger_account_id")
    @classmethod
    def _valid_ids(cls, value: str) -> str:
        if not _validate_object_id(value):
            raise ValueError("must be a valid id")
        return value


class AccountMappingLine(BaseModel):
    """Optional override: this financial account's counterpart ledger account
    (default: cash -> 531, bank/card/savings -> 532)."""

    account_id: str
    ledger_account_id: str

    @field_validator("account_id", "ledger_account_id")
    @classmethod
    def _valid_ids(cls, value: str) -> str:
        if not _validate_object_id(value):
            raise ValueError("must be a valid id")
        return value


class GenerateEntriesPayload(BaseModel):
    """Payload for POST /accounting/generate-entries (Phase 6)."""

    mapping: list[CategoryMappingLine] = Field(min_length=1)
    account_mapping: list[AccountMappingLine] = Field(default_factory=list)
    date_from: datetime | None = None
    date_to: datetime | None = None
