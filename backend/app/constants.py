"""Shared constants and enumerations for the FinSight API."""

from __future__ import annotations

import os
from enum import StrEnum


class Roles(StrEnum):
    """User roles. Regular registration always creates USER accounts."""

    USER = "user"
    ADMIN = "admin"


class AuditAction(StrEnum):
    """Audit log action identifiers.

    Audit entries must never contain credentials or tokens, only these
    identifiers plus contextual metadata (IP, user agent, reason codes).
    """

    REGISTER = "auth.register"
    LOGIN_SUCCESS = "auth.login.success"
    LOGIN_FAILURE = "auth.login.failure"
    LOGIN_LOCKED = "auth.login.locked"
    LOGOUT = "auth.logout"
    LOGOUT_ALL = "auth.logout_all"
    REFRESH_REUSE = "security.refresh_token_reuse"
    CATEGORY_CREATE = "category.create"
    CATEGORY_UPDATE = "category.update"
    CATEGORY_DELETE = "category.delete"
    TRANSACTION_CREATE = "transaction.create"
    TRANSACTION_UPDATE = "transaction.update"
    TRANSACTION_DELETE = "transaction.delete"
    BUDGET_CREATE = "budget.create"
    BUDGET_UPDATE = "budget.update"
    BUDGET_DELETE = "budget.delete"
    ROLE_CHANGE = "admin.role_change"
    USER_DISABLED = "admin.user_disabled"
    USER_ENABLED = "admin.user_enabled"
    USER_DELETED = "admin.user_deleted"
    DATA_EXPORT = "data.export"
    DATA_DELETION = "data.deletion"


class ErrorCode:
    """Machine-readable error codes returned in the ``error.code`` field.

    Clients (mobile app) map these codes to localized French messages.
    """

    BAD_REQUEST = "bad_request"
    BAD_JSON = "bad_json"
    UNAUTHORIZED = "unauthorized"
    TOKEN_EXPIRED = "token_expired"
    INVALID_TOKEN = "invalid_token"
    FRESH_TOKEN_REQUIRED = "fresh_token_required"
    INVALID_CREDENTIALS = "invalid_credentials"
    ACCOUNT_LOCKED = "account_locked"
    ACCOUNT_DISABLED = "account_disabled"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    CONFLICT = "conflict"
    EMAIL_TAKEN = "email_taken"
    WEAK_PASSWORD = "weak_password"
    VALIDATION_ERROR = "validation_error"
    PAYLOAD_TOO_LARGE = "payload_too_large"
    UNSUPPORTED_MEDIA_TYPE = "unsupported_media_type"
    RATE_LIMITED = "rate_limited"
    INTERNAL_ERROR = "internal_error"
    # Transactions & categories (Sprint 2)
    INVALID_ID = "invalid_id"
    CATEGORY_NAME_TAKEN = "category_name_taken"
    CATEGORY_IN_USE = "category_in_use"
    CATEGORY_NOT_FOUND = "category_not_found"
    CATEGORY_KIND_MISMATCH = "category_kind_mismatch"
    # Budgets (Sprint 4)
    BUDGET_EXISTS = "budget_exists"


#: Budget month window (relative to the current UTC month): how far in the
#: past / in the future a "YYYY-MM" budget may be created or queried.
BUDGET_MONTHS_PAST = 24
BUDGET_MONTHS_FUTURE = 12


# Per-endpoint rate limits (Flask-Limiter syntax, keyed on client IP).
# Read from the environment so tests and deployments can tune them.
AUTH_RATE_LIMITS: dict[str, str] = {
    "login": os.environ.get("RATELIMIT_AUTH_LOGIN", "10 per minute"),
    "register": os.environ.get("RATELIMIT_AUTH_REGISTER", "10 per hour"),
    "refresh": os.environ.get("RATELIMIT_AUTH_REFRESH", "30 per minute"),
}

# Default categories seeded for every new account (French UI labels).
# (name, kind, color) — names are unique per user and kind.
DEFAULT_CATEGORIES: tuple[tuple[str, str, str], ...] = (
    ("Alimentation", "expense", "#F59E0B"),
    ("Logement", "expense", "#8B5CF6"),
    ("Transport", "expense", "#0EA5E9"),
    ("Loisirs", "expense", "#EC4899"),
    ("Santé", "expense", "#10B981"),
    ("Autres", "expense", "#64748B"),
    ("Salaire", "income", "#059669"),
    ("Autres revenus", "income", "#22C55E"),
)

# Fallback colors when a category is created without one.
DEFAULT_CATEGORY_COLORS: dict[str, str] = {
    "expense": "#2563EB",
    "income": "#059669",
}
