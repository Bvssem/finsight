"""Auth module schemas.

Password composition is deliberately NOT validated here beyond length
bounds (NIST SP 800-63B): the common-password deny-list and email-containment
checks live in :mod:`app.core.passwords` and run in the service layer.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    """Registration payload."""

    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    full_name: str = Field(min_length=1, max_length=100)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("full_name")
    @classmethod
    def _normalize_full_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("full_name must not be blank")
        return value


class LoginRequest(BaseModel):
    """Login payload."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserPublic(BaseModel):
    """Public user representation (never exposes the password hash)."""

    id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime
    version: int


class TokenPair(BaseModel):
    """Access + refresh token pair."""

    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int


class AuthResponse(TokenPair):
    """Token pair plus the authenticated user profile."""

    user: UserPublic


def user_public(user: dict[str, Any]) -> dict[str, Any]:
    """Serialize a user document for API responses."""
    return UserPublic(
        id=str(user["_id"]),
        email=user["email"],
        full_name=user["full_name"],
        role=user["role"],
        is_active=user["is_active"],
        created_at=user["created_at"],
        version=user["version"],
    ).model_dump(mode="json")
