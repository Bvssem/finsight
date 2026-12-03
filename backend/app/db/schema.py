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
            "date": {"bsonType": "date"},
            "import_id": {"bsonType": "objectId"},
            "external_id": {"bsonType": "string", "maxLength": 100},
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
    "assets": ASSETS_VALIDATOR,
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
    "assets": [
        ({"user_id": 1, "name": 1}, {"unique": True, "name": "ux_assets_user_name"}),
        ({"user_id": 1, "purchase_date": -1}, {"name": "ix_assets_user_purchase_date"}),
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
