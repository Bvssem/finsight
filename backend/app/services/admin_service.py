"""Admin console service (Sprint 8).

Aggregated platform statistics, user administration (role, enable/disable)
and a read-only audit log view. Every mutation is audit-logged with the
acting admin's id — including the refused self-modifications.

Guard rails:

* an admin can never change **their own** role (lock-out prevention);
* an admin can never disable **themselves** (same reason);
* disabling a user revokes every refresh token of that user immediately —
  existing access tokens die within their 15-minute TTL.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from bson import ObjectId
from flask import Request

from app.constants import AuditAction, ErrorCode, Roles
from app.core.errors import ApiError
from app.core.tokens import utcnow
from app.repositories.assets import AssetsRepository
from app.repositories.audit_logs import AuditLogsRepository
from app.repositories.budgets import BudgetsRepository
from app.repositories.imports import ImportsRepository
from app.repositories.journal_entries import JournalEntriesRepository
from app.repositories.refresh_tokens import RefreshTokensRepository
from app.repositories.transactions import TransactionsRepository
from app.repositories.users import UsersRepository
from app.schemas.auth import user_public
from app.services.audit_service import AuditService
from app.services.lifecycle_service import AccountLifecycleService


class AdminService:
    """Business logic for the admin console."""

    def __init__(
        self,
        users: UsersRepository,
        transactions: TransactionsRepository,
        budgets: BudgetsRepository,
        imports: ImportsRepository,
        journal_entries: JournalEntriesRepository,
        assets: AssetsRepository,
        audit_logs: AuditLogsRepository,
        refresh_tokens: RefreshTokensRepository,
        lifecycle: AccountLifecycleService,
        audit: AuditService,
    ) -> None:
        self._users = users
        self._transactions = transactions
        self._budgets = budgets
        self._imports = imports
        self._journal_entries = journal_entries
        self._assets = assets
        self._audit_logs = audit_logs
        self._refresh_tokens = refresh_tokens
        self._lifecycle = lifecycle
        self._audit = audit

    # ------------------------------------------------------------------ stats

    def stats(self) -> dict[str, Any]:
        """Platform-wide counters for the admin dashboard."""
        return {
            "users": {
                "total": self._users.count_all(),
                "active": self._users.count_active(),
                "admins": self._users.count_admins(),
                "new_last_30_days": self._users.count_new_since(utcnow() - timedelta(days=30)),
            },
            "transactions": self._transactions.count_all(),
            "budgets": self._budgets.count_all(),
            "imports": self._imports.count_all(),
            "journal_entries": self._journal_entries.count_all(),
            "assets": self._assets.count_all(),
            "audit_entries": self._audit_logs.count_all(),
        }

    # ------------------------------------------------------------------ users

    def users(self, *, page: int, page_size: int, q: str | None = None) -> dict[str, Any]:
        """Users with their transaction counts (one aggregation, no N+1)."""
        documents, total = self._users.list_users(page=page, page_size=page_size, q=q)
        counts = self._transactions.count_by_user()
        return {
            "items": [
                {**user_public(document), "transaction_count": counts.get(str(document["_id"]), 0)}
                for document in documents
            ],
            "page": page,
            "page_size": page_size,
            "total": total,
        }

    def set_role(
        self, *, admin_id: ObjectId, target_user_id: ObjectId, role: str, request: Request
    ) -> dict[str, Any]:
        """Promote or demote one user (never yourself)."""
        if target_user_id == admin_id:
            raise ApiError(
                409,
                ErrorCode.SELF_MODIFICATION_FORBIDDEN,
                "Admins cannot change their own role.",
            )
        if role not in (Roles.USER, Roles.ADMIN):
            raise ApiError(422, ErrorCode.VALIDATION_ERROR, "role must be user or admin.")

        updated = self._users.set_role(target_user_id, role)
        if updated is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "User not found.")
        self._audit.log(
            AuditAction.ROLE_CHANGE,
            user_id=admin_id,
            request=request,
            target_user_id=str(target_user_id),
            new_role=role,
        )
        return user_public(updated)

    def set_active(
        self, *, admin_id: ObjectId, target_user_id: ObjectId, is_active: bool, request: Request
    ) -> dict[str, Any]:
        """Disable (revoking all sessions) or re-enable one user."""
        if target_user_id == admin_id:
            raise ApiError(
                409,
                ErrorCode.SELF_MODIFICATION_FORBIDDEN,
                "Admins cannot disable or enable their own account.",
            )

        updated = self._users.set_active(target_user_id, is_active)
        if updated is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "User not found.")

        if not is_active:
            self._refresh_tokens.revoke_all_for_user(target_user_id)

        self._audit.log(
            AuditAction.USER_DISABLED if not is_active else AuditAction.USER_ENABLED,
            user_id=admin_id,
            request=request,
            target_user_id=str(target_user_id),
        )
        return user_public(updated)

    def delete_user(
        self, *, admin_id: ObjectId, target_user_id: ObjectId, request: Request
    ) -> dict[str, Any]:
        """Permanently delete another user and all their data.

        Same cascade as the self-service deletion (shared implementation:
        ``AccountLifecycleService``). Deleting **yourself** is refused — an
        admin must not be able to lock the platform out by accident; use the
        self-service route for that. The refresh-token removals are reported
        under the sanitizer-safe key ``deleted_sessions``.
        """
        if target_user_id == admin_id:
            raise ApiError(
                409,
                ErrorCode.SELF_MODIFICATION_FORBIDDEN,
                "Admins cannot delete their own account from the console.",
            )

        target = self._users.find_by_id(target_user_id)
        if target is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "User not found.")

        counts = self._lifecycle.delete_user_data(target_user_id)
        self._audit.log(
            AuditAction.USER_DELETED,
            user_id=admin_id,
            request=request,
            target_user_id=str(target_user_id),
            **{
                (f"deleted_{name}" if name != "refresh_tokens" else "deleted_sessions"): count
                for name, count in counts.items()
            },
        )
        return {"deleted": True, "user_id": str(target_user_id), "counts": counts}

    # ------------------------------------------------------------------ audit

    def audit_logs(
        self,
        *,
        page: int,
        page_size: int,
        action: str | None = None,
        user_id: ObjectId | None = None,
    ) -> dict[str, Any]:
        """Read-only, paginated audit trail (newest first)."""
        entries, total = self._audit_logs.list(
            page=page, page_size=page_size, action=action, user_id=user_id
        )
        return {
            "items": [
                {
                    "id": str(entry["_id"]),
                    "action": entry["action"],
                    "user_id": str(entry["user_id"]) if entry.get("user_id") else None,
                    "ip": entry.get("ip"),
                    "ts": entry["ts"],
                    "details": entry.get("details") or {},
                }
                for entry in entries
            ],
            "page": page,
            "page_size": page_size,
            "total": total,
        }
