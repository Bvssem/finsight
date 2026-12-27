"""MongoDB collection validators (JSON Schema) and indexes.

``ensure_schema`` is idempotent: it creates missing collections with their
validator and (re)applies validators and indexes on existing ones. It runs at
startup, so a fresh deployment is fully migrated without extra steps.

Money amounts are stored as Decimal128 quantized to 3 decimal places (TND /
millimes) — never as floats or strings.
"""

from __future__ import annotations

import contextlib
from typing import Any

from pymongo.database import Database
from pymongo.errors import CollectionInvalid

USERS_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "email",
            "password_hash",
            "full_name",
            "role",
            "is_active",
            "created_at",
            "updated_at",
            "version",
        ],
        "properties": {
            "email": {"bsonType": "string", "maxLength": 254},
            "password_hash": {"bsonType": "string"},
            "full_name": {"bsonType": "string", "minLength": 1, "maxLength": 100},
            "role": {"enum": ["user", "admin"]},
            "is_active": {"bsonType": "bool"},
            "failed_login_attempts": {"bsonType": "int", "minimum": 0},
            "locked_until": {"bsonType": ["null", "date"]},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "version": {"bsonType": "int", "minimum": 1},
        },
    }
}

REFRESH_TOKENS_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "token_hash",
            "user_id",
            "jti",
            "family_id",
            "expires_at",
            "created_at",
            "revoked",
        ],
        "properties": {
            "token_hash": {"bsonType": "string", "maxLength": 64},
            "user_id": {"bsonType": "objectId"},
            "jti": {"bsonType": "string", "maxLength": 64},
            "family_id": {"bsonType": "string", "maxLength": 64},
            "expires_at": {"bsonType": "date"},
            "created_at": {"bsonType": "date"},
            "revoked": {"bsonType": "bool"},
            "revoked_at": {"bsonType": ["null", "date"]},
            "replaced_by": {"bsonType": ["null", "string"], "maxLength": 64},
            "ip": {"bsonType": ["null", "string"], "maxLength": 64},
            "user_agent": {"bsonType": ["null", "string"], "maxLength": 512},
        },
    }
}

AUDIT_LOGS_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["action", "ts"],
        "properties": {
            "action": {"bsonType": "string", "maxLength": 64},
            "user_id": {"bsonType": ["null", "objectId"]},
            "ip": {"bsonType": ["null", "string"], "maxLength": 64},
            "user_agent": {"bsonType": ["null", "string"], "maxLength": 512},
            "details": {"bsonType": "object"},
            "ts": {"bsonType": "date"},
        },
    }
}

CATEGORIES_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "user_id",
            "name",
            "kind",
            "color",
            "created_at",
            "updated_at",
            "version",
        ],
        "properties": {
            "user_id": {"bsonType": "objectId"},
            "name": {"bsonType": "string", "minLength": 1, "maxLength": 50},
            "kind": {"enum": ["income", "expense"]},
            "color": {"bsonType": "string", "pattern": "^#[0-9a-fA-F]{6}$"},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "version": {"bsonType": "int", "minimum": 1},
        },
    }
}

TRANSACTIONS_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "user_id",
            "type",
            "amount",
            "currency",
            "category_id",
            "note",
            "date",
            "created_at",
            "updated_at",
            "version",
        ],
        "properties": {
            "user_id": {"bsonType": "objectId"},
            "type": {"enum": ["income", "expense"]},
            "amount": {"bsonType": "decimal"},
            "currency": {"enum": ["TND"]},
            "category_id": {"bsonType": ["null", "objectId"]},
            "account_id": {"bsonType": ["null", "objectId"]},
            "note": {"bsonType": ["null", "string"], "maxLength": 500},
            # Task 11: search copy of ``note`` (casefolded, accents stripped),
            # kept in sync on every write; null when the note is empty. No
            # maxLength: Unicode casefolding/decomposition can expand a valid
            # 500-char note beyond 500 characters.
            "note_norm": {"bsonType": ["null", "string"]},
            "date": {"bsonType": "date"},
            "import_id": {"bsonType": "objectId"},
            "external_id": {"bsonType": "string", "maxLength": 100},
            "client_uuid": {"bsonType": "string", "maxLength": 64},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "version": {"bsonType": "int", "minimum": 1},
        },
    }
}

