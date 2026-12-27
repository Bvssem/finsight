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
    USER_UPDATE = "user.update"
    USER_PASSWORD_CHANGE = "user.password_change"
    ENTITY_CREATE = "entity.create"
    ENTITY_UPDATE = "entity.update"
    ENTITY_DELETE = "entity.delete"
    ACCOUNT_CREATE = "account.create"
    ACCOUNT_UPDATE = "account.update"
    ACCOUNT_DELETE = "account.delete"
    # Imports / bank sync / documents (Sprint 5)
    IMPORT_CREATE = "import.create"
    IMPORT_ROLLBACK = "import.rollback"
    IMPORT_ANALYZE = "import.analyze"  # Phase 1: dry-run duplicate analysis
    BANK_LINK = "bank.link"
    BANK_UNLINK = "bank.unlink"
    BANK_SYNC = "bank.sync"
    DOCUMENT_UPLOAD = "document.upload"
    DOCUMENT_DELETE = "document.delete"
    # Document tags / retention (Task 11)
    DOCUMENT_TAG_ADD = "document.tag_add"
    DOCUMENT_TAG_REMOVE = "document.tag_remove"
    DOCUMENT_RETENTION_UPDATE = "document.retention_update"
    # Receipt OCR / reports (Sprint 6)
    DOCUMENT_SCAN = "document.scan"
    DOCUMENT_ATTACH = "document.attach"
    REPORT_EXPORT = "report.export"
    # OCR improvements (Phase 3)
    RECEIPT_DRAFT_CREATE = "receipt.draft.create"
    RECEIPT_DRAFT_CONFIRM = "receipt.draft.confirm"
    RECEIPT_DRAFT_DISCARD = "receipt.draft.discard"
    # Accounting (Sprint 7)
    JOURNAL_CREATE = "journal.create"
    JOURNAL_REVERSE = "journal.reverse"  # Phase 6: extourne (reversing entry)
    ASSET_CREATE = "asset.create"
    ASSET_DELETE = "asset.delete"
    ACCOUNTING_EXPORT = "accounting.export"
    VAT_RATES_UPDATE = "vat_rates.update"  # Phase 6: configurable rates
    # Offline sync (Sprint 8)
    SYNC_PUSH = "sync.push"
    ROLE_CHANGE = "admin.role_change"
    USER_DISABLED = "admin.user_disabled"
    USER_ENABLED = "admin.user_enabled"
    USER_DELETED = "admin.user_deleted"
    DATA_EXPORT = "data.export"
    DATA_DELETION = "data.deletion"
    # ML insights (Phase 4)
    ML_AUTO_LABEL = "ml.auto_label"
    # Expense reports / notes de frais (Phase 7)
    EXPENSE_REPORT_CREATE = "expense_report.create"
    EXPENSE_REPORT_UPDATE = "expense_report.update"
    EXPENSE_REPORT_DELETE = "expense_report.delete"
    EXPENSE_REPORT_SUBMIT = "expense_report.submit"
    EXPENSE_REPORT_APPROVE = "expense_report.approve"
    EXPENSE_REPORT_REJECT = "expense_report.reject"
    EXPENSE_REPORT_EXPORT = "expense_report.export"

    # Scope classification (task 9)
    ML_SCOPE_RETRAIN = "ml.scope_retrain"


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
    # Users / entities / accounts (Sprint 2 extension)
    CURRENT_PASSWORD_INVALID = "current_password_invalid"
    ENTITY_NAME_TAKEN = "entity_name_taken"
    ENTITY_IN_USE = "entity_in_use"
    ENTITY_NOT_FOUND = "entity_not_found"
    ACCOUNT_NAME_TAKEN = "account_name_taken"
    ACCOUNT_IN_USE = "account_in_use"
    ACCOUNT_NOT_FOUND = "account_not_found"
    ACCOUNT_ARCHIVED = "account_archived"
    # Imports / bank sync / documents (Sprint 5)
    IMPORT_INVALID_FILE = "import_invalid_file"
    IMPORT_FILE_TOO_LARGE = "import_file_too_large"
    IMPORT_EMPTY = "import_empty"
    IMPORT_TOO_MANY_ROWS = "import_too_many_rows"
    IMPORT_ROW_ERRORS = "import_row_errors"
    IMPORT_NOT_ROLLABLE = "import_not_rollable"
    IMPORT_ALREADY_ROLLED_BACK = "import_already_rolled_back"
    BANK_PROVIDER_UNKNOWN = "bank_provider_unknown"
    BANK_LINK_EXISTS = "bank_link_exists"
    BANK_SYNC_EMPTY = "bank_sync_empty"
    DOCUMENT_INVALID_TYPE = "document_invalid_type"
    DOCUMENT_TOO_LARGE = "document_too_large"
    DOCUMENT_TAG_LIMIT = "document_tag_limit"  # Task 11: tags per document cap
    DOCUMENT_TAG_NOT_FOUND = "document_tag_not_found"  # Task 11: absent tag
    # Receipt OCR / reports (Sprint 6)
    OCR_UNAVAILABLE = "ocr_unavailable"
    OCR_UNSUPPORTED_TYPE = "ocr_unsupported_type"
    # OCR improvements (Phase 3)
    RECEIPT_DRAFT_NO_SCAN = "receipt_draft_no_scan"
    RECEIPT_DRAFT_NO_AMOUNT = "receipt_draft_no_amount"
    RECEIPT_DRAFT_EXISTS = "receipt_draft_exists"
    RECEIPT_DRAFT_NOT_FOUND = "receipt_draft_not_found"
    DOCUMENT_ALREADY_LINKED = "document_already_linked"
    # Accounting (Sprint 7)
    LEDGER_ACCOUNT_NOT_FOUND = "ledger_account_not_found"
    JOURNAL_LINES = "journal_lines"
    JOURNAL_UNBALANCED = "journal_unbalanced"
    JOURNAL_LINE_ONE_SIDE = "journal_line_one_side"
    JOURNAL_ALREADY_REVERSED = "journal_already_reversed"  # Phase 6
    JOURNAL_IS_REVERSAL = "journal_is_reversal"  # Phase 6
    VAT_RATES_INVALID = "vat_rates_invalid"  # Phase 6: configurable rates
    VAT_RATE_INVALID = "vat_rate_invalid"
    VAT_AMOUNT_REQUIRED = "vat_amount_required"
    ASSET_NAME_TAKEN = "asset_name_taken"
    ASSET_NOT_FOUND = "asset_not_found"
    ASSET_VALUE_INVALID = "asset_value_invalid"
    ASSET_YEARS_INVALID = "asset_years_invalid"
    YEAR_INVALID = "year_invalid"
    # Offline sync / admin console (Sprint 8)
    SELF_MODIFICATION_FORBIDDEN = "self_modification_forbidden"
    # Expense reports / notes de frais (Phase 7)
    EXPENSE_REPORT_NOT_DRAFT = "expense_report_not_draft"
    EXPENSE_REPORT_INVALID_TRANSITION = "expense_report_invalid_transition"
    EXPENSE_REPORT_TRANSACTION_INVALID = "expense_report_transaction_invalid"
    EXPENSE_REPORT_TRANSACTION_IN_USE = "expense_report_transaction_in_use"
    EXPENSE_REPORT_SELF_DECISION = "expense_report_self_decision"
    TRANSACTION_IN_EXPENSE_REPORT = "transaction_in_expense_report"


