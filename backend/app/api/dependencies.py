"""Lazy dependency providers for route handlers."""

from __future__ import annotations

from flask import current_app

from app.db.mongo import get_db
from app.repositories.accounts import AccountsRepository
from app.repositories.assets import AssetsRepository
from app.repositories.audit_logs import AuditLogsRepository
from app.repositories.bank_links import BankLinksRepository
from app.repositories.branches import BranchesRepository
from app.repositories.budgets import BudgetsRepository
from app.repositories.categories import CategoriesRepository
from app.repositories.documents import DocumentsRepository
from app.repositories.entities import EntitiesRepository
from app.repositories.expense_reports import ExpenseReportsRepository
from app.repositories.imports import ImportsRepository
from app.repositories.journal_entries import JournalEntriesRepository
from app.repositories.ledger_accounts import LedgerAccountsRepository
from app.repositories.notifications import (
    NotificationSettingsRepository,
    NotificationsRepository,
)
from app.repositories.refresh_tokens import RefreshTokensRepository
from app.repositories.scope_models import ScopeModelsRepository
from app.repositories.stats import StatsRepository
from app.repositories.transactions import TransactionsRepository
from app.repositories.users import UsersRepository
from app.repositories.vat_settings import VatSettingsRepository
from app.services.accounting_service import AccountingService
from app.services.accounts_service import AccountService
from app.services.admin_service import AdminService
from app.services.assets_service import AssetsService
from app.services.assistant_service import AssistantService
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService
from app.services.bank_service import BankService
from app.services.branches_service import BranchesService
from app.services.budgets_service import BudgetsService
from app.services.categories_service import CategoryService
from app.services.documents_service import DocumentsService
from app.services.entities_service import EntityService
from app.services.expense_reports_service import ExpenseReportsService
from app.services.import_service import ImportService
from app.services.insights_service import InsightsService
from app.services.lifecycle_service import build_lifecycle_service
from app.services.ml_service import MlService
from app.services.notifications_service import NotificationsService
from app.services.ocr_engine import OcrEngine
from app.services.receipt_service import ReceiptService
from app.services.report_service import ReportService
from app.services.scope_service import ScopeService
from app.services.stats_service import StatsService
from app.services.sync_service import SyncService
from app.services.transactions_service import TransactionService
from app.services.users_service import UsersService


def get_auth_service() -> AuthService:
    """Build an AuthService bound to the current application's database."""
    db = get_db()
    return AuthService(
        users=UsersRepository(db),
        refresh_tokens=RefreshTokensRepository(db),
        categories=CategoriesRepository(db),
        ledger_accounts=LedgerAccountsRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
    )


def get_category_service() -> CategoryService:
    """Build a CategoryService bound to the current application's database."""
    db = get_db()
    return CategoryService(
        categories=CategoriesRepository(db),
        transactions=TransactionsRepository(db),
        budgets=BudgetsRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
    )


def get_transaction_service() -> TransactionService:
    """Build a TransactionService bound to the current application's database."""
    db = get_db()
    return TransactionService(
        transactions=TransactionsRepository(db),
        categories=CategoriesRepository(db),
        accounts=AccountsRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
        expense_reports=ExpenseReportsRepository(db),
    )


def get_stats_service() -> StatsService:
    """Build a StatsService bound to the current application's database."""
    db = get_db()
    return StatsService(stats=StatsRepository(db), categories=CategoriesRepository(db))


def get_budgets_service() -> BudgetsService:
    """Build a BudgetsService bound to the current application's database."""
    db = get_db()
    return BudgetsService(
        budgets=BudgetsRepository(db),
        categories=CategoriesRepository(db),
        stats=StatsRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
    )


def get_entity_service() -> EntityService:
    """Build an EntityService bound to the current application's database."""
    db = get_db()
    return EntityService(
        entities=EntitiesRepository(db),
        accounts=AccountsRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
    )


def get_account_service() -> AccountService:
    """Build an AccountService bound to the current application's database."""
    db = get_db()
    return AccountService(
        accounts=AccountsRepository(db),
        entities=EntitiesRepository(db),
        stats=StatsRepository(db),
        transactions=TransactionsRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
    )


def get_users_service() -> UsersService:
    """Build a UsersService bound to the current application's database."""
    db = get_db()
    return UsersService(
        users=UsersRepository(db),
        refresh_tokens=RefreshTokensRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
        lifecycle=build_lifecycle_service(db),
    )


def get_import_service() -> ImportService:
    """Build an ImportService bound to the current application's database."""
    db = get_db()
    return ImportService(
        imports=ImportsRepository(db),
        transactions=TransactionsRepository(db),
        categories=CategoriesRepository(db),
        accounts=AccountsRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
        expense_reports=ExpenseReportsRepository(db),
    )


