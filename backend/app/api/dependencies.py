"""Lazy dependency providers for route handlers."""

from __future__ import annotations

from app.db.mongo import get_db
from app.repositories.audit_logs import AuditLogsRepository
from app.repositories.budgets import BudgetsRepository
from app.repositories.categories import CategoriesRepository
from app.repositories.refresh_tokens import RefreshTokensRepository
from app.repositories.stats import StatsRepository
from app.repositories.transactions import TransactionsRepository
from app.repositories.users import UsersRepository
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService
from app.services.budgets_service import BudgetsService
from app.services.categories_service import CategoryService
from app.services.stats_service import StatsService
from app.services.transactions_service import TransactionService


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