BUDGETS_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "user_id",
            "category_id",
            "month",
            "amount_limit",
            "alert_threshold",
            "created_at",
            "updated_at",
            "version",
        ],
        "properties": {
            "user_id": {"bsonType": "objectId"},
            "category_id": {"bsonType": ["null", "objectId"]},
            "month": {"bsonType": "string", "pattern": "^[0-9]{4}-(0[1-9]|1[0-2])$"},
            "amount_limit": {"bsonType": "decimal"},
            "alert_threshold": {"bsonType": "int", "minimum": 1, "maximum": 100},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "version": {"bsonType": "int", "minimum": 1},
        },
    }
}

ENTITIES_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "user_id",
            "name",
            "kind",
            "created_at",
            "updated_at",
            "version",
        ],
        "properties": {
            "user_id": {"bsonType": "objectId"},
            "name": {"bsonType": "string", "minLength": 1, "maxLength": 50},
            "kind": {"enum": ["personal", "professional"]},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "version": {"bsonType": "int", "minimum": 1},
        },
    }
}

ACCOUNTS_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "user_id",
            "name",
            "type",
            "currency",
            "entity_id",
            "opening_balance",
            "archived",
            "created_at",
            "updated_at",
            "version",
        ],
        "properties": {
            "user_id": {"bsonType": "objectId"},
            "name": {"bsonType": "string", "minLength": 1, "maxLength": 50},
            "type": {"enum": ["cash", "bank", "card", "savings"]},
            "currency": {"enum": ["TND"]},
            "entity_id": {"bsonType": ["null", "objectId"]},
            "opening_balance": {"bsonType": "decimal"},
            "archived": {"bsonType": "bool"},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "version": {"bsonType": "int", "minimum": 1},
        },
    }
}

IMPORTS_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "user_id",
            "source",
            "filename",
            "status",
            "counts",
            "created_at",
            "updated_at",
            "version",
        ],
        "properties": {
            "user_id": {"bsonType": "objectId"},
            "source": {"enum": ["csv", "excel", "bank_sandbox"]},
            "filename": {"bsonType": "string", "minLength": 1, "maxLength": 120},
            "account_id": {"bsonType": ["null", "objectId"]},
            "account": {"bsonType": ["object", "null"]},
            "status": {"enum": ["completed", "failed", "rolled_back"]},
            "counts": {
                "bsonType": "object",
                "required": ["rows", "imported", "skipped"],
                "properties": {
                    "rows": {"bsonType": "int", "minimum": 0},
                    "imported": {"bsonType": "int", "minimum": 0},
                    "skipped": {"bsonType": "int", "minimum": 0},
                },
            },
            "row_errors": {
                "bsonType": "array",
                "items": {
                    "bsonType": "object",
                    "required": ["row", "message"],
                    "properties": {
                        "row": {"bsonType": "int", "minimum": 2},
                        "field": {"bsonType": ["null", "string"], "maxLength": 40},
                        "message": {"bsonType": "string", "maxLength": 300},
                    },
                },
            },
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "version": {"bsonType": "int", "minimum": 1},
        },
    }
}

BANK_LINKS_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "user_id",
            "provider",
            "account_id",
            "external_ref",
            "created_at",
            "updated_at",
            "version",
        ],
        "properties": {
            "user_id": {"bsonType": "objectId"},
            "provider": {"bsonType": "string", "minLength": 1, "maxLength": 32},
            "account_id": {"bsonType": "objectId"},
            "external_ref": {"bsonType": "string", "minLength": 1, "maxLength": 64},
            "last_synced_at": {"bsonType": ["null", "date"]},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "version": {"bsonType": "int", "minimum": 1},
        },
    }
}

