"""Account lifecycle service (Phase 2): data export + deletion cascade.

One implementation serves both the self-service route (``POST /users/me/
delete``) and the admin route (``DELETE /admin/users/<id>``), so the two can
never drift apart.

What the cascade deletes (everything the user owns):

* transactions, budgets, categories, entities, accounts, imports,
  bank_links, journal_entries, ledger_accounts, assets,
  notifications, notification_settings, expense_reports (Phase 7) —

  notifications, notification_settings, scope_models —
  ``delete_many`` per collection;
* documents — every GridFS file (``fs.files`` **and** ``fs.chunks``);
* refresh_tokens — physically removed (credentials never survive the
  account, and they are never part of an export);
* the user document itself, last.

What it deliberately KEEPS:

* ``audit_logs`` — the audit trail is security evidence, not user data;
  entries keep the deleted user's id so administrators can still see that
  a deletion happened, who triggered it and when;
* ``branches`` — a global demo catalog, not user-scoped.

The cascade is a sequence of single-collection deletions, not one
multi-document transaction: standalone MongoDB deployments do not provide
those. Deletion order goes from dependent documents to the account itself,
so a failure at worst leaves orphans of an already-deleted account — never
a live account with missing data. The per-collection counts returned to
the caller (and written to the audit log) make any partial failure visible.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from bson import Decimal128, ObjectId
from pymongo.database import Database

from app.core.money import format_amount, from_decimal128
from app.core.tokens import utcnow
from app.repositories.accounts import AccountsRepository
from app.repositories.assets import AssetsRepository
from app.repositories.bank_links import BankLinksRepository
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
from app.repositories.transactions import TransactionsRepository
from app.repositories.users import UsersRepository
from app.repositories.vat_settings import VatSettingsRepository


def _serialize(value: Any) -> Any:
    """BSON-safe conversion for the JSON export.

    ``ObjectId`` becomes its string form, ``datetime`` an ISO-8601 UTC
    timestamp, ``Decimal128`` a string with exactly 3 decimals (millimes,
    like every other money representation in the API).
    """
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, Decimal128):
        return format_amount(from_decimal128(value))
    if isinstance(value, Decimal):
        return format_amount(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _serialize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_serialize(item) for item in value]
    return value


class AccountLifecycleService:
    """Cascade deletion and full-data export for one account."""

    def __init__(
        self,
        users: UsersRepository,
        accounts: AccountsRepository,
        entities: EntitiesRepository,
        categories: CategoriesRepository,
        transactions: TransactionsRepository,
        budgets: BudgetsRepository,
        imports: ImportsRepository,
        bank_links: BankLinksRepository,
        journal_entries: JournalEntriesRepository,
        ledger_accounts: LedgerAccountsRepository,
        assets: AssetsRepository,
        notifications: NotificationsRepository,
        notification_settings: NotificationSettingsRepository,
        vat_settings: VatSettingsRepository,
        expense_reports: ExpenseReportsRepository,
        scope_models: ScopeModelsRepository,
        documents: DocumentsRepository,
        refresh_tokens: RefreshTokensRepository,
    ) -> None:
        self._users = users
        self._accounts = accounts
        self._entities = entities
        self._categories = categories
        self._transactions = transactions
        self._budgets = budgets
        self._imports = imports
        self._bank_links = bank_links
        self._journal_entries = journal_entries
        self._ledger_accounts = ledger_accounts
        self._assets = assets
        self._notifications = notifications
        self._notification_settings = notification_settings
        self._vat_settings = vat_settings
        self._expense_reports = expense_reports

        self._scope_models = scope_models
        self._documents = documents
        self._refresh_tokens = refresh_tokens

    # ------------------------------------------------------------------ export

    def export_user_data(self, user_id: ObjectId) -> dict[str, Any]:
        """The user's complete data as one JSON-ready structure.

        Sections mirror the collections; every document is serialized with
        :func:`_serialize` (ids as strings, dates ISO-8601, amounts with 3
        decimals). GridFS documents contribute their metadata only — binary
        contents are downloadable individually while the account exists.
        """
        user = self._users.find_by_id(user_id)
        if user is None:
            return {}

        sections: dict[str, list[dict[str, Any]]] = {
            "entities": self._entities.export_all_for_user(user_id),
            "accounts": self._accounts.export_all_for_user(user_id),
            "categories": self._categories.export_all_for_user(user_id),
            "transactions": self._transactions.export_all_for_user(user_id),
            "budgets": self._budgets.export_all_for_user(user_id),
            "imports": self._imports.export_all_for_user(user_id),
            "bank_links": self._bank_links.export_all_for_user(user_id),
            "journal_entries": self._journal_entries.export_all_for_user(user_id),
            "ledger_accounts": self._ledger_accounts.export_all_for_user(user_id),
            "assets": self._assets.export_all_for_user(user_id),
            "notifications": self._notifications.export_all_for_user(user_id),
            "notification_settings": self._notification_settings.export_all_for_user(user_id),
            "vat_settings": self._vat_settings.export_all_for_user(user_id),
            "expense_reports": self._expense_reports.export_all_for_user(user_id),
            "scope_models": self._scope_models.export_all_for_user(user_id),
            "documents": self._documents.export_all_for_user(user_id),
        }

        return {
            "exported_at": _serialize(utcnow()),
            "user": _serialize(user),
            "counts": {name: len(items) for name, items in sections.items()},
            **{name: _serialize(items) for name, items in sections.items()},
        }

    # ---------------------------------------------------------------- deletion

    def delete_user_data(self, user_id: ObjectId) -> dict[str, int]:
        """Delete everything the user owns, account included.

        Returns the per-collection deletion counts (also written to the
        audit log by the callers). The user document is deleted LAST so an
        interrupted cascade never leaves a live account without data.
        """
        counts = {
            "transactions": self._transactions.delete_all_for_user(user_id),
            "budgets": self._budgets.delete_all_for_user(user_id),
            "documents": self._documents.delete_all_for_user(user_id),
            "bank_links": self._bank_links.delete_all_for_user(user_id),
            "journal_entries": self._journal_entries.delete_all_for_user(user_id),
            "ledger_accounts": self._ledger_accounts.delete_all_for_user(user_id),
            "assets": self._assets.delete_all_for_user(user_id),
            "imports": self._imports.delete_all_for_user(user_id),
            "notifications": self._notifications.delete_all_for_user(user_id),
            "notification_settings": self._notification_settings.delete_all_for_user(user_id),
            "vat_settings": self._vat_settings.delete_all_for_user(user_id),
            "expense_reports": self._expense_reports.delete_all_for_user(user_id),
            "scope_models": self._scope_models.delete_all_for_user(user_id),
            "accounts": self._accounts.delete_all_for_user(user_id),
            "categories": self._categories.delete_all_for_user(user_id),
            "entities": self._entities.delete_all_for_user(user_id),
            "refresh_tokens": self._refresh_tokens.delete_all_for_user(user_id),
        }
        counts["users"] = 1 if self._users.delete_by_id(user_id) else 0
        return counts


def build_lifecycle_service(db: Database) -> AccountLifecycleService:
    """Factory used by the dependency wiring (one call site per service)."""
    return AccountLifecycleService(
        users=UsersRepository(db),
        accounts=AccountsRepository(db),
        entities=EntitiesRepository(db),
        categories=CategoriesRepository(db),
        transactions=TransactionsRepository(db),
        budgets=BudgetsRepository(db),
        imports=ImportsRepository(db),
        bank_links=BankLinksRepository(db),
        journal_entries=JournalEntriesRepository(db),
        ledger_accounts=LedgerAccountsRepository(db),
        assets=AssetsRepository(db),
        notifications=NotificationsRepository(db),
        notification_settings=NotificationSettingsRepository(db),
        vat_settings=VatSettingsRepository(db),
        expense_reports=ExpenseReportsRepository(db),
        scope_models=ScopeModelsRepository(db),
        documents=DocumentsRepository(db),
        refresh_tokens=RefreshTokensRepository(db),
    )