#: Entity kinds: the app separates personal and professional finances.
ENTITY_KINDS: tuple[str, ...] = ("personal", "professional")

#: Account types (French UI labels live in the mobile app).
ACCOUNT_TYPES: tuple[str, ...] = ("cash", "bank", "card", "savings")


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

# Tunisian VAT rates (TVA) accepted on journal lines (Sprint 7).
VAT_RATES: tuple[int, ...] = (7, 13, 19)

# Ledger account types: the five classes of a simplified chart of accounts.
LEDGER_ACCOUNT_TYPES: tuple[str, ...] = ("asset", "liability", "equity", "income", "expense")

# Simplified French chart of accounts seeded for every new user (Sprint 7):
# (code, name, type). Codes follow the Tunisian/PCG class convention —
# assets 2/5, liabilities 1/4, equity 1, income 7, expenses 6.
DEFAULT_LEDGER_ACCOUNTS: tuple[tuple[str, str, str], ...] = (
    ("22", "Immobilisations", "asset"),
    ("531", "Caisse", "asset"),
    ("532", "Banques", "asset"),
    ("164", "Emprunts", "liability"),
    ("401", "Fournisseurs", "liability"),
    ("436", "État — TVA", "liability"),
    ("101", "Capital", "equity"),
    ("706", "Ventes et prestations", "income"),
    ("75", "Autres produits", "income"),
    ("601", "Achats", "expense"),
    ("622", "Services extérieurs", "expense"),
    ("661", "Charges d'intérêts", "expense"),
    ("681", "Dotations aux amortissements", "expense"),
)

# ------------------------------------------------------------------ Sprint 8