def get_bank_service() -> BankService:
    """Build a BankService bound to the current application's database."""
    db = get_db()
    return BankService(
        links=BankLinksRepository(db),
        accounts=AccountsRepository(db),
        imports=get_import_service(),
        audit=AuditService(AuditLogsRepository(db)),
    )


def get_documents_service() -> DocumentsService:
    """Build a DocumentsService bound to the current application's database."""
    db = get_db()
    return DocumentsService(
        documents=DocumentsRepository(db),
        transactions=TransactionsRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
    )


def get_receipt_service() -> ReceiptService:
    """Build a ReceiptService bound to the current application's database.

    The OCR engine language comes from the app config (``fra`` by default,
    falling back to ``eng`` when the traineddata file is missing). The
    transaction service backs the draft confirmation flow (Phase 3), which
    reuses the regular transaction creation validation.
    """
    db = get_db()
    return ReceiptService(
        documents=DocumentsRepository(db),
        transactions=TransactionsRepository(db),
        categories=CategoriesRepository(db),
        engine=OcrEngine(language=current_app.config["OCR_LANGUAGE"]),
        audit=AuditService(AuditLogsRepository(db)),
        transaction_service=TransactionService(
            transactions=TransactionsRepository(db),
            categories=CategoriesRepository(db),
            accounts=AccountsRepository(db),
            audit=AuditService(AuditLogsRepository(db)),
            expense_reports=ExpenseReportsRepository(db),
        ),
    )


def get_report_service() -> ReportService:
    """Build a ReportService bound to the current application's database."""
    db = get_db()
    return ReportService(
        stats=StatsRepository(db),
        categories=CategoriesRepository(db),
        users=UsersRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
    )


def get_expense_reports_service() -> ExpenseReportsService:
    """Build an ExpenseReportsService bound to the current app's database."""
    db = get_db()
    return ExpenseReportsService(
        reports=ExpenseReportsRepository(db),
        transactions=TransactionsRepository(db),
        categories=CategoriesRepository(db),
        users=UsersRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
    )


def get_accounting_service() -> AccountingService:
    """Build an AccountingService bound to the current application's database."""
    db = get_db()
    return AccountingService(
        ledger_accounts=LedgerAccountsRepository(db),
        journal=JournalEntriesRepository(db),
        vat_settings=VatSettingsRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
    )


def get_assets_service() -> AssetsService:
    """Build an AssetsService bound to the current application's database."""
    db = get_db()
    return AssetsService(
        assets=AssetsRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
    )


def get_ml_service() -> MlService:
    """Build an MlService bound to the current application's database."""
    db = get_db()
    return MlService(
        transactions=TransactionsRepository(db),
        categories=CategoriesRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
    )


def get_insights_service() -> InsightsService:
    """Build an InsightsService bound to the current application's database."""
    db = get_db()
    return InsightsService(
        transactions=TransactionsRepository(db),
        categories=CategoriesRepository(db),
        budgets=BudgetsRepository(db),
    )


def get_scope_service() -> ScopeService:
    """Build a ScopeService bound to the current application's database."""
    db = get_db()
    return ScopeService(
        transactions=TransactionsRepository(db),
        scope_models=ScopeModelsRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
    )


def get_notifications_service() -> NotificationsService:
    """Build a NotificationsService bound to the current application's database."""
    db = get_db()
    return NotificationsService(
        notifications=NotificationsRepository(db),
        settings=NotificationSettingsRepository(db),
        budgets=BudgetsRepository(db),
        categories=CategoriesRepository(db),
        stats=StatsRepository(db),
        transactions=TransactionsRepository(db),
    )


def get_branches_service() -> BranchesService:
    """Build a BranchesService bound to the current application's database."""
    return BranchesService(branches=BranchesRepository(get_db()))


def get_assistant_service() -> AssistantService:
    """Build an AssistantService bound to the current application's database."""
    db = get_db()
    return AssistantService(
        transactions=TransactionsRepository(db),
        categories=CategoriesRepository(db),
        budgets=BudgetsRepository(db),
    )


def get_sync_service() -> SyncService:
    """Build a SyncService bound to the current application's database."""
    db = get_db()
    return SyncService(
        transactions_repo=TransactionsRepository(db),
        transactions=get_transaction_service(),
        audit=AuditService(AuditLogsRepository(db)),
    )


def get_admin_service() -> AdminService:
    """Build an AdminService bound to the current application's database."""
    db = get_db()
    return AdminService(
        users=UsersRepository(db),
        transactions=TransactionsRepository(db),
        budgets=BudgetsRepository(db),
        imports=ImportsRepository(db),
        journal_entries=JournalEntriesRepository(db),
        assets=AssetsRepository(db),
        audit_logs=AuditLogsRepository(db),
        refresh_tokens=RefreshTokensRepository(db),
        lifecycle=build_lifecycle_service(db),
        audit=AuditService(AuditLogsRepository(db)),
    )