LEDGER_ACCOUNTS_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["user_id", "code", "name", "type", "created_at", "updated_at", "version"],
        "properties": {
            "user_id": {"bsonType": "objectId"},
            "code": {"bsonType": "string", "pattern": "^[0-9]{1,6}$"},
            "name": {"bsonType": "string", "minLength": 1, "maxLength": 60},
            "type": {"enum": ["asset", "liability", "equity", "income", "expense"]},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "version": {"bsonType": "int", "minimum": 1},
        },
    }
}

JOURNAL_ENTRIES_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["user_id", "date", "lines", "created_at", "updated_at", "version"],
        "properties": {
            "user_id": {"bsonType": "objectId"},
            "date": {"bsonType": "date"},
            "reference": {"bsonType": ["null", "string"], "maxLength": 40},
            "note": {"bsonType": ["null", "string"], "maxLength": 500},
            # Phase 6 extournes: the mirror carries ``reversal_of``, the
            # original gains ``reversed_by`` (two-way link, both optional).
            "reversal_of": {"bsonType": "objectId"},
            "reversed_by": {"bsonType": "objectId"},
            "lines": {
                "bsonType": "array",
                "minItems": 2,
                "maxItems": 8,
                "items": {
                    "bsonType": "object",
                    "required": ["account_id", "debit", "credit"],
                    "properties": {
                        "account_id": {"bsonType": "objectId"},
                        "label": {"bsonType": ["null", "string"], "maxLength": 120},
                        "debit": {"bsonType": "decimal"},
                        "credit": {"bsonType": "decimal"},
                        "vat_rate": {"bsonType": ["null", "int"]},
                        "vat_amount": {"bsonType": ["null", "decimal"]},
                    },
                },
            },
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "version": {"bsonType": "int", "minimum": 1},
        },
    }
}

ASSETS_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "user_id",
            "name",
            "purchase_value",
            "salvage_value",
            "purchase_date",
            "useful_years",
            "created_at",
            "updated_at",
            "version",
        ],
        "properties": {
            "user_id": {"bsonType": "objectId"},
            "name": {"bsonType": "string", "minLength": 1, "maxLength": 60},
            "description": {"bsonType": ["null", "string"], "maxLength": 300},
            "purchase_value": {"bsonType": "decimal"},
            "salvage_value": {"bsonType": "decimal"},
            "purchase_date": {"bsonType": "date"},
            "useful_years": {"bsonType": "int", "minimum": 1, "maximum": 50},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "version": {"bsonType": "int", "minimum": 1},
        },
    }
}

# Notifications (Sprint 8): budget alerts raised when a month's spend
# crosses a budget's warning threshold or limit; anomaly alerts (Task 8)
# raised when a freshly created expense is flagged by the median/MAD
# detector.
NOTIFICATIONS_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "user_id",
            "type",
            "title",
            "body",
            "dedupe_key",
            "read_at",
            "created_at",
        ],
        "properties": {
            "user_id": {"bsonType": "objectId"},
            "type": {"enum": ["budget_alert", "anomaly_alert"]},
            "title": {"bsonType": "string", "minLength": 1, "maxLength": 120},
            "body": {"bsonType": "string", "minLength": 1, "maxLength": 400},
            "data": {"bsonType": "object"},
            "dedupe_key": {"bsonType": "string", "minLength": 1, "maxLength": 140},
            "read_at": {"bsonType": ["null", "date"]},
            "created_at": {"bsonType": "date"},
        },
    }
}

