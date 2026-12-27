"""Application configuration.

Every setting is sourced from environment variables (12-factor style).
Secrets are never hard-coded: the application refuses to start without a
JWT secret of at least 32 characters (see ``BaseConfig.validate``).
A ``.env`` file is supported for local development only (never in production);
see ``.env.example`` at the repository root.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from datetime import timedelta
from typing import Any

MIN_JWT_SECRET_LENGTH = 32


def _env_str(name: str, default: str = "") -> str:
    """Read a string setting; empty/absent falls back to the default."""
    value = os.environ.get(name)
    return default if value is None or value == "" else value


def _env_bool(name: str, default: bool = False) -> bool:
    """Read a boolean setting ('1', 'true', 'yes', 'on' are truthy)."""
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    """Read an integer setting; raise a clear error on malformed values."""
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(f"Environment variable {name} must be an integer, got: {raw!r}") from exc


def _env_list(name: str, default: str) -> list[str]:
    """Read a comma-separated list setting."""
    raw = os.environ.get(name)
    if raw is None or raw == "":
        raw = default
    return [item.strip() for item in raw.split(",") if item.strip()]


class BaseConfig:
    """Settings shared by all environments.

    Instances read the environment at construction time, which allows the
    application factory to load a local ``.env`` first (development only).
    """

    def __init__(self) -> None:
        # Application
        self.APP_ENV = "base"
        self.DEBUG = False
        self.TESTING = False
        self.JSON_SORT_KEYS = False
        # Upper bound for ANY request body: JSON stays well under this, while
        # multipart uploads (CSV/Excel imports, receipt documents) may use the
        # full budget. Per-feature limits are enforced in the services.
        self.MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MiB

        # Database
        self.MONGO_URI = _env_str("MONGO_URI", "mongodb://localhost:27017")
        self.MONGO_DB_NAME = _env_str("MONGO_DB_NAME", "finsight")

        # JWT / sessions
        self.JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "")
        self.JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=15)
        self.JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=7)
        self.PASSWORD_MIN_LENGTH = _env_int("PASSWORD_MIN_LENGTH", 12)
        self.PASSWORD_MAX_LENGTH = _env_int("PASSWORD_MAX_LENGTH", 128)

        # Progressive lockout (auth hardening)
        self.LOGIN_MAX_FAILURES = _env_int("LOGIN_MAX_FAILURES", 5)
        self.LOGIN_LOCKOUT_BASE_MINUTES = _env_int("LOGIN_LOCKOUT_BASE_MINUTES", 15)
        self.LOGIN_LOCKOUT_MAX_MINUTES = _env_int("LOGIN_LOCKOUT_MAX_MINUTES", 24 * 60)

        # Proxy / transport security
        self.TRUST_PROXY = _env_bool("TRUST_PROXY", False)
        self.FORCE_HTTPS = _env_bool("FORCE_HTTPS", False)

        # CORS allow-list (never '*')
        self.CORS_ORIGINS = _env_list("CORS_ORIGINS", "http://localhost:8081")

        # Rate limiting (Flask-Limiter reads RATELIMIT_* app config keys).
        # NOTE: RATELIMIT_DEFAULT must be a single string (Flask-Limiter 4.x
        # does not accept a list here).
        self.RATELIMIT_ENABLED = _env_bool("RATELIMIT_ENABLED", True)
        self.RATELIMIT_STORAGE_URI = _env_str("RATELIMIT_STORAGE_URI", "memory://")
        self.RATELIMIT_DEFAULT = _env_str("RATELIMIT_DEFAULT", "300 per hour")
        self.RATELIMIT_HEADERS_ENABLED = True

        # API documentation (Swagger UI) — disabled in production by default
        self.ENABLE_SWAGGER = _env_bool("ENABLE_SWAGGER", False)

        # Audit log retention (used by a periodic cleanup task; informational here)
        self.AUDIT_RETENTION_DAYS = _env_int("AUDIT_RETENTION_DAYS", 365)

        # Transactions list pagination
        self.TRANSACTIONS_DEFAULT_PAGE_SIZE = _env_int("TRANSACTIONS_DEFAULT_PAGE_SIZE", 20)
        self.TRANSACTIONS_MAX_PAGE_SIZE = _env_int("TRANSACTIONS_MAX_PAGE_SIZE", 100)

        # Statistics: dashboard window (months, matching StatsQuery bounds)
        self.STATS_MAX_MONTHS = _env_int("STATS_MAX_MONTHS", 12)

        # CSV/Excel imports (Sprint 5)
        self.IMPORT_MAX_FILE_BYTES = _env_int("IMPORT_MAX_FILE_BYTES", 2 * 1024 * 1024)  # 2 MiB
        self.IMPORT_MAX_ROWS = _env_int("IMPORT_MAX_ROWS", 500)

        # GridFS documents (receipts etc., Sprint 5)
        self.DOCUMENT_MAX_FILE_BYTES = _env_int("DOCUMENT_MAX_FILE_BYTES", 10 * 1024 * 1024)
        self.DOCUMENT_ALLOWED_TYPES = _env_list(
            "DOCUMENT_ALLOWED_TYPES", "image/jpeg,image/png,application/pdf"
        )

        # Documents list pagination (Task 11: search + filters + pagination)
        self.DOCUMENTS_DEFAULT_PAGE_SIZE = _env_int("DOCUMENTS_DEFAULT_PAGE_SIZE", 20)
        self.DOCUMENTS_MAX_PAGE_SIZE = _env_int("DOCUMENTS_MAX_PAGE_SIZE", 100)

        # Bank sandbox sync (Sprint 5): months of history a sync fetches.
        self.BANK_SYNC_MONTHS = _env_int("BANK_SYNC_MONTHS", 3)

        # Receipt OCR (Sprint 6): Tesseract language (falls back to eng when
        # the traineddata file is missing) and the matching tolerance, i.e.
        # how many days around the receipt date a candidate transaction may
        # sit to be suggested as a match.
        self.OCR_LANGUAGE = _env_str("OCR_LANGUAGE", "fra")
        self.OCR_MATCH_DAYS = _env_int("OCR_MATCH_DAYS", 3)

        # Accounting (Sprint 7): line count bounds of a journal entry.
        self.JOURNAL_MIN_LINES = _env_int("JOURNAL_MIN_LINES", 2)
        self.JOURNAL_MAX_LINES = _env_int("JOURNAL_MAX_LINES", 8)

    def validate(self) -> None:
        """Refuse to start when security-critical settings are missing or weak."""
        secret = self.JWT_SECRET_KEY
        if not secret:
            raise RuntimeError(
                "JWT_SECRET_KEY is missing. Set it via an environment variable "
                "(generate one with: openssl rand -hex 32). Refusing to start."
            )
        if len(secret) < MIN_JWT_SECRET_LENGTH:
            raise RuntimeError(
                f"JWT_SECRET_KEY must be at least {MIN_JWT_SECRET_LENGTH} characters long. "
                "Refusing to start."
            )
        if not self.MONGO_URI:
            raise RuntimeError("MONGO_URI is missing. Refusing to start.")


class DevelopmentConfig(BaseConfig):
    """Local development: debug on, Swagger UI on, HTTP allowed."""

    def __init__(self) -> None:
        super().__init__()
        self.APP_ENV = "development"
        self.DEBUG = True
        self.ENABLE_SWAGGER = True


class TestingConfig(BaseConfig):
    """Test runs: rate limiting and Swagger disabled by default."""

    __test__ = False  # not a pytest test class (silences collection warning)

    def __init__(self) -> None:
        super().__init__()
        self.APP_ENV = "testing"
        self.TESTING = True
        self.RATELIMIT_ENABLED = _env_bool("RATELIMIT_ENABLED", False)
        self.ENABLE_SWAGGER = False
        self.MONGO_DB_NAME = _env_str("MONGO_DB_NAME", "finsight_test")


class ProductionConfig(BaseConfig):
    """Production: debug off, Swagger off, HTTPS enforced."""

    def __init__(self) -> None:
        super().__init__()
        self.APP_ENV = "production"
        self.DEBUG = False
        self.TESTING = False
        self.ENABLE_SWAGGER = False
        self.FORCE_HTTPS = True


CONFIG_CLASSES: dict[str, type[BaseConfig]] = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def load_config(config: str | Mapping[str, Any] | BaseConfig | None = None) -> BaseConfig:
    """Resolve the configuration object for the application factory.

    Accepts:
      * ``None``            -> use APP_ENV environment variable (default: development)
      * ``str``             -> environment name ("development" | "testing" | "production")
      * ``BaseConfig``      -> use the instance as-is (tests)
      * ``Mapping[str, Any]``-> development config overridden by the mapping (tests)
    """
    if config is None:
        env = os.environ.get("APP_ENV", "development")
        config = env
    if isinstance(config, BaseConfig):
        return config
    if isinstance(config, str):
        cls = CONFIG_CLASSES.get(config)
        if cls is None:
            raise RuntimeError(
                f"Unknown APP_ENV {config!r}; expected one of {sorted(CONFIG_CLASSES)}"
            )
        return cls()
    if isinstance(config, Mapping):
        merged = DevelopmentConfig()
        for key, value in config.items():
            setattr(merged, key.upper(), value)
        return merged
    raise TypeError(f"Unsupported config type: {type(config)!r}")
