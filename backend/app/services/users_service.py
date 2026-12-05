"""Users service: self-profile management.

Password changes follow the project's security-first rules: the current
password must be presented, the new one must satisfy the NIST SP 800-63B
policy, every OTHER session is revoked, and the current session receives a
fresh token pair (rotation) so the client stays logged in. Profile updates
and password changes are audit-logged (never the credentials themselves).
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from flask import Request

from app.constants import AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.passwords import (
    WeakPasswordError,
    hash_password,
    validate_password_strength,
    verify_password,
)
from app.core.tokens import build_refresh_record, issue_token_pair
from app.repositories.refresh_tokens import RefreshTokensRepository
from app.repositories.users import UsersRepository
from app.schemas.auth import user_public
from app.schemas.users import AccountDeletion, PasswordChange, UserUpdate
from app.services.audit_service import AuditService
from app.services.lifecycle_service import AccountLifecycleService


class UsersService:
    """Business logic for the authenticated user's own profile."""

    def __init__(
        self,
        users: UsersRepository,
        refresh_tokens: RefreshTokensRepository,
        audit: AuditService,
        lifecycle: AccountLifecycleService,
    ) -> None:
        self._users = users
        self._refresh_tokens = refresh_tokens
        self._audit = audit
        self._lifecycle = lifecycle

    # ------------------------------------------------------------------ profile

    def update_profile(
        self, *, user_id: ObjectId, data: UserUpdate, request: Request
    ) -> dict[str, Any]:
        user = self._users.find_by_id(user_id)
        if user is None:
            raise ApiError(401, ErrorCode.INVALID_TOKEN, "Invalid or revoked refresh token.")

        if data.full_name == user["full_name"]:
            return user_public(user)  # no-op keeps the version

        updated = self._users.update_full_name(user_id, data.full_name)
        if updated is None:
            raise ApiError(401, ErrorCode.INVALID_TOKEN, "Invalid or revoked refresh token.")
        self._audit.log(AuditAction.USER_UPDATE, user_id=user_id, request=request)
        return user_public(updated)

    # ------------------------------------------------------------------ password

    def change_password(
        self, *, user_id: ObjectId, data: PasswordChange, request: Request
    ) -> dict[str, Any]:
        user = self._users.find_by_id(user_id)
        if user is None:
            raise ApiError(401, ErrorCode.INVALID_TOKEN, "Invalid or revoked refresh token.")

        if not verify_password(user["password_hash"], data.current_password):
            raise ApiError(
                403,
                ErrorCode.CURRENT_PASSWORD_INVALID,
                "The current password is incorrect.",
            )

        try:
            validate_password_strength(data.new_password, email=user["email"])
        except WeakPasswordError as exc:
            raise ApiError(
                422,
                ErrorCode.WEAK_PASSWORD,
                "Password does not meet the security policy.",
                details={"reason": exc.reason_code},
            ) from exc

        if verify_password(user["password_hash"], data.new_password):
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                "The new password must be different from the current one.",
                details={"reason": "same_password"},
            )

        updated = self._users.update_password(user_id, hash_password(data.new_password))
        if updated is None:
            raise ApiError(401, ErrorCode.INVALID_TOKEN, "Invalid or revoked refresh token.")

        # Security: every refresh token (all sessions) is revoked, then the
        # current session receives a brand-new pair. Access tokens elsewhere
        # expire on their own within 15 minutes.
        revoked = self._refresh_tokens.revoke_all_for_user(user_id)
        pair, metadata = issue_token_pair(updated)
        self._refresh_tokens.create(build_refresh_record(user_id, metadata, request))

        self._audit.log(
            AuditAction.USER_PASSWORD_CHANGE,
            user_id=user_id,
            request=request,
            sessions_revoked=revoked,
        )
        return {"user": user_public(updated), **pair}

    # ------------------------------------------------------------- data export

    def export_data(self, *, user_id: ObjectId, request: Request) -> dict[str, Any]:
        """The user's complete data (see AccountLifecycleService)."""
        export = self._lifecycle.export_user_data(user_id)
        if not export:
            raise ApiError(401, ErrorCode.INVALID_TOKEN, "Invalid or revoked refresh token.")
        self._audit.log(
            AuditAction.DATA_EXPORT,
            user_id=user_id,
            request=request,
            exported_sections=len(export["counts"]),
            exported_documents=sum(export["counts"].values()),
        )
        return export

    # --------------------------------------------------------- account deletion

    def delete_account(
        self, *, user_id: ObjectId, data: AccountDeletion, request: Request
    ) -> dict[str, Any]:
        """Permanently delete the account and every owned document.

        The current password must be presented (same rule as the password
        change): a stolen access token must never be enough to destroy the
        account. The audit entry is written AFTER the cascade — audit_logs
        are kept, so the deletion itself remains provable (the entry carries
        the user id; the email is deliberately not retained).
        """
        user = self._users.find_by_id(user_id)
        if user is None:
            raise ApiError(401, ErrorCode.INVALID_TOKEN, "Invalid or revoked refresh token.")

        if not verify_password(user["password_hash"], data.current_password):
            raise ApiError(
                403,
                ErrorCode.CURRENT_PASSWORD_INVALID,
                "The current password is incorrect.",
            )

        counts = self._lifecycle.delete_user_data(user_id)
        self._audit.log(
            AuditAction.DATA_DELETION,
            user_id=user_id,
            request=request,
            # Key names avoid the audit sanitizer's sensitive markers
            # ("token", "password"): refresh-token removals are logged as
            # "sessions" so the counts survive sanitization.
            **{
                (f"deleted_{name}" if name != "refresh_tokens" else "deleted_sessions"): count
                for name, count in counts.items()
            },
        )
        return {"deleted": True, "user_id": str(user_id), "counts": counts}