# ML smart categorization (Naive Bayes over transaction notes).
#: Minimum labelled transactions before a model is trained for a user.
ML_MIN_TRAINING_SAMPLES = 5
#: Minimum transactions per class for the class to be scored.
ML_MIN_SAMPLES_PER_CLASS = 2
#: Suggestions returned per request.
ML_MAX_SUGGESTIONS = 3
#: Training set size cap (newest transactions kept).
ML_MAX_TRAINING_SAMPLES = 2000

# ML insights (Phase 4).
#: Softmax confidence a suggestion must reach before auto-labeling applies it.
ML_AUTO_LABEL_THRESHOLD = 0.6
#: Maximum uncategorized transactions labeled per auto-label call.
ML_AUTO_LABEL_MAX = 100
#: Anomalies returned per request.
ML_ANOMALY_MAX_RESULTS = 50
#: Robust (median/MAD) z-score above which an expense is anomalous.
ML_ANOMALY_Z_THRESHOLD = 3.5
#: Prior same-category expenses required before anomaly scoring kicks in.
ML_ANOMALY_MIN_SAMPLES = 8
#: Anomaly scan window (days, default query value).
ML_ANOMALY_WINDOW_DAYS = 180
#: Months of history the recommendation rules consider.
ML_RECOMMENDATION_MONTHS = 6
#: Recommendations returned per request.
ML_MAX_RECOMMENDATIONS = 5
#: Occurrences required before a note is called recurring.
ML_RECURRING_MIN_OCCURRENCES = 3
#: Gap tolerance (days) around a monthly cadence for recurring detection.
ML_RECURRING_GAP_TOLERANCE_DAYS = 5
#: Amount spread (relative to the median) allowed in a recurring series.
ML_RECURRING_AMOUNT_TOLERANCE = 0.2

# Notifications.
#: Page size cap for GET /notifications.
NOTIFICATIONS_MAX_PAGE_SIZE = 100

# Documents (Task 11): tags and the retention flag live in GridFS metadata.
#: Maximum tags on one document (adding more raises document_tag_limit).
DOCUMENT_MAX_TAGS = 20
#: Maximum length of a single tag.
DOCUMENT_TAG_MAX_LENGTH = 40

# Bank branch / ATM locator (sandbox demo catalog, Sprint 8).
BRANCH_TYPES: tuple[str, ...] = ("branch", "atm")
BRANCH_DEFAULT_RADIUS_KM = 25.0
BRANCH_MAX_RADIUS_KM = 100.0
BRANCH_MAX_RESULTS = 50

# ------------------------------------------------------------------ Task 9

# Transaction scope: the app separates personal and professional usage.
#: Allowed values of the optional ``scope`` field on transactions.
TRANSACTION_SCOPES: tuple[str, ...] = ("personal", "professional")

# Scope classification (per-user TF-IDF + LogisticRegression).
#: Minimum scope-labelled transactions (with a note) before a personalised
#: model replaces the cold-start one. 5 per scope keeps the 80/20 stratified
#: split meaningful (>= 1 held-out example per class).
SCOPE_MIN_TRAINING_SAMPLES = 10
#: Minimum labelled transactions per scope class.
SCOPE_MIN_SAMPLES_PER_CLASS = 5
#: Held-out share of the stratified train/evaluation split.
SCOPE_TEST_SIZE = 0.2
#: Fixed seed: same data always trains the same model (reproducibility).
SCOPE_RANDOM_STATE = 42
#: Training set size cap (newest scope-labelled transactions kept).
SCOPE_MAX_TRAINING_SAMPLES = 2000
#: Softmax confidence below which the suggest flow falls back to the rules.
SCOPE_SUGGEST_MIN_CONFIDENCE = 0.6
#: Fixed confidence credited to a rule-based (keyword) suggestion.
SCOPE_RULE_CONFIDENCE = 0.55

# Offline synchronization.
#: Maximum queued mutations per sync push.
SYNC_MAX_ITEMS = 100
#: Default pull page size.
SYNC_DEFAULT_PAGE_SIZE = 100

# Expense reports / notes de frais (Phase 7).
#: Status machine: draft -> submitted -> approved | rejected, rejected -> draft.
EXPENSE_REPORT_STATUSES: tuple[str, ...] = ("draft", "submitted", "approved", "rejected")
#: Maximum transactions referenced by one report.
EXPENSE_REPORT_MAX_TRANSACTIONS = 100
#: Page size cap for GET /expense-reports.
EXPENSE_REPORTS_MAX_PAGE_SIZE = 100

# Financial assistant (Task 8).
#: Merchants listed by the ``top_merchants`` question (rest still counted).
ASSISTANT_TOP_MERCHANTS = 5
