"""Accounting service (Sprint 7 + Phase 6): double-entry journal, reversals,
statements, trial balance, cash-flow and generation.

The ledger is append-only: entries are validated (2..N lines, each line
exactly one positive side, debits == credits) and can never be updated or
deleted — corrections are reversing entries (extournes, Phase 6), linked
two-way to the original and booked on the chosen date. The balance sheet,
income statement, trial balance, cash-flow and VAT summary are always
recomputed from the journal, so every statement agrees with the entries.
Amounts are Decimal128 end to end; VAT rates are user-configurable
(default 7/13/19 %) and reversals are subtracted (signed aggregation).
"""

from __future__ import annotations

import io
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from bson import ObjectId
from flask import Request, current_app
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from pymongo.errors import DuplicateKeyError
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.constants import (
    BANK_LEDGER_CODE,
    CASH_LEDGER_CODE,
    GENERATE_MAX_TRANSACTIONS,
    VAT_RATES,
    AuditAction,
    ErrorCode,
)
from app.core.errors import ApiError
from app.core.money import format_amount, from_decimal128, to_decimal128
from app.core.tokens import utcnow
from app.repositories.accounts import AccountsRepository
from app.repositories.categories import CategoriesRepository
from app.repositories.entities import EntitiesRepository
from app.repositories.journal_entries import JournalEntriesRepository
from app.repositories.ledger_accounts import LedgerAccountsRepository
from app.repositories.transactions import TransactionsRepository
from app.repositories.vat_settings import VatSettingsRepository
from app.schemas.accounting import (
    BalanceSheetPublic,
    CashFlowMonthLine,
    CashFlowPublic,
    GenerateEntriesPayload,
    IncomeStatementPublic,
    JournalCreate,
    ReversalCreate,
    StatementLine,
    TrialBalanceLine,
    TrialBalancePublic,
    VatQuarterLine,
    VatRateLine,
    VatSummaryPublic,
    journal_entry_public,
    ledger_account_public,
)
from app.schemas.budgets import current_month, month_bounds
from app.services.audit_service import AuditService
from app.services.report_service import format_tnd_fr, month_title_fr

ZERO = Decimal("0.000")

#: Arithmetic used for the cash-flow forecast (stated in API responses).
CASHFLOW_METHOD = "moyenne arithmétique des N derniers mois complets (comptes de classe 5)"

#: Type-to-normal-side mapping: which side makes the balance positive.
_CREDIT_NORMAL = ("liability", "equity", "income")

_HEADER_FILL = PatternFill("solid", fgColor="1E3A8A")
_HEADER_FONT = Font(bold=True, color="FFFFFF")
_SECTION_FONT = Font(bold=True)
_TOTAL_FONT = Font(bold=True)
_RIGHT = Alignment(horizontal="right")


def _year_bounds(year: int) -> tuple[datetime, datetime]:
    """Inclusive start / exclusive end of a calendar year (UTC)."""
    return datetime(year, 1, 1), datetime(year + 1, 1, 1)


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    """Shift (year, month) by ``delta`` months (pure arithmetic)."""
    total = year * 12 + (month - 1) + delta
    return total // 12, total % 12 + 1


