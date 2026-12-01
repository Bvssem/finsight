"""Authentication service: registration, login, refresh rotation, logout.

Security features implemented here:
  * argon2id password hashing with NIST SP 800-63B policy
  * timing-equalized login for unknown accounts (enumeration mitigation)
  * progressive lockout after repeated failures (15 min, doubling, cap 24 h)
  * refresh token rotation with hashed storage and a server-side revocation list
  * reuse detection: replaying a revoked refresh token revokes ALL user sessions
  * audit trail for every security-relevant event
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from bson import ObjectId
from flask import Request, current_app
from flask_jwt_extended import get_jwt_identity

from app.constants import AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.http import client_ip, client_user_agent
from app.core.passwords import (
    WeakPasswordError,
    dummy_verify,
    hash_password,
    validate_password_strength,
    verify_password,
)
from app.core.tokens import bearer_token_from_request, hash_token, issue_token_pair, utcnow
from app.repositories.categories import CategoriesRepository
from app.repositories.refresh_tokens import RefreshTokensRepository
from app.repositories.users import UsersRepository
from app.schemas.auth import user_public
from app.services.audit_service import AuditService
from app.services.categories_service import seed_default_categories


class AuthService:
    """Business logic for the auth module."""

    def __init__(
        self,
        users: UsersRepository,
        refresh_tokens: RefreshTokensRepository,
        audit: AuditService,
        categories: CategoriesRepository | None = None,
    ) -> None:
        self._users = users
        self._refresh_tokens = refresh_tokens
        self._audit = audit
        self._categories = categories

    # ------------------------------------------------------------------ register

    def register(
        self, *, email: str, password: str, full_name: str, request: Request
    ) -> dict[str, Any]:
        """Create a user account (role is always "user")."""
        try:
            validate_password_strength(password, email=email)
        except WeakPasswordError as exc:
            raise ApiError(
                422,
                ErrorCode.WEAK_PASSWORD,
                "Password does not meet the security policy.",
                details={"reason": exc.reason_code},
            ) from exc

        if self._users.email_exists(email):
            raise ApiError(409, ErrorCode.EMAIL_TAKEN, "An account already exists for this email.")

        now = utcnow()
        document = {
            "email": email,
            "password_hash": hash_password(password),
            "full_name": full_name,
            "role": "user",
            "is_active": True,
            "failed_login_attempts": 0,
            "locked_until": None,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        user = self._users.insert(document)
        self._audit.log(AuditAction.REGISTER, user_id=user["_id"], request=request)
        # Seed the default French categories so a new account is immediately
        # usable (best effort: registration must not fail on a seeding error).
        if self._categories is not None:
            try:
                seed_default_categories(self._categories, user["_id"])
            except Exception:
                current_app.logger.warning("Failed to seed default categories", exc_info=True)
        return {"user": user_public(user), **self._issue_session(user, request)}

    # ------------------------------------------------------------------ login

    def login(self, *, email: str, password: str, request: Request) -> dict[str, Any]:
        """Authenticate a user and issue a token pair."""
        user = self._users.find_by_email(email)
        if user is None:
            dummy_verify()  # equalize response timing with the "wrong password" path
            self._audit.log(AuditAction.LOGIN_FAILURE, request=request, reason="unknown_user")
            raise ApiError(401, ErrorCode.INVALID_CREDENTIALS, "Invalid email or password.")

        locked_until = user.get("locked_until")
        if locked_until is not None and locked_until > utcnow():
            self._audit.log(
                AuditAction.LOGIN_LOCKED,
                user_id=user["_id"],
                request=request,
                attempts=user.get("failed_login_attempts", 0),
            )
            raise ApiError(
                429,
                ErrorCode.ACCOUNT_LOCKED,
                "Account temporarily locked after repeated failed login attempts.",
            )

        if not verify_password(user["password_hash"], password):
            self._register_failed_attempt(user, request)
            raise ApiError(401, ErrorCode.INVALID_CREDENTIALS, "Invalid email or password.")

        if not user.get("is_active", True):
            # Only reachable with a correct password: no account enumeration.
            self._audit.log(
                AuditAction.LOGIN_FAILURE,
                user_id=user["_id"],
                request=request,
                reason="account_disabled",
            )
            raise ApiError(403, ErrorCode.ACCOUNT_DISABLED, "This account has been disabled.")

        self._users.reset_login_failures(user["_id"])
        self._audit.log(AuditAction.LOGIN_SUCCESS, user_id=user["_id"], request=request)
        return {"user": user_public(user), **self._issue_session(user, request)}

    def _register_failed_attempt(self, user: dict[str, Any], request: Request) -> None:
        """Increment failures; from LOGIN_MAX_FAILURES on, lock progressively."""
        max_failures: int = current_app.config["LOGIN_MAX_FAILURES"]
        base_minutes: int = current_app.config["LOGIN_LOCKOUT_BASE_MINUTES"]
        cap_minutes: int = current_app.config["LOGIN_LOCKOUT_MAX_MINUTES"]

        attempts = int(user.get("failed_login_attempts", 0)) + 1
        locked_until = None
        if attempts >= max_failures:
            # 15, 30, 60, 120 ... minutes, capped at 24 h.
            minutes = min(base_minutes * (2 ** (attempts - max_failures)), cap_minutes)
            locked_until = utcnow() + timedelta(minutes=minutes)

        self._users.record_failed_login(user["_id"], attempts, locked_until)
        self._audit.log(
            AuditAction.LOGIN_FAILURE,
            user_id=user["_id"],
            request=request,
            reason="credentials_mismatch",
            attempts=attempts,
            locked=locked_until is not None,
        )

    # ------------------------------------------------------------------ refresh

    def refresh(self, *, refresh_token: str, request: Request) -> dict[str, Any]:
        """Rotate a refresh token (single use).

        Replaying a revoked refresh token is treated as token theft: every
        active session of the user is revoked immediately.
        """
        user_id = ObjectId(get_jwt_identity())
        record = self._refresh_tokens.find_by_hash(hash_token(refresh_token))

        if record is None or record.get("revoked", False):
            self._refresh_tokens.revoke_all_for_user(user_id)
            self._audit.log(AuditAction.REFRESH_REUSE, user_id=user_id, request=request)
            raise ApiError(401, ErrorCode.INVALID_TOKEN, "Invalid or revoked refresh token.")

        user = self._users.find_by_id(user_id)
        if user is None or not user.get("is_active", True):
            raise ApiError(401, ErrorCode.INVALID_TOKEN, "Invalid or revoked refresh token.")

        pair, metadata = issue_token_pair(user)
        new_record = self._new_refresh_record(user_id, metadata, request)
        new_record["family_id"] = record["family_id"]
        self._refresh_tokens.rotate(record["token_hash"], new_record)

        return {"user": user_public(user), **pair}

    # ------------------------------------------------------------------ logout

    def logout(self, *, request: Request) -> None:
        """Revoke the presented refresh token (access tokens expire within 15 min)."""
        user_id = ObjectId(get_jwt_identity())
        raw_token = bearer_token_from_request()
        self._refresh_tokens.revoke(hash_token(raw_token))
        self._audit.log(AuditAction.LOGOUT, user_id=user_id, request=request)

    def logout_all(self, *, request: Request) -> int:
        """Revoke every active refresh token of the current user."""
        user_id = ObjectId(get_jwt_identity())
        revoked = self._refresh_tokens.revoke_all_for_user(user_id)
        self._audit.log(AuditAction.LOGOUT_ALL, user_id=user_id, request=request)
        return revoked

    # ------------------------------------------------------------------ profile

    def get_profile(self, *, user_id: ObjectId) -> dict[str, Any]:
        """Return the public profile of the authenticated user."""
        user = self._users.find_by_id(user_id)
        if user is None:
            raise ApiError(401, ErrorCode.INVALID_TOKEN, "Invalid or revoked refresh token.")
        return user_public(user)

    # ------------------------------------------------------------------ helpers

    def _issue_session(self, user: dict[str, Any], request: Request) -> dict[str, Any]:
        """Create the token pair and persist the hashed refresh token."""
        pair, metadata = issue_token_pair(user)
        record = self._new_refresh_record(user["_id"], metadata, request)
        self._refresh_tokens.create(record)
        return pair

    def _new_refresh_record(
        self, user_id: ObjectId, metadata: dict[str, Any], request: Request
    ) -> dict[str, Any]:
        """Build a refresh-token persistence record (hash only, never the token)."""
        return {
            "token_hash": metadata["token_hash"],
            "user_id": user_id,
            "jti": metadata["jti"],
            "family_id": metadata["family_id"],
            "expires_at": metadata["expires_at"],
            "created_at": utcnow(),
            "revoked": False,
            "revoked_at": None,
            "replaced_by": None,
            "ip": client_ip(request),
            "user_agent": client_user_agent(request),
        }
