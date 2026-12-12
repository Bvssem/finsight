"""Accounting schemas (Sprint 7): chart, journal entries, statements, assets."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.core.money import format_amount, from_decimal128
from app.schemas.categories import _validate_object_id
from app.schemas.transactions import Amount

ZERO = Decimal("0.000")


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
    lines: list[JournalLineIn]


class ReversalCreate(BaseModel):
    """Optional body of POST /journal-entries/<id>/reverse (Phase 6).

    Without a date the reversal is booked today; reference/note default
    to an "EXT-…" marker so the pair is recognisable in the journal.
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
    lines: list[JournalLinePublic]
    total: str
    created_at: datetime
    version: int
    reversal_of: str | None = None
    reversed_by: str | None = None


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
        lines=lines,
        total=format_amount(total),
        created_at=entry["created_at"],
        version=entry["version"],
        reversal_of=(str(entry["reversal_of"]) if entry.get("reversal_of") is not None else None),
        reversed_by=str(entry["reversed_by"]) if entry.get("reversed_by") is not None else None,
    ).model_dump(mode="json")


class MonthQuery(BaseModel):
    """``?month=YYYY-MM`` — same window rules as budgets/reports."""

    month: str | None = Field(default=None, max_length=7)

    @field_validator("month")
    @classmethod
    def _valid_month(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        from app.schemas.budgets import _validate_month

        return _validate_month(value)


class YearQuery(BaseModel):
    """``?year=YYYY`` for the income statement and VAT summary."""

    year: int | None = Field(default=None, ge=2000, le=2100)

    @field_validator("year", mode="before")
    @classmethod
    def _empty_to_none(cls, value: object) -> object:
        if value in ("", None):
            return None
        return value


class JournalListQuery(BaseModel):
    """Filters of GET /journal-entries."""

    date_from: datetime | None = None
    date_to: datetime | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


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


class TrialBalanceLine(BaseModel):
    """One chart account row of the trial balance (balance générale)."""

    id: str
    code: str
    name: str
    type: str
    debit: str
    credit: str


class TrialBalancePublic(BaseModel):
    """Trial balance as of a month end: every chart account, debit/credit sums."""

    month: str
    month_title: str
    currency: str
    period: dict[str, datetime]
    items: list[TrialBalanceLine]
    totals: dict[str, str]
    balanced: bool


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


class CashFlowAccountLine(BaseModel):
    """One treasury (cash/bank) account covered by the cash-flow report."""

    code: str
    name: str


class CashFlowMonthLine(BaseModel):
    """One complete month of the cash-flow window (Phase 7)."""

    month: str
    month_title: str
    opening: str
    net_flow: str
    closing: str


class CashFlowForecast(BaseModel):
    """The current month's forecast (arithmetic mean of the net flows)."""

    month: str
    month_title: str
    method: str
    method_label_fr: str
    net_flow: str


class CashFlowPublic(BaseModel):
    """Cash-flow report: net flows of the treasury accounts (Phase 7)."""

    month: str
    month_title: str
    currency: str
    period: dict[str, datetime]
    accounts: list[CashFlowAccountLine]
    opening_balance: str
    months: list[CashFlowMonthLine]
    closing_balance: str
    total_net_flow: str
    forecast: CashFlowForecast