def _month_key(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


class AccountingService:
    """Business logic for the chart, the journal and the statements."""

    def __init__(
        self,
        ledger_accounts: LedgerAccountsRepository,
        journal: JournalEntriesRepository,
        audit: AuditService,
        entities: EntitiesRepository,
        categories: CategoriesRepository,
        transactions: TransactionsRepository,
        accounts: AccountsRepository,
        vat_settings: VatSettingsRepository,
    ) -> None:
        self._accounts = ledger_accounts
        self._journal = journal
        self._audit = audit
        # Phase 6: entity ownership, configurable VAT rates, generation.
        self._entities = entities
        self._categories = categories
        self._transactions = transactions
        self._financial_accounts = accounts
        self._vat_settings = vat_settings

    # ------------------------------------------------------------------ chart

    def chart(self, *, user_id: ObjectId) -> list[dict[str, Any]]:
        """The user's chart of accounts (seeded at registration)."""
        return [ledger_account_public(doc) for doc in self._accounts.list_for_user(user_id)]

    # ------------------------------------------------------------- helpers

    def resolve_entity(self, user_id: ObjectId, entity_id: str | None) -> ObjectId | None:
        """Validate an optional entity id against the user's entities."""
        if entity_id is None:
            return None
        entity = self._entities.find_by_id_for_user(ObjectId(entity_id), user_id)
        if entity is None:
            raise ApiError(404, ErrorCode.ENTITY_NOT_FOUND, "Unknown entity.")
        return entity["_id"]

    def _vat_rates(self, user_id: ObjectId) -> tuple[int, ...]:
        """The user's VAT rates (configurable; defaults to 7/13/19)."""
        settings = self._vat_settings.find_for_user(user_id)
        if settings is not None:
            return tuple(settings["rates"])
        return VAT_RATES

    # ---------------------------------------------------------------- journal

    def create_entry(
        self, *, user_id: ObjectId, payload: JournalCreate, request: Request
    ) -> dict[str, Any]:
        """Validate and append one immutable journal entry."""
        minimum: int = current_app.config["JOURNAL_MIN_LINES"]
        maximum: int = current_app.config["JOURNAL_MAX_LINES"]
        if not minimum <= len(payload.lines) <= maximum:
            raise ApiError(
                422,
                ErrorCode.JOURNAL_LINES,
                f"An entry must have between {minimum} and {maximum} lines.",
            )

        entity_id = self.resolve_entity(user_id, payload.entity_id)
        allowed_rates = self._vat_rates(user_id)

        account_ids = [ObjectId(line.account_id) for line in payload.lines]
        accounts_by_id = self._accounts.find_by_ids_for_user(user_id, account_ids)
        for account_id in account_ids:
            if str(account_id) not in accounts_by_id:
                raise ApiError(404, ErrorCode.LEDGER_ACCOUNT_NOT_FOUND, "Unknown ledger account.")

        total_debit = ZERO
        total_credit = ZERO
        lines: list[dict[str, Any]] = []
        for line in payload.lines:
            if (line.debit > ZERO) == (line.credit > ZERO):
                raise ApiError(
                    422,
                    ErrorCode.JOURNAL_LINE_ONE_SIDE,
                    "Each line must have exactly one positive side (debit or credit).",
                )
            total_debit += line.debit
            total_credit += line.credit
            vat_rate = line.vat_rate
            vat_amount = line.vat_amount
            if vat_rate is not None and vat_rate not in allowed_rates:
                raise ApiError(
                    422,
                    ErrorCode.VAT_RATE_INVALID,
                    f"vat_rate must be one of {list(allowed_rates)}.",
                )
            if vat_amount is not None and vat_rate is None:
                raise ApiError(
                    422,
                    ErrorCode.VAT_RATE_INVALID,
                    "vat_amount requires a vat_rate.",
                )
            if vat_rate is not None and (vat_amount is None or vat_amount <= ZERO):
                raise ApiError(
                    422,
                    ErrorCode.VAT_AMOUNT_REQUIRED,
                    "vat_amount is required (and positive) when vat_rate is set.",
                )
            lines.append(
                {
                    "account_id": ObjectId(line.account_id),
                    "label": line.label,
                    "debit": to_decimal128(line.debit),
                    "credit": to_decimal128(line.credit),
                    "vat_rate": vat_rate,
                    "vat_amount": to_decimal128(vat_amount) if vat_amount is not None else None,
                }
            )

        if total_debit != total_credit:
            raise ApiError(
                422,
                ErrorCode.JOURNAL_UNBALANCED,
                "Total debits must equal total credits.",
                details={
                    "total_debit": format_amount(total_debit),
                    "total_credit": format_amount(total_credit),
                },
            )

        now = utcnow()
        entry = {
            "user_id": user_id,
            "date": payload.date,
            "reference": payload.reference,
            "note": payload.note,
            "entity_id": entity_id,
            "lines": lines,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        inserted = self._journal.insert(entry)
        self._audit.log(
            AuditAction.JOURNAL_CREATE,
            user_id=user_id,
            request=request,
            entry_id=str(inserted["_id"]),
            lines=len(lines),
            total=format_amount(total_debit),
        )
        return journal_entry_public(inserted, accounts_by_id)

    def reverse_entry(
        self,
        *,
        user_id: ObjectId,
        entry_id: ObjectId,
        payload: ReversalCreate | None,
        request: Request,
    ) -> dict[str, Any]:
        """Book the extourne of one entry: a mirrored, two-way-linked entry.

        The lines are mirrored (debit <-> credit, VAT kept); the reversal
        carries ``reversal_of`` and the original gains ``reversed_by``. The
        claim on the original is atomic, so two concurrent reversals can
        never both succeed; if the claim is lost after the mirror was
        inserted, the mirror is deleted (compensation) and 409 is raised.
        """
        entry = self._journal.find_by_id_for_user(entry_id, user_id)
        if entry is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Journal entry not found.")
        if entry.get("reversal_of") is not None:
            raise ApiError(
                409,
                ErrorCode.JOURNAL_IS_REVERSAL,
                "A reversal entry cannot be reversed again.",
            )
        if entry.get("reversed_by") is not None:
            raise ApiError(
                409,
                ErrorCode.JOURNAL_ALREADY_REVERSED,
                "This entry is already reversed.",
            )

        mirrored_lines = [
            {
                "account_id": line["account_id"],
                "label": line.get("label"),
                "debit": line["credit"],
                "credit": line["debit"],
                "vat_rate": line.get("vat_rate"),
                "vat_amount": line.get("vat_amount"),
            }
            for line in entry["lines"]
        ]
        total = sum(
            (from_decimal128(line["debit"]) for line in mirrored_lines),
            ZERO,
        )
        now = utcnow()
        reversal = {
            "user_id": user_id,
            "date": (payload.date if payload is not None and payload.date else now),
            "reference": (
                payload.reference
                if payload is not None and payload.reference is not None
                else f"EXT-{entry_id}"
            ),
            "note": (
                payload.note
                if payload is not None and payload.note is not None
                else f"Extourne de l'écriture {entry_id}"
            ),
            "entity_id": entry.get("entity_id"),
            "reversal_of": entry_id,
            "lines": mirrored_lines,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        inserted = self._journal.insert(reversal)

        claimed = self._journal.mark_reversed(entry_id, user_id, inserted["_id"])
        if claimed is None:
            # Lost the race: another request reversed the same entry first.
            self._journal.delete_by_id_for_user(inserted["_id"], user_id)
            raise ApiError(
                409,
                ErrorCode.JOURNAL_ALREADY_REVERSED,
                "This entry is already reversed.",
            )

        self._audit.log(
            AuditAction.JOURNAL_REVERSE,
            user_id=user_id,
            request=request,
            entry_id=str(entry_id),
            reversal_id=str(inserted["_id"]),
            total=format_amount(total),
        )
        account_ids = [line["account_id"] for line in mirrored_lines]
        accounts_by_id = self._accounts.find_by_ids_for_user(user_id, account_ids)
        return journal_entry_public(inserted, accounts_by_id)

    def list_entries(
        self,
        *,
        user_id: ObjectId,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        entity_id: ObjectId | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        """Paginated journal, newest first, accounts embedded per line."""
        documents, total = self._journal.list_for_user(
            user_id,
            date_from=date_from,
            date_to=date_to,
            entity_id=entity_id,
            page=page,
            page_size=page_size,
        )
        account_ids = [line["account_id"] for entry in documents for line in entry["lines"]]
        accounts_by_id = self._accounts.find_by_ids_for_user(user_id, account_ids)
        total_pages = (total + page_size - 1) // page_size
        return {
            "items": [journal_entry_public(entry, accounts_by_id) for entry in documents],
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
        }

    def get_entry(self, *, user_id: ObjectId, entry_id: ObjectId) -> dict[str, Any]:
        entry = self._journal.find_by_id_for_user(entry_id, user_id)
        if entry is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Journal entry not found.")
        account_ids = [line["account_id"] for line in entry["lines"]]
        accounts_by_id = self._accounts.find_by_ids_for_user(user_id, account_ids)
        return journal_entry_public(entry, accounts_by_id)

    # ------------------------------------------------------------- statements

    def _account_balances(
        self,
        user_id: ObjectId,
        date_from: datetime | None,
        date_to: datetime,
        entity_id: ObjectId | None = None,
    ) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
        """Raw debit/credit sums per account + the account documents."""
        raw = self._journal.balances_by_account(user_id, date_from, date_to, entity_id=entity_id)
        accounts_by_id = self._accounts.find_by_ids_for_user(user_id, [row["_id"] for row in raw])
        balances: dict[str, dict[str, Any]] = {}
        for row in raw:
            account = accounts_by_id.get(str(row["_id"]))
            if account is None:  # pragma: no cover - accounts are immutable
                continue
            debit = from_decimal128(row["debit"])
            credit = from_decimal128(row["credit"])
            normal_credit = account["type"] in _CREDIT_NORMAL
            signed = (credit - debit) if normal_credit else (debit - credit)
            balances[str(row["_id"])] = {
                "account": account,
                "debit": debit,
                "credit": credit,
                "signed": signed,
            }
        return balances, accounts_by_id

    @staticmethod
    def _lines_for(balances: dict[str, dict[str, Any]], account_type: str) -> list[StatementLine]:
        rows = [
            balances[key] for key in balances if balances[key]["account"]["type"] == account_type
        ]
        rows.sort(key=lambda row: row["account"]["code"])
        return [
            StatementLine(
                code=row["account"]["code"],
                name=row["account"]["name"],
                balance=format_amount(row["signed"]),
            )
            for row in rows
        ]

    def balance_sheet(
        self, *, user_id: ObjectId, month: str, entity_id: ObjectId | None = None
    ) -> dict[str, Any]:
        """Bilan as of a month end: actif == passif + capitaux + résultat."""
        date_from, date_to = month_bounds(month)
        balances, _ = self._account_balances(user_id, None, date_to, entity_id=entity_id)

        assets = self._lines_for(balances, "asset")
        liabilities = self._lines_for(balances, "liability")
        equity = self._lines_for(balances, "equity")
        income = sum(
            (row["signed"] for row in balances.values() if row["account"]["type"] == "income"), ZERO
        )
        expenses = sum(
            (row["signed"] for row in balances.values() if row["account"]["type"] == "expense"),
            ZERO,
        )
        net = income - expenses

        total_assets = sum(
            (row["signed"] for row in balances.values() if row["account"]["type"] == "asset"), ZERO
        )
        total_liabilities = sum(
            (row["signed"] for row in balances.values() if row["account"]["type"] == "liability"),
            ZERO,
        )
        total_equity = sum(
            (row["signed"] for row in balances.values() if row["account"]["type"] == "equity"),
            ZERO,
        )
        return BalanceSheetPublic(
            month=month,
            month_title=month_title_fr(month),
            currency="TND",
            period={"date_from": date_from, "date_to": date_to},
            assets=assets,
            liabilities=liabilities,
            equity=equity,
            result={
                "income": format_amount(income),
                "expenses": format_amount(expenses),
                "net": format_amount(net),
            },
            totals={
                "assets": format_amount(total_assets),
                "liabilities": format_amount(total_liabilities),
                "equity": format_amount(total_equity),
                "liabilities_and_equity": format_amount(total_liabilities + total_equity + net),
            },
            balanced=total_assets == total_liabilities + total_equity + net,
        ).model_dump(mode="json")

    def income_statement(
        self, *, user_id: ObjectId, year: int, entity_id: ObjectId | None = None
    ) -> dict[str, Any]:
        """Compte de résultat for one calendar year."""
        date_from, date_to = _year_bounds(year)
        balances, _ = self._account_balances(user_id, date_from, date_to, entity_id=entity_id)
        income = self._lines_for(balances, "income")
        expenses = self._lines_for(balances, "expense")
        total_income = sum(
            (row["signed"] for row in balances.values() if row["account"]["type"] == "income"),
            ZERO,
        )
        total_expenses = sum(
            (row["signed"] for row in balances.values() if row["account"]["type"] == "expense"),
            ZERO,
        )
        return IncomeStatementPublic(
            year=year,
            currency="TND",
            period={"date_from": date_from, "date_to": date_to},
            income=income,
            expenses=expenses,
            totals={
                "income": format_amount(total_income),
                "expenses": format_amount(total_expenses),
                "net": format_amount(total_income - total_expenses),
            },
        ).model_dump(mode="json")

    def vat_summary(
        self, *, user_id: ObjectId, year: int, entity_id: ObjectId | None = None
    ) -> dict[str, Any]:
        """Annual TVA: per-rate bases/amounts plus the quarterly grid.

        VAT on a line of an income account is collected (output) VAT; on an
        expense or asset account it is deductible (input) VAT. Line amounts
        are the VAT-exclusive base. Aggregation is SIGNED (Phase 6): a
        reversing entry mirrors the sides, so the same VAT is subtracted in
        the quarter of the reversal — a credit note reduces the VAT of its
        own quarter, exactly like a real « avoir ».
        """
        date_from, date_to = _year_bounds(year)
        buckets = self._journal.vat_by_account_month(
            user_id, date_from, date_to, entity_id=entity_id
        )
        accounts_by_id = self._accounts.find_by_ids_for_user(
            user_id, [row["_id"]["account_id"] for row in buckets]
        )

        # Rows for every configured rate (even at zero) plus any rate found
        # in the data (entries may predate a rate reconfiguration).
        bucket_rates = {row["_id"]["rate"] for row in buckets}
        all_rates = set(self._vat_rates(user_id)) | bucket_rates

        rate_totals: dict[int, dict[str, Decimal]] = {
            rate: {
                "base_collected": ZERO,
                "vat_collected": ZERO,
                "base_deductible": ZERO,
                "vat_deductible": ZERO,
            }
            for rate in sorted(all_rates)
        }
        quarter_totals: dict[int, dict[str, Decimal]] = {
            quarter: {"collected": ZERO, "deductible": ZERO} for quarter in (1, 2, 3, 4)
        }
        for row in buckets:
            account = accounts_by_id.get(str(row["_id"]["account_id"]))
            if account is None:  # pragma: no cover - accounts are immutable
                continue
            rate = row["_id"]["rate"]
            quarter = (row["_id"]["month"] - 1) // 3 + 1
            side = row["_id"]["side"]
            vat = from_decimal128(row["vat"])
            debit = from_decimal128(row["debit"])
            credit = from_decimal128(row["credit"])
            values = rate_totals[rate]
            if account["type"] == "income":
                # Collected VAT lives on the credit side; a reversal (debit
                # side) subtracts it.
                if side == "C":
                    values["base_collected"] += credit
                    values["vat_collected"] += vat
                    quarter_totals[quarter]["collected"] += vat
                else:
                    values["base_collected"] -= debit
                    values["vat_collected"] -= vat
                    quarter_totals[quarter]["collected"] -= vat
            else:
                # Deductible VAT lives on the debit side; a reversal (credit
                # side) subtracts it.
                if side == "D":
                    values["base_deductible"] += debit
                    values["vat_deductible"] += vat
                    quarter_totals[quarter]["deductible"] += vat
                else:
                    values["base_deductible"] -= credit
                    values["vat_deductible"] -= vat
                    quarter_totals[quarter]["deductible"] -= vat

        rates = [
            VatRateLine(
                rate=rate,
                base_collected=format_amount(values["base_collected"]),
                vat_collected=format_amount(values["vat_collected"]),
                base_deductible=format_amount(values["base_deductible"]),
                vat_deductible=format_amount(values["vat_deductible"]),
            )
            for rate, values in sorted(rate_totals.items())
        ]
        quarters: list[VatQuarterLine] = []
        for quarter in (1, 2, 3, 4):
            values = quarter_totals[quarter]
            payable = values["collected"] - values["deductible"]
            quarters.append(
                VatQuarterLine(
                    quarter=quarter,
                    collected=format_amount(values["collected"]),
                    deductible=format_amount(values["deductible"]),
                    payable=format_amount(payable),
                )
            )
        total_collected = sum((q["collected"] for q in quarter_totals.values()), ZERO)
        total_deductible = sum((q["deductible"] for q in quarter_totals.values()), ZERO)
        return VatSummaryPublic(
            year=year,
            currency="TND",
            period={"date_from": date_from, "date_to": date_to},
            rates=rates,
            quarters=quarters,
            totals={
                "collected": format_amount(total_collected),
                "deductible": format_amount(total_deductible),
                "payable": format_amount(total_collected - total_deductible),
            },
        ).model_dump(mode="json")

    # -------------------------------------------------- trial balance (Phase 6)

    def trial_balance(
        self, *, user_id: ObjectId, month: str, entity_id: ObjectId | None = None
    ) -> dict[str, Any]:
        """Balance des comptes: cumulative debit/credit per account as of a
        month end (same window as the balance sheet). Only accounts with
        movements are listed; totals must agree (balanced journal).
        """
        _, date_to = month_bounds(month)
        balances, _ = self._account_balances(user_id, None, date_to, entity_id=entity_id)
        items = [
            TrialBalanceLine(
                code=row["account"]["code"],
                name=row["account"]["name"],
                type=row["account"]["type"],
                debit=format_amount(row["debit"]),
                credit=format_amount(row["credit"]),
                balance=format_amount(row["signed"]),
            )
            for row in sorted(balances.values(), key=lambda r: r["account"]["code"])
        ]
        total_debit = sum((row["debit"] for row in balances.values()), ZERO)
        total_credit = sum((row["credit"] for row in balances.values()), ZERO)
        return TrialBalancePublic(
            month=month,
            month_title=month_title_fr(month),
            currency="TND",
            period={"date_from": datetime(1, 1, 1, tzinfo=UTC), "date_to": date_to},
            items=items,
            totals={
                "debit": format_amount(total_debit),
                "credit": format_amount(total_credit),
            },
            balanced=total_debit == total_credit,
        ).model_dump(mode="json")

    # --------------------------------------------------- cash-flow (Phase 6)

    def cash_flow(
        self, *, user_id: ObjectId, months: int, entity_id: ObjectId | None = None
    ) -> dict[str, Any]:
        """Trésorerie: monthly flows + a simple forecast (Phase 6).

        Treasury accounts = the chart's class-5 asset accounts (531/532).
        Window = the last ``months`` COMPLETE months; the forecast for the
        running month is the arithmetic mean of those monthly nets (the
        method is stated in the response and the docs). Opening balance is
        cumulative from the beginning up to the window start.
        """
        chart = self._accounts.list_for_user(user_id)
        cash_accounts = [
            account
            for account in chart
            if account["type"] == "asset" and account["code"].startswith("5")
        ]
        cash_ids = [account["_id"] for account in cash_accounts]
        now = utcnow()
        now_year, now_month = now.year, now.month
        first_year, first_month = _shift_month(now_year, now_month, -months)
        date_from = datetime(first_year, first_month, 1, tzinfo=UTC)
        date_to = datetime(now_year, now_month, 1, tzinfo=UTC)

        flows = {
            (row["_id"]["year"], row["_id"]["month"]): row
            for row in self._journal.monthly_account_flows(
                user_id, cash_ids, date_from, date_to, entity_id=entity_id
            )
        }
        opening_row = self._journal.account_sums(
            user_id, cash_ids, date_to=date_from, entity_id=entity_id
        )
        opening = (
            from_decimal128(opening_row["debit"]) - from_decimal128(opening_row["credit"])
            if opening_row
            else ZERO
        )

        monthly: list[CashFlowMonthLine] = []
        running = opening
        nets: list[Decimal] = []
        for offset in range(-months, 0):
            year, month = _shift_month(now_year, now_month, offset)
            row = flows.get((year, month))
            inflow = from_decimal128(row["debit"]) if row else ZERO
            outflow = from_decimal128(row["credit"]) if row else ZERO
            net = inflow - outflow
            running += net
            nets.append(net)
            monthly.append(
                CashFlowMonthLine(
                    month=_month_key(year, month),
                    month_title=month_title_fr(_month_key(year, month)),
                    inflow=format_amount(inflow),
                    outflow=format_amount(outflow),
                    net=format_amount(net),
                )
            )

        forecast_amount = (sum(nets, ZERO) / Decimal(months)).quantize(
            Decimal("0.001"), rounding=ROUND_HALF_UP
        )
        return CashFlowPublic(
            months=months,
            currency="TND",
            method=CASHFLOW_METHOD,
            cash_accounts=[f"{a['code']} — {a['name']}" for a in cash_accounts],
            period={"date_from": date_from, "date_to": date_to},
            opening_balance=format_amount(opening),
            monthly=monthly,
            closing_balance=format_amount(running),
            forecast={
                "month": current_month(),
                "amount": format_amount(forecast_amount),
            },
        ).model_dump(mode="json")

    # -------------------------------------------- configurable VAT (Phase 6)

    def get_vat_rates(self, *, user_id: ObjectId) -> dict[str, Any]:
        """The user's VAT rates (defaults when never configured)."""
        return {"rates": list(self._vat_rates(user_id))}

    def update_vat_rates(
        self,
        *,
        user_id: ObjectId,
        rates: list[int],
        request: Request | None = None,
    ) -> dict[str, Any]:
        """Replace the user's VAT rates (audited; applies to new entries)."""
        stored = self._vat_settings.upsert_rates(user_id, rates)
        self._audit.log(
            AuditAction.VAT_RATES_UPDATE,
            user_id=user_id,
            request=request,
            rates=stored["rates"],
        )
        return {"rates": list(stored["rates"])}

    # --------------------------------- entries from transactions (Phase 6)

    def generate_entries(
        self,
        *,
        user_id: ObjectId,
        payload: GenerateEntriesPayload,
        request: Request,
    ) -> dict[str, Any]:
        """Create journal entries from transactions (explicit, idempotent).

        One entry per mapped transaction: the category's ledger account on
        its normal side, the financial account's counterpart on the other
        side (explicit account_mapping, or class-5 defaults: cash -> 531,
        bank/card/savings -> 532). A transaction with an existing generated
        entry is skipped (unique index), so re-running is idempotent. The
        generated entries carry ``transaction_id`` and the account's
        ``entity_id``; they hold NO VAT detail (transactions do not split
        HT/TVA — that stays a manual entry).
        """
        # --- validate the user-confirmed category mapping ------------------
        category_ids = [ObjectId(line.category_id) for line in payload.mapping]
        categories_by_id = self._categories.find_by_ids_for_user(user_id, category_ids)
        for line in payload.mapping:
            if line.category_id not in categories_by_id:
                raise ApiError(404, ErrorCode.CATEGORY_NOT_FOUND, "Unknown category.")
        ledger_ids = [ObjectId(line.ledger_account_id) for line in payload.mapping]
        ledger_ids += [ObjectId(line.ledger_account_id) for line in payload.account_mapping]
        ledger_by_id = self._accounts.find_by_ids_for_user(user_id, ledger_ids)
        for ledger_id in ledger_ids:
            if str(ledger_id) not in ledger_by_id:
                raise ApiError(404, ErrorCode.LEDGER_ACCOUNT_NOT_FOUND, "Unknown ledger account.")
        mapping: dict[ObjectId, ObjectId] = {}
        for rule in payload.mapping:
            category = categories_by_id[rule.category_id]
            ledger = ledger_by_id[rule.ledger_account_id]
            if category["kind"] != ledger["type"]:
                raise ApiError(
                    422,
                    ErrorCode.MAPPING_TYPE_MISMATCH,
                    "A category of kind X must map to a ledger account of the "
                    "same type (income or expense).",
                    details={
                        "category_id": rule.category_id,
                        "category_kind": category["kind"],
                        "ledger_type": ledger["type"],
                    },
                )
            mapping[category["_id"]] = ledger["_id"]

        # --- optional explicit financial-account counterparts ---------------
        account_ids = [ObjectId(am.account_id) for am in payload.account_mapping]
        financial_by_id = self._financial_accounts.find_by_ids_for_user(user_id, account_ids)
        account_mapping: dict[ObjectId, ObjectId] = {}
        for am in payload.account_mapping:
            if am.account_id not in financial_by_id:
                raise ApiError(404, ErrorCode.ACCOUNT_NOT_FOUND, "Unknown account.")
            account_mapping[ObjectId(am.account_id)] = ObjectId(am.ledger_account_id)

        chart = {doc["code"]: doc for doc in self._accounts.list_for_user(user_id)}
        try:
            default_cash = chart[CASH_LEDGER_CODE]
            default_bank = chart[BANK_LEDGER_CODE]
        except KeyError:  # pragma: no cover - the chart is immutable, seeded
            raise ApiError(
                422,
                ErrorCode.MAPPING_TYPE_MISMATCH,
                "The default treasury ledger accounts are missing from the chart.",
            ) from None

        transactions = self._transactions.list_for_generation(
            user_id,
            date_from=payload.date_from,
            date_to=payload.date_to,
            limit=GENERATE_MAX_TRANSACTIONS,
        )
        used_account_ids = [t["account_id"] for t in transactions]
        accounts_by_id = self._financial_accounts.find_by_ids_for_user(user_id, used_account_ids)
        already = self._journal.existing_transaction_ids(user_id, [t["_id"] for t in transactions])

        created_ids: list[str] = []
        skipped_existing = 0
        skipped_unmapped = 0
        now = utcnow()
        for transaction in transactions:
            if transaction["_id"] in already:
                skipped_existing += 1
                continue
            category_id = transaction.get("category_id")
            if category_id is None:
                skipped_unmapped += 1
                continue
            mapped_ledger = mapping.get(category_id)
            if mapped_ledger is None:
                skipped_unmapped += 1
                continue
            account = accounts_by_id.get(str(transaction["account_id"]))
            if account is None:  # pragma: no cover - accounts are validated
                skipped_unmapped += 1
                continue
            counterpart = account_mapping.get(account["_id"])
            if counterpart is None:
                counterpart = (
                    default_cash["_id"] if account["type"] == "cash" else default_bank["_id"]
                )
            category = categories_by_id[str(category_id)]
            label = category["name"]
            lines = (
                [
                    {
                        "account_id": mapped_ledger,
                        "label": label,
                        "debit": transaction["amount"],
                        "credit": to_decimal128(ZERO),
                        "vat_rate": None,
                        "vat_amount": None,
                    },
                    {
                        "account_id": counterpart,
                        "label": account["name"],
                        "debit": to_decimal128(ZERO),
                        "credit": transaction["amount"],
                        "vat_rate": None,
                        "vat_amount": None,
                    },
                ]
                if transaction["type"] == "expense"
                else [
                    {
                        "account_id": counterpart,
                        "label": account["name"],
                        "debit": transaction["amount"],
                        "credit": to_decimal128(ZERO),
                        "vat_rate": None,
                        "vat_amount": None,
                    },
                    {
                        "account_id": mapped_ledger,
                        "label": label,
                        "debit": to_decimal128(ZERO),
                        "credit": transaction["amount"],
                        "vat_rate": None,
                        "vat_amount": None,
                    },
                ]
            )
            entry = {
                "user_id": user_id,
                "date": transaction["date"],
                "reference": f"GEN-{transaction['_id']}",
                "note": transaction.get("note"),
                "entity_id": account.get("entity_id"),
                "transaction_id": transaction["_id"],
                "lines": lines,
                "created_at": now,
                "updated_at": now,
                "version": 1,
            }
            try:
                inserted = self._journal.insert(entry)
            except DuplicateKeyError:
                # Lost a race against a concurrent generation call.
                skipped_existing += 1
                continue
            created_ids.append(str(inserted["_id"]))

        self._audit.log(
            AuditAction.ACCOUNTING_GENERATE,
            user_id=user_id,
            request=request,
            created=len(created_ids),
            skipped_existing=skipped_existing,
            skipped_unmapped=skipped_unmapped,
        )
        return {
            "created": len(created_ids),
            "skipped_existing": skipped_existing,
            "skipped_unmapped": skipped_unmapped,
            "entry_ids": created_ids,
        }

    # ------------------------------------------------------------- xlsx exports

    def _xlsx_bytes(self, wb: Workbook) -> bytes:
        buffer = io.BytesIO()
        wb.save(buffer)
        return buffer.getvalue()

    @staticmethod
    def _header(ws: Any, row: int, columns: list[str], widths: list[int]) -> None:
        for index, (title, width) in enumerate(zip(columns, widths, strict=True), start=1):
            cell = ws.cell(row=row, column=index, value=title)
            cell.font = _HEADER_FONT
            cell.fill = _HEADER_FILL
            ws.column_dimensions[get_column_letter(index)].width = width

    def balance_sheet_xlsx(
        self,
        *,
        user_id: ObjectId,
        month: str,
        request: Request | None = None,
        entity_id: ObjectId | None = None,
    ) -> bytes:
        """The balance sheet as an Excel workbook (French labels)."""
        sheet = self.balance_sheet(user_id=user_id, month=month, entity_id=entity_id)
        wb = Workbook()
        ws = wb.worksheets[0]  # the default sheet ("active" is Optional in the stubs)
        ws.title = "Bilan"
        ws["A1"] = f"Bilan — {sheet['month_title']}"
        ws["A1"].font = Font(bold=True, size=14)
        ws["A2"] = "FinSight · montants en TND (hors TVA)"
        ws["A2"].font = Font(italic=True, color="808080")
        self._header(ws, 4, ["ACTIF", "Solde"], [46, 16])

        row = 5
        for line in sheet["assets"]:
            ws.cell(row=row, column=1, value=f"{line['code']} — {line['name']}")
            ws.cell(row=row, column=2, value=line["balance"]).number_format = "#,##0.000"
            ws.cell(row=row, column=2).alignment = _RIGHT
            row += 1
        ws.cell(row=row, column=1, value="Total actif").font = _TOTAL_FONT
        cell = ws.cell(row=row, column=2, value=sheet["totals"]["assets"])
        cell.font = _TOTAL_FONT
        cell.number_format = "#,##0.000"
        cell.alignment = _RIGHT
        row += 2

        self._header(ws, row, ["PASSIF", "Solde"], [46, 16])
        row += 1
        passif = [
            *(f"{line['code']} — {line['name']}" for line in sheet["liabilities"]),
            *(f"{line['code']} — {line['name']}" for line in sheet["equity"]),
            "Résultat de la période",
        ]
        passif_values = [
            *(line["balance"] for line in sheet["liabilities"]),
            *(line["balance"] for line in sheet["equity"]),
            sheet["result"]["net"],
        ]
        for label, value in zip(passif, passif_values, strict=True):
            ws.cell(row=row, column=1, value=label)
            ws.cell(row=row, column=2, value=value).number_format = "#,##0.000"
            ws.cell(row=row, column=2).alignment = _RIGHT
            row += 1
        ws.cell(row=row, column=1, value="Total passif").font = _TOTAL_FONT
        cell = ws.cell(row=row, column=2, value=sheet["totals"]["liabilities_and_equity"])
        cell.font = _TOTAL_FONT
        cell.number_format = "#,##0.000"
        cell.alignment = _RIGHT

        self._audit.log(
            AuditAction.ACCOUNTING_EXPORT,
            user_id=user_id,
            request=request,
            statement="balance_sheet",
            month=month,
            format="xlsx",
        )
        return self._xlsx_bytes(wb)

    def income_statement_xlsx(
        self,
        *,
        user_id: ObjectId,
        year: int,
        request: Request | None = None,
        entity_id: ObjectId | None = None,
    ) -> bytes:
        """The income statement as an Excel workbook (French labels)."""
        sheet = self.income_statement(user_id=user_id, year=year, entity_id=entity_id)
        wb = Workbook()
        ws = wb.worksheets[0]  # the default sheet ("active" is Optional in the stubs)
        ws.title = "Compte de résultat"
        ws["A1"] = f"Compte de résultat — {year}"
        ws["A1"].font = Font(bold=True, size=14)
        ws["A2"] = "FinSight · montants en TND (hors TVA)"
        ws["A2"].font = Font(italic=True, color="808080")

        self._header(ws, 4, ["PRODUITS", "Montant"], [46, 16])
        row = 5
        for line in sheet["income"]:
            ws.cell(row=row, column=1, value=f"{line['code']} — {line['name']}")
            ws.cell(row=row, column=2, value=line["balance"]).number_format = "#,##0.000"
            ws.cell(row=row, column=2).alignment = _RIGHT
            row += 1
        ws.cell(row=row, column=1, value="Total produits").font = _TOTAL_FONT
        cell = ws.cell(row=row, column=2, value=sheet["totals"]["income"])
        cell.font = _TOTAL_FONT
        cell.number_format = "#,##0.000"
        cell.alignment = _RIGHT
        row += 2

        self._header(ws, row, ["CHARGES", "Montant"], [46, 16])
        row += 1
        for line in sheet["expenses"]:
            ws.cell(row=row, column=1, value=f"{line['code']} — {line['name']}")
            ws.cell(row=row, column=2, value=line["balance"]).number_format = "#,##0.000"
            ws.cell(row=row, column=2).alignment = _RIGHT
            row += 1
        ws.cell(row=row, column=1, value="Total charges").font = _TOTAL_FONT
        cell = ws.cell(row=row, column=2, value=sheet["totals"]["expenses"])
        cell.font = _TOTAL_FONT
        cell.number_format = "#,##0.000"
        cell.alignment = _RIGHT
        row += 2

        ws.cell(row=row, column=1, value=f"Résultat de l'exercice {year}").font = _TOTAL_FONT
        cell = ws.cell(row=row, column=2, value=sheet["totals"]["net"])
        cell.font = _TOTAL_FONT
        cell.number_format = "#,##0.000"
        cell.alignment = _RIGHT

        self._audit.log(
            AuditAction.ACCOUNTING_EXPORT,
            user_id=user_id,
            request=request,
            statement="income_statement",
            year=year,
            format="xlsx",
        )
        return self._xlsx_bytes(wb)

    def vat_xlsx(
        self,
        *,
        user_id: ObjectId,
        year: int,
        request: Request | None = None,
        entity_id: ObjectId | None = None,
    ) -> bytes:
        """The annual VAT summary as an Excel workbook (quarterly grid)."""
        summary = self.vat_summary(user_id=user_id, year=year, entity_id=entity_id)
        wb = Workbook()
        ws = wb.worksheets[0]  # the default sheet ("active" is Optional in the stubs)
        ws.title = "TVA"
        ws["A1"] = f"Récapitulatif TVA — {year}"
        ws["A1"].font = Font(bold=True, size=14)
        ws["A2"] = "FinSight · taux tunisiens 7 / 13 / 19 %"
        ws["A2"].font = Font(italic=True, color="808080")

        self._header(
            ws,
            4,
            ["Taux", "Base collectée", "TVA collectée", "Base déductible", "TVA déductible"],
            [10, 20, 18, 20, 18],
        )
        row = 5
        for line in summary["rates"]:
            ws.cell(row=row, column=1, value=f"{line['rate']} %")
            for column, key in enumerate(
                ("base_collected", "vat_collected", "base_deductible", "vat_deductible"), start=2
            ):
                cell = ws.cell(row=row, column=column, value=line[key])
                cell.number_format = "#,##0.000"
                cell.alignment = _RIGHT
            row += 1
        row += 1

        self._header(
            ws,
            row,
            ["Trimestre", "TVA collectée", "TVA déductible", "TVA à payer"],
            [10, 20, 20, 18],
        )
        row += 1
        for line in summary["quarters"]:
            ws.cell(row=row, column=1, value=f"T{line['quarter']}")
            for column, key in enumerate(("collected", "deductible", "payable"), start=2):
                cell = ws.cell(row=row, column=column, value=line[key])
                cell.number_format = "#,##0.000"
                cell.alignment = _RIGHT
            row += 1
        ws.cell(row=row, column=1, value="Année").font = _TOTAL_FONT
        for column, key in enumerate(("collected", "deductible", "payable"), start=2):
            cell = ws.cell(row=row, column=column, value=summary["totals"][key])
            cell.font = _TOTAL_FONT
            cell.number_format = "#,##0.000"
            cell.alignment = _RIGHT

        self._audit.log(
            AuditAction.ACCOUNTING_EXPORT,
            user_id=user_id,
            request=request,
            statement="vat",
            year=year,
            format="xlsx",
        )
        return self._xlsx_bytes(wb)

    def trial_balance_xlsx(
        self,
        *,
        user_id: ObjectId,
        month: str,
        request: Request | None = None,
        entity_id: ObjectId | None = None,
    ) -> bytes:
        """The trial balance as an Excel workbook (French labels)."""
        balance = self.trial_balance(user_id=user_id, month=month, entity_id=entity_id)
        wb = Workbook()
        ws = wb.worksheets[0]  # the default sheet ("active" is Optional in the stubs)
        ws.title = "Balance"
        ws["A1"] = f"Balance des comptes — {balance['month_title']}"
        ws["A1"].font = Font(bold=True, size=14)
        ws["A2"] = "FinSight · soldes cumulés à la fin du mois (TND)"
        ws["A2"].font = Font(italic=True, color="808080")

        self._header(ws, 4, ["Compte", "Type", "Débit", "Crédit", "Solde"], [40, 14, 16, 16, 16])
        row = 5
        for line in balance["items"]:
            ws.cell(row=row, column=1, value=f"{line['code']} — {line['name']}")
            ws.cell(row=row, column=2, value=line["type"])
            for column, key in enumerate(("debit", "credit", "balance"), start=3):
                cell = ws.cell(row=row, column=column, value=line[key])
                cell.number_format = "#,##0.000"
                cell.alignment = _RIGHT
            row += 1
        ws.cell(row=row, column=1, value="Totaux").font = _TOTAL_FONT
        for column, key in enumerate(("debit", "credit"), start=3):
            cell = ws.cell(row=row, column=column, value=balance["totals"][key])
            cell.font = _TOTAL_FONT
            cell.number_format = "#,##0.000"
            cell.alignment = _RIGHT

        self._audit.log(
            AuditAction.ACCOUNTING_EXPORT,
            user_id=user_id,
            request=request,
            statement="trial_balance",
            month=month,
            format="xlsx",
        )
        return self._xlsx_bytes(wb)

    # -------------------------------------------------------------- PDF (Phase 6)

    _PDF_STYLE = TableStyle(
        [
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F8FAFC")]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]
    )

    def _build_pdf(self, *, title: str, meta: str, tables: list[Table]) -> bytes:
        """Assemble a printable French PDF from heading + tables (reportlab)."""
        buffer = io.BytesIO()
        document = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=16 * mm,
            bottomMargin=16 * mm,
            title=title,
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "StatementTitle", parent=styles["Title"], fontSize=20, spaceAfter=4
        )
        meta_style = ParagraphStyle(
            "StatementMeta", parent=styles["Normal"], fontSize=10, textColor=colors.grey
        )
        story: list[Any] = [
            Paragraph(title, title_style),
            Paragraph(meta, meta_style),
            Spacer(1, 10 * mm),
        ]
        for index, table in enumerate(tables):
            if index > 0:
                story.append(Spacer(1, 8 * mm))
            story.append(table)
        story.append(Spacer(1, 8 * mm))
        story.append(
            Paragraph(
                f"Généré le {utcnow().strftime('%d/%m/%Y à %H:%M')} UTC par FinSight",
                meta_style,
            )
        )
        document.build(story)
        return buffer.getvalue()

    @staticmethod
    def _pdf_table(rows: list[list[str]], widths: list[float]) -> Table:
        table = Table(rows, colWidths=[w * mm for w in widths])
        table.setStyle(AccountingService._PDF_STYLE)
        return table

    def balance_sheet_pdf(
        self,
        *,
        user_id: ObjectId,
        month: str,
        request: Request | None = None,
        entity_id: ObjectId | None = None,
    ) -> bytes:
        """The balance sheet as a printable French PDF (reportlab)."""
        sheet = self.balance_sheet(user_id=user_id, month=month, entity_id=entity_id)
        actif_rows = [["ACTIF", "Solde (TND)"]]
        actif_rows += [
            [f"{line['code']} — {line['name']}", format_tnd_fr(Decimal(line["balance"]))]
            for line in sheet["assets"]
        ]
        actif_rows.append(["Total actif", format_tnd_fr(Decimal(sheet["totals"]["assets"]))])
        passif_rows = [["PASSIF", "Solde (TND)"]]
        passif_rows += [
            [f"{line['code']} — {line['name']}", format_tnd_fr(Decimal(line["balance"]))]
            for line in sheet["liabilities"]
        ]
        passif_rows += [
            [f"{line['code']} — {line['name']}", format_tnd_fr(Decimal(line["balance"]))]
            for line in sheet["equity"]
        ]
        passif_rows.append(
            ["Résultat de la période", format_tnd_fr(Decimal(sheet["result"]["net"]))]
        )
        passif_rows.append(
            [
                "Total passif",
                format_tnd_fr(Decimal(sheet["totals"]["liabilities_and_equity"])),
            ]
        )
        payload = self._build_pdf(
            title=f"Bilan — {sheet['month_title']}",
            meta="FinSight · montants en TND (hors TVA)",
            tables=[
                self._pdf_table(actif_rows, [130, 44]),
                self._pdf_table(passif_rows, [130, 44]),
            ],
        )
        self._audit.log(
            AuditAction.ACCOUNTING_EXPORT,
            user_id=user_id,
            request=request,
            statement="balance_sheet",
            month=month,
            format="pdf",
        )
        return payload

    def income_statement_pdf(
        self,
        *,
        user_id: ObjectId,
        year: int,
        request: Request | None = None,
        entity_id: ObjectId | None = None,
    ) -> bytes:
        """The income statement as a printable French PDF (reportlab)."""
        sheet = self.income_statement(user_id=user_id, year=year, entity_id=entity_id)
        produits_rows = [["PRODUITS", "Montant (TND)"]]
        produits_rows += [
            [f"{line['code']} — {line['name']}", format_tnd_fr(Decimal(line["balance"]))]
            for line in sheet["income"]
        ]
        produits_rows.append(["Total produits", format_tnd_fr(Decimal(sheet["totals"]["income"]))])
        charges_rows = [["CHARGES", "Montant (TND)"]]
        charges_rows += [
            [f"{line['code']} — {line['name']}", format_tnd_fr(Decimal(line["balance"]))]
            for line in sheet["expenses"]
        ]
        charges_rows.append(["Total charges", format_tnd_fr(Decimal(sheet["totals"]["expenses"]))])
        charges_rows.append(
            [
                f"Résultat de l'exercice {year}",
                format_tnd_fr(Decimal(sheet["totals"]["net"])),
            ]
        )
        payload = self._build_pdf(
            title=f"Compte de résultat — {year}",
            meta="FinSight · montants en TND (hors TVA)",
            tables=[
                self._pdf_table(produits_rows, [130, 44]),
                self._pdf_table(charges_rows, [130, 44]),
            ],
        )
        self._audit.log(
            AuditAction.ACCOUNTING_EXPORT,
            user_id=user_id,
            request=request,
            statement="income_statement",
            year=year,
            format="pdf",
        )
        return payload

    def vat_pdf(
        self,
        *,
        user_id: ObjectId,
        year: int,
        request: Request | None = None,
        entity_id: ObjectId | None = None,
    ) -> bytes:
        """The annual VAT summary as a printable French PDF (reportlab)."""
        summary = self.vat_summary(user_id=user_id, year=year, entity_id=entity_id)
        rates_rows = [["Taux", "Base collectée", "TVA collectée", "Base déduct.", "TVA déduct."]]
        for line in summary["rates"]:
            rates_rows.append(
                [
                    f"{line['rate']} %",
                    format_tnd_fr(Decimal(line["base_collected"])),
                    format_tnd_fr(Decimal(line["vat_collected"])),
                    format_tnd_fr(Decimal(line["base_deductible"])),
                    format_tnd_fr(Decimal(line["vat_deductible"])),
                ]
            )
        quarters_rows = [["Trimestre", "TVA collectée", "TVA déductible", "TVA à payer"]]
        for line in summary["quarters"]:
            quarters_rows.append(
                [
                    f"T{line['quarter']}",
                    format_tnd_fr(Decimal(line["collected"])),
                    format_tnd_fr(Decimal(line["deductible"])),
                    format_tnd_fr(Decimal(line["payable"])),
                ]
            )
        quarters_rows.append(
            [
                "Année",
                format_tnd_fr(Decimal(summary["totals"]["collected"])),
                format_tnd_fr(Decimal(summary["totals"]["deductible"])),
                format_tnd_fr(Decimal(summary["totals"]["payable"])),
            ]
        )
        payload = self._build_pdf(
            title=f"Récapitulatif TVA — {year}",
            meta="FinSight · taux configurables · TVA signée (extournes déduites)",
            tables=[
                self._pdf_table(rates_rows, [24, 38, 38, 38, 36]),
                self._pdf_table(quarters_rows, [30, 44, 44, 40]),
            ],
        )
        self._audit.log(
            AuditAction.ACCOUNTING_EXPORT,
            user_id=user_id,
            request=request,
            statement="vat",
            year=year,
            format="pdf",
        )
        return payload


def seed_ledger_accounts(repository: LedgerAccountsRepository, user_id: ObjectId) -> None:
    """Create the default chart of accounts of a new user (13 accounts)."""
    from app.constants import DEFAULT_LEDGER_ACCOUNTS

    now = utcnow()
    documents = [
        {
            "user_id": user_id,
            "code": code,
            "name": name,
            "type": account_type,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        for code, name, account_type in DEFAULT_LEDGER_ACCOUNTS
    ]
    repository.seed_defaults(user_id, documents)
