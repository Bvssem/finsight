"""Lazy dependency providers for route handlers."""

from __future__ import annotations

from app.db.mongo import get_db
from app.repositories.accounts import AccountsRepository
from app.repositories.audit_logs import AuditLogsRepository
from app.repositories.bank_links import BankLinksRepository
from app.repositories.budgets import BudgetsRepository
from app.repositories.categories import CategoriesRepository
from app.repositories.documents import DocumentsRepository
from app.repositories.entities import EntitiesRepository
from app.repositories.imports import ImportsRepository
from app.repositories.refresh_tokens import RefreshTokensRepository
from app.repositories.stats import StatsRepository
from app.repositories.transactions import TransactionsRepository
from app.repositories.users import UsersRepository
from app.services.accounts_service import AccountService
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService
from app.services.bank_service import BankService
from app.services.budgets_service import BudgetsService
from app.services.categories_service import CategoryService
from app.services.documents_service import DocumentsService
from app.services.entities_service import EntityService
from app.services.import_service import ImportService
from app.services.stats_service import StatsService
from app.services.transactions_service import TransactionService
from app.services.users_service import UsersService


def get_auth_service() -> AuthService:
    """Build an AuthService bound to the current application's database."""
    db = get_db()
    return AuthService(
        users=UsersRepository(db),
        refresh_tokens=RefreshTokensRepository(db),
        categories=CategoriesRepository(db),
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
