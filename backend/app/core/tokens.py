"""JWT issuance helpers and refresh-token fingerprinting."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any

from bson import ObjectId
from flask import Request, current_app, request
from flask_jwt_extended import create_access_token, create_refresh_token, get_jti

from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.http import client_ip, client_user_agent


def utcnow() -> datetime:
    """Timezone-aware UTC now (all persisted timestamps are UTC)."""
    return datetime.now(UTC)


def hash_token(token: str) -> str:
    """SHA-256 fingerprint; refresh tokens are stored hashed, never in clear."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def bearer_token_from_request() -> str:
    """Extract the raw bearer token from the Authorization header."""
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise ApiError(401, ErrorCode.UNAUTHORIZED, "Missing bearer token.")
    token = header[len("Bearer ") :].strip()
    if not token:
        raise ApiError(401, ErrorCode.UNAUTHORIZED, "Missing bearer token.")
    return token


def issue_token_pair(
    user: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Create an access + refresh token pair for a user document.

    Returns:
        ``(response_payload, storage_metadata)`` where *response_payload* is
        what the API returns and *storage_metadata* describes the refresh
        token for hashed persistence (jti, expiry, family identifier).
    """
    identity = str(user["_id"])
    claims = {"role": user.get("role", "user")}
    access_token = create_access_token(identity=identity, additional_claims=claims)
    refresh_token = create_refresh_token(identity=identity, additional_claims=claims)

    refresh_jti = get_jti(refresh_token)
    refresh_ttl: timedelta = current_app.config["JWT_REFRESH_TOKEN_EXPIRES"]
    access_expires_in = int(current_app.config["JWT_ACCESS_TOKEN_EXPIRES"].total_seconds())

    response = {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "Bearer",
        "expires_in": access_expires_in,
    }
    metadata = {
        # Raw token present only in-process; only its hash is ever persisted.
        "refresh_token": refresh_token,
        "token_hash": hash_token(refresh_token),
        "jti": refresh_jti,
        "expires_at": utcnow() + refresh_ttl,
        "family_id": refresh_jti,  # first token of a session family
    }
    return response, metadata


def build_refresh_record(
    user_id: str | ObjectId, metadata: dict[str, Any], request: Request
) -> dict[str, Any]:
    """Build a refresh-token persistence record (hash only, never the token).

    Shared by the auth service (login/register/refresh) and the users service
    (password change re-issues the current session).
    """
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
