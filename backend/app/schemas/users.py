"""Users module schemas (self-profile management)."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class UserUpdate(BaseModel):
    """Payload for PATCH /users/me — profile fields only (email immutable)."""

    full_name: str = Field(min_length=1, max_length=100)

    @field_validator("full_name")
    @classmethod
    def _normalize_full_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("full_name must not be blank")
        return value


class PasswordChange(BaseModel):
    """Payload for PATCH /users/me/password.

    The new password is strength-checked in the service layer (NIST SP
    800-63B policy, shared with registration); only length is bounded here.
    """

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)