# Per-user notification preferences (Sprint 8; anomaly_alerts added in
# Task 8 — validationLevel "moderate" leaves pre-existing documents
# untouched, and every write materializes all fields anyway).
NOTIFICATION_SETTINGS_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "user_id",
            "budget_alerts",
            "weekly_report",
            "anomaly_alerts",
            "created_at",
            "updated_at",
        ],
        "properties": {
            "user_id": {"bsonType": "objectId"},
            "budget_alerts": {"bsonType": "bool"},
            "weekly_report": {"bsonType": "bool"},
            "anomaly_alerts": {"bsonType": "bool"},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
        },
    }
}

# Bank branches / ATMs (Sprint 8): sandbox demo catalog tied to the demo
# bank provider; coordinates are approximate city-center sample locations.
BRANCHES_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["provider", "name", "type", "city", "address", "lat", "lng", "created_at"],
        "properties": {
            "provider": {"bsonType": "string", "minLength": 1, "maxLength": 32},
            "name": {"bsonType": "string", "minLength": 1, "maxLength": 80},
            "type": {"enum": ["branch", "atm"]},
            "city": {"bsonType": "string", "minLength": 1, "maxLength": 60},
            "address": {"bsonType": "string", "minLength": 1, "maxLength": 120},
            "lat": {"bsonType": "double", "minimum": -90, "maximum": 90},
            "lng": {"bsonType": "double", "minimum": -180, "maximum": 180},
            "created_at": {"bsonType": "date"},
        },
    }
}

# Per-user configurable VAT rates (Phase 6): absent document means the
# default Tunisian rates (:data:`app.constants.VAT_RATES`) apply.
VAT_SETTINGS_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["user_id", "rates", "created_at", "updated_at"],
        "properties": {
            "user_id": {"bsonType": "objectId"},
            "rates": {
                "bsonType": "array",
                "minItems": 1,
                "maxItems": 8,
                "items": {"bsonType": "int", "minimum": 1, "maximum": 100},
            },
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
        },
    }
}

# Expense reports / notes de frais (Phase 7): a titled selection of the
# user's expense transactions, moving through a status machine
# (draft -> submitted -> approved | rejected, rejected -> draft).
# ``claimed_transaction_ids`` mirrors ``transaction_ids`` while the report is
# NOT rejected and backs the unique partial index that guarantees "one
# transaction in at most one non-rejected report" at the database level
# (rejecting $unset-s it, which frees the transactions for another report).
EXPENSE_REPORTS_VALIDATOR: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "user_id",
            "title",
            "transaction_ids",
            "status",
            "total",
            "created_at",
            "updated_at",
            "version",
        ],
        "properties": {
            "user_id": {"bsonType": "objectId"},
            "title": {"bsonType": "string", "minLength": 1, "maxLength": 120},
            "period": {"bsonType": ["null", "string"], "pattern": "^[0-9]{4}-(0[1-9]|1[0-2])$"},
            "transaction_ids": {
                "bsonType": "array",
                "minItems": 1,
                "maxItems": 100,
                "items": {"bsonType": "objectId"},
            },
            "claimed_transaction_ids": {
                "bsonType": "array",
                "items": {"bsonType": "objectId"},
            },
            "status": {"enum": ["draft", "submitted", "approved", "rejected"]},
            "total": {"bsonType": "decimal"},
            "submitted_at": {"bsonType": ["null", "date"]},
            "decided_at": {"bsonType": ["null", "date"]},
            "decided_by": {"bsonType": ["null", "objectId"]},
            "rejection_reason": {"bsonType": ["null", "string"], "maxLength": 300},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "version": {"bsonType": "int", "minimum": 1},
        },
    }
}

