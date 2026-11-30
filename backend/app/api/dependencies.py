"""Lazy dependency providers for route handlers."""

from __future__ import annotations

from app.db.mongo import get_db
from app.repositories.audit_logs import AuditLogsRepository
from app.repositories.refresh_tokens import RefreshTokensRepository
from app.repositories.users import UsersRepository
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService


def get_auth_service() -> AuthService:
    """Build an AuthService bound to the current application's database."""
    db = get_db()
    return AuthService(
        users=UsersRepository(db),
        refresh_tokens=RefreshTokensRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
    )
