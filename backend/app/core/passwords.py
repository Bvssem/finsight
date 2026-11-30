"""Password hashing (argon2id) and NIST SP 800-63B aligned policy checks.

Policy (no arbitrary composition rules, per NIST SP 800-63B):
  * minimum length 12 (configurable), maximum 128
  * rejected when present in a small common-passwords deny-list
  * rejected when it contains the local part of the user's email
"""

from __future__ import annotations

import os
import secrets
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

PASSWORD_MIN_LENGTH = int(os.environ.get("PASSWORD_MIN_LENGTH", "12"))
PASSWORD_MAX_LENGTH = int(os.environ.get("PASSWORD_MAX_LENGTH", "128"))
MIN_EMAIL_LOCAL_PART_CHECK = 3


class WeakPasswordError(ValueError):
    """Raised when a password does not satisfy the password policy."""

    def __init__(self, reason_code: str, message: str) -> None:
        super().__init__(message)
        self.reason_code = reason_code


# Small deny-list of very common passwords (global + French). Full breached-password
# corpora are out of scope; this list satisfies the project's audit requirements.
COMMON_PASSWORDS: frozenset[str] = frozenset(
    {
        "123456",
        "password",
        "123456789",
        "12345678",
        "12345",
        "1234567",
        "1234567890",
        "qwerty",
        "azerty",
        "azerty123",
        "qwerty123",
        "qwertyuiop",
        "111111",
        "123123",
        "abc123",
        "password1",
        "password123",
        "password1234",
        "password12345",
        "iloveyou",
        "admin123",
        "administrator",
        "welcome",
        "welcome1",
        "welcome123",
        "monkey",
        "dragon",
        "letmein",
        "sunshine",
        "princess",
        "football",
        "baseball",
        "superman",
        "batman",
        "trustno1",
        "master",
        "master123",
        "shadow",
        "shadow123",
        "michael",
        "jennifer",
        "jordan",
        "hunter",
        "hunter123",
        "killer",
        "soccer",
        "harley",
        "ranger",
        "summer",
        "winter",
        "spring",
        "autumn",
        "secret",
        "secret123",
        "starwars",
        "whatever",
        "computer",
        "internet",
        "samsung",
        "google",
        "google123",
        "facebook",
        "facebook123",
        "twitch",
        "nintendo",
        "pokemon",
        "minecraft",
        "motdepasse",
        "motdepasse1",
        "motdepasse123",
        "azertyuiop",
        "soleil",
        "loulou",
        "doudou",
        "chouchou",
        "123soleil",
        "chocolat",
        "bonjour",
        "bonjour123",
        "merci123",
        "salut123",
    }
)


@lru_cache(maxsize=1)
def _hasher() -> PasswordHasher:
    """Argon2id hasher; parameters come from the environment with secure defaults.

    Defaults follow the OWASP password storage cheat sheet
    (m=64 MiB, t=3, p=4). Tests may lower them for speed.
    """
    return PasswordHasher(
        time_cost=int(os.environ.get("ARGON2_TIME_COST", "3")),
        memory_cost=int(os.environ.get("ARGON2_MEMORY_KIB", "65536")),
        parallelism=int(os.environ.get("ARGON2_PARALLELISM", "4")),
        hash_len=32,
        salt_len=16,
    )


def validate_password_strength(password: str, *, email: str | None = None) -> None:
    """Raise :class:`WeakPasswordError` when the password violates the policy."""
    if len(password) < PASSWORD_MIN_LENGTH:
        raise WeakPasswordError(
            "too_short",
            f"Password must be at least {PASSWORD_MIN_LENGTH} characters long.",
        )
    if len(password) > PASSWORD_MAX_LENGTH:
        raise WeakPasswordError(
            "too_long",
            f"Password must be at most {PASSWORD_MAX_LENGTH} characters long.",
        )
    if password.lower() in COMMON_PASSWORDS:
        raise WeakPasswordError(
            "too_common", "This password is too common. Choose a less predictable one."
        )
    if email:
        local_part = email.split("@", 1)[0].lower()
        if len(local_part) >= MIN_EMAIL_LOCAL_PART_CHECK and local_part in password.lower():
            raise WeakPasswordError(
                "contains_email", "Password must not contain your email address."
            )


def hash_password(password: str) -> str:
    """Hash a password with argon2id."""
    return _hasher().hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Constant-time verification; returns False for any mismatch/bad hash."""
    try:
        return _hasher().verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


_dummy_hash: str | None = None


def dummy_verify() -> None:
    """Burn roughly the same CPU time as a real verification.

    Used when the account does not exist so that response timing does not
    reveal whether an email is registered (account-enumeration mitigation).
    """
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = _hasher().hash(secrets.token_urlsafe(24))
    verify_password(_dummy_hash, secrets.token_urlsafe(16))