COLLECTION_VALIDATORS: dict[str, dict[str, Any]] = {
    "users": USERS_VALIDATOR,
    "refresh_tokens": REFRESH_TOKENS_VALIDATOR,
    "audit_logs": AUDIT_LOGS_VALIDATOR,
    "categories": CATEGORIES_VALIDATOR,
    "transactions": TRANSACTIONS_VALIDATOR,
    "budgets": BUDGETS_VALIDATOR,
    "entities": ENTITIES_VALIDATOR,
    "accounts": ACCOUNTS_VALIDATOR,
    "imports": IMPORTS_VALIDATOR,
    "bank_links": BANK_LINKS_VALIDATOR,
    "ledger_accounts": LEDGER_ACCOUNTS_VALIDATOR,
    "journal_entries": JOURNAL_ENTRIES_VALIDATOR,
    "vat_settings": VAT_SETTINGS_VALIDATOR,
    "assets": ASSETS_VALIDATOR,
    "notifications": NOTIFICATIONS_VALIDATOR,
    "notification_settings": NOTIFICATION_SETTINGS_VALIDATOR,
    "branches": BRANCHES_VALIDATOR,
    "expense_reports": EXPENSE_REPORTS_VALIDATOR,
}

# (index keys, index options) per collection.
COLLECTION_INDEXES: dict[str, list[tuple[dict[str, int], dict[str, Any]]]] = {
    "users": [
        ({"email": 1}, {"unique": True, "name": "ux_users_email"}),
        ({"role": 1}, {"name": "ix_users_role"}),
    ],
    "refresh_tokens": [
        ({"token_hash": 1}, {"unique": True, "name": "ux_refresh_tokens_hash"}),
        ({"user_id": 1, "created_at": -1}, {"name": "ix_refresh_tokens_user"}),
        ({"expires_at": 1}, {"name": "ix_refresh_tokens_expiry"}),
    ],
    "audit_logs": [
        ({"ts": -1}, {"name": "ix_audit_logs_ts"}),
        ({"user_id": 1, "ts": -1}, {"name": "ix_audit_logs_user_ts"}),
    ],
    "categories": [
        (
            {"user_id": 1, "kind": 1, "name": 1},
            {"unique": True, "name": "ux_categories_user_kind_name"},
        ),
        ({"user_id": 1, "kind": 1}, {"name": "ix_categories_user_kind"}),
    ],
    "transactions": [
        (
            {"user_id": 1, "date": -1, "_id": -1},
            {"name": "ix_transactions_user_date"},
        ),
        ({"user_id": 1, "category_id": 1}, {"name": "ix_transactions_user_category"}),
        ({"user_id": 1, "type": 1}, {"name": "ix_transactions_user_type"}),
        ({"user_id": 1, "account_id": 1}, {"name": "ix_transactions_user_account"}),
        ({"user_id": 1, "import_id": 1}, {"name": "ix_transactions_user_import", "sparse": True}),
        (
            {"user_id": 1, "external_id": 1},
            {"name": "ix_transactions_user_external", "sparse": True},
        ),
        (
            {"user_id": 1, "client_uuid": 1},
            {
                "name": "ux_transactions_user_client_uuid",
                "unique": True,
                # Partial (NOT sparse): a compound sparse index would still
                # index every document (user_id is always present) with a
                # null client_uuid and reject the second regular transaction.
                # Only documents that actually carry a client_uuid are indexed.
                "partialFilterExpression": {"client_uuid": {"$type": "string"}},
            },
        ),
        (
            {"user_id": 1, "updated_at": 1, "_id": 1},
            {"name": "ix_transactions_user_updated"},
        ),
    ],
    "budgets": [
        (
            {"user_id": 1, "month": 1, "category_id": 1},
            {"unique": True, "name": "ux_budgets_user_month_category"},
        ),
        ({"user_id": 1, "category_id": 1}, {"name": "ix_budgets_user_category"}),
    ],
    "entities": [
        ({"user_id": 1, "name": 1}, {"unique": True, "name": "ux_entities_user_name"}),
    ],
    "imports": [
        ({"user_id": 1, "created_at": -1}, {"name": "ix_imports_user_created"}),
    ],
    "bank_links": [
        (
            {"user_id": 1, "provider": 1, "account_id": 1},
            {"unique": True, "name": "ux_bank_links_user_provider_account"},
        ),
    ],
    "accounts": [
        ({"user_id": 1, "name": 1}, {"unique": True, "name": "ux_accounts_user_name"}),
        ({"user_id": 1, "entity_id": 1}, {"name": "ix_accounts_user_entity"}),
        ({"user_id": 1, "archived": 1}, {"name": "ix_accounts_user_archived"}),
    ],
    "ledger_accounts": [
        (
            {"user_id": 1, "code": 1},
            {"unique": True, "name": "ux_ledger_accounts_user_code"},
        ),
        ({"user_id": 1, "type": 1}, {"name": "ix_ledger_accounts_user_type"}),
    ],
    "journal_entries": [
        ({"user_id": 1, "date": -1, "_id": -1}, {"name": "ix_journal_user_date"}),
        ({"user_id": 1, "lines.account_id": 1}, {"name": "ix_journal_user_line_account"}),
    ],
    "vat_settings": [
        ({"user_id": 1}, {"unique": True, "name": "ux_vat_settings_user"}),
    ],
    "assets": [
        ({"user_id": 1, "name": 1}, {"unique": True, "name": "ux_assets_user_name"}),
        ({"user_id": 1, "purchase_date": -1}, {"name": "ix_assets_user_purchase_date"}),
    ],
    "notifications": [
        ({"user_id": 1, "created_at": -1, "_id": -1}, {"name": "ix_notifications_user_created"}),
        (
            {"user_id": 1, "dedupe_key": 1},
            {"unique": True, "name": "ux_notifications_user_dedupe"},
        ),
    ],
    "notification_settings": [
        ({"user_id": 1}, {"unique": True, "name": "ux_notification_settings_user"}),
    ],
    "branches": [
        (
            {"provider": 1, "name": 1, "city": 1},
            {"unique": True, "name": "ux_branches_provider_name_city"},
        ),
        ({"city": 1}, {"name": "ix_branches_city"}),
    ],
    "expense_reports": [
        (
            {"user_id": 1, "created_at": -1, "_id": -1},
            {"name": "ix_expense_reports_user_created"},
        ),
        (
            {"user_id": 1, "status": 1, "created_at": -1, "_id": -1},
            {"name": "ix_expense_reports_user_status"},
        ),
        (
            {"user_id": 1, "transaction_ids": 1},
            {"name": "ix_expense_reports_user_transactions"},
        ),
        # The "one transaction in at most one non-rejected report" rule,
        # enforced by the database: the multikey UNIQUE index covers every
        # element of claimed_transaction_ids, and the partial filter keeps
        # only documents where the field exists — rejecting a report $unset-s
        # it, which releases its transactions. (A $ne status filter is not
        # expressible in a partialFilterExpression; the mirror field is the
        # honest way to get an atomic guarantee.)
        (
            {"user_id": 1, "claimed_transaction_ids": 1},
            {
                "unique": True,
                "name": "ux_expense_reports_claims",
                "partialFilterExpression": {"claimed_transaction_ids": {"$exists": True}},
            },
        ),
    ],
}


def ensure_schema(db: Database) -> None:
    """Create collections with validators and indexes; safe to run repeatedly."""
    for name, validator in COLLECTION_VALIDATORS.items():
        if name not in db.list_collection_names():
            # Created concurrently; collMod below will sync the validator.
            with contextlib.suppress(CollectionInvalid):
                db.create_collection(name, validator=validator)
        else:
            # "moderate": existing documents are left untouched, new writes are validated.
            db.command("collMod", name, validator=validator, validationLevel="moderate")

    for name, indexes in COLLECTION_INDEXES.items():
        collection = db[name]
        for keys, options in indexes:
            collection.create_index(list(keys.items()), **options)

    # GridFS bucket (documents/receipts). The bucket itself is created lazily
    # by the driver; here we only ensure the IDOR lookup index exists. JSON
    # schema validators do not apply to GridFS system collections.
    db["fs.files"].create_index(
        [("metadata.user_id", 1), ("uploadDate", -1)], name="ix_fs_files_user_date"
    )
