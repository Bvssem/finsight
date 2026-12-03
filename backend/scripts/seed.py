"""Seed script: demo data for local development and demos.

Creates (idempotently — rerunning never duplicates):

* an **admin** account (role ``admin``),
* a **demo** account (role ``user``) with the default French categories,
* two entities (Personnel / Professionnel),
* three accounts (Compte courant, Espèces, Carte bancaire) with balances,
* a deterministic set of ~14 transactions spread over the last three months,
* two budgets for the current month.

Credentials come from the environment (see ``.env.example``); the script
refuses to run against a database whose name does not start with ``finsight``
as a last-resort guard against production seeding.

Usage::

    make seed              # from the repository root
    # or directly:
    python scripts/seed.py
"""

from __future__ import annotations

import os
import sys
from datetime import timedelta
from decimal import Decimal
from typing import Any

from bson import ObjectId

from app.core.money import to_decimal128
from app.core.passwords import (
    WeakPasswordError,
    hash_password,
    validate_password_strength,
)
from app.core.tokens import utcnow
from app.repositories.accounts import AccountsRepository
from app.repositories.budgets import BudgetsRepository
from app.repositories.categories import CategoriesRepository
from app.repositories.entities import EntitiesRepository
from app.repositories.transactions import TransactionsRepository
from app.repositories.users import UsersRepository
from app.services.categories_service import seed_default_categories

# --------------------------------------------------------------------------
# Deterministic demo content (fixed amounts, no randomness — reproducible).
# --------------------------------------------------------------------------

DEFAULT_ADMIN_EMAIL = os.environ.get("SEED_ADMIN_EMAIL", "admin@finsight.tn")
DEFAULT_ADMIN_PASSWORD = os.environ.get("SEED_ADMIN_PASSWORD", "GestionFinSight2026")
DEFAULT_DEMO_EMAIL = os.environ.get("SEED_DEMO_EMAIL", "demo@finsight.tn")
DEFAULT_DEMO_PASSWORD = os.environ.get("SEED_DEMO_PASSWORD", "PortefeuilleFinSight2026")

#: (type, category name, account name, note, days ago, TND amount)
DEMO_TRANSACTIONS: tuple[tuple[str, str, str, str, int, str], ...] = (
    ("income", "Salaire", "Compte courant", "Salaire du mois", 5, "2800.000"),
    ("income", "Salaire", "Compte courant", "Salaire du mois", 35, "2800.000"),
    ("income", "Salaire", "Compte courant", "Salaire du mois", 65, "2650.000"),
    ("income", "Autres revenus", "Carte bancaire", "Remboursement client", 12, "450.500"),
    ("expense", "Logement", "Compte courant", "Loyer", 3, "850.000"),
    ("expense", "Logement", "Compte courant", "Loyer", 33, "850.000"),
    ("expense", "Alimentation", "Carte bancaire", "Courses hebdomadaires", 2, "182.750"),
    ("expense", "Alimentation", "Espèces", "Marché", 8, "45.250"),
    ("expense", "Alimentation", "Carte bancaire", "Courses hebdomadaires", 16, "205.400"),
    ("expense", "Transport", "Espèces", "Taxi", 1, "18.500"),
    ("expense", "Transport", "Espèces", "Carburant", 22, "120.000"),
    ("expense", "Loisirs", "Carte bancaire", "Abonnement streaming", 9, "25.000"),
    ("expense", "Santé", "Espèces", "Pharmacie", 27, "62.300"),
    ("expense", "Autres", "Carte bancaire", "Fournitures bureau", 40, "95.999"),
)

#: (name, kind)
DEMO_ENTITIES: tuple[tuple[str, str], ...] = (
    ("Personnel", "personal"),
    ("Professionnel", "professional"),
)

#: (name, type, entity name, opening balance)
DEMO_ACCOUNTS: tuple[tuple[str, str, str, str], ...] = (
    ("Compte courant", "bank", "Professionnel", "1200.000"),
    ("Espèces", "cash", "Personnel", "150.000"),
    ("Carte bancaire", "card", "Personnel", "0.000"),
)

#: (category name | None for all expenses, amount limit, threshold)
DEMO_BUDGETS: tuple[tuple[str | None, str, int], ...] = (
    (None, "3500.000", 80),
    ("Alimentation", "600.000", 75),
)


def run_seed(
    db: Any,
    *,
    admin_email: str = DEFAULT_ADMIN_EMAIL,
    admin_password: str = DEFAULT_ADMIN_PASSWORD,
    demo_email: str = DEFAULT_DEMO_EMAIL,
    demo_password: str = DEFAULT_DEMO_PASSWORD,
) -> dict[str, Any]:
    """Seed ``db`` and return a summary (safe to run repeatedly)."""
    users = UsersRepository(db)
    categories = CategoriesRepository(db)
    entities = EntitiesRepository(db)
    accounts = AccountsRepository(db)
    transactions = TransactionsRepository(db)
    budgets = BudgetsRepository(db)
    now = utcnow()

    summary: dict[str, Any] = {
        "admin": _seed_admin(users, admin_email, admin_password, now),
        "demo": _seed_demo(
            users,
            categories,
            entities,
            accounts,
            transactions,
            budgets,
            demo_email,
            demo_password,
            now,
        ),
    }
    return summary


def _seed_admin(users: UsersRepository, email: str, password: str, now: Any) -> dict[str, Any]:
    if users.email_exists(email):
        return {"status": "exists", "email": email}
    validate_password_strength(password, email=email)
    document = {
        "email": email,
        "password_hash": hash_password(password),
        "full_name": "Administrateur FinSight",
        "role": "admin",
        "is_active": True,
        "failed_login_attempts": 0,
        "locked_until": None,
        "created_at": now,
        "updated_at": now,
        "version": 1,
    }
    users.insert(document)
    return {"status": "created", "email": email}


def _seed_demo(
    users: UsersRepository,
    categories: CategoriesRepository,
    entities: EntitiesRepository,
    accounts: AccountsRepository,
    transactions: TransactionsRepository,
    budgets: BudgetsRepository,
    email: str,
    password: str,
    now: Any,
) -> dict[str, Any]:
    if users.email_exists(email):
        return {"status": "exists", "email": email}
    validate_password_strength(password, email=email)

    document = {
        "email": email,
        "password_hash": hash_password(password),
        "full_name": "Utilisateur Démo",
        "role": "user",
        "is_active": True,
        "failed_login_attempts": 0,
        "locked_until": None,
        "created_at": now,
        "updated_at": now,
        "version": 1,
    }
    user = users.insert(document)
    user_id: ObjectId = user["_id"]

    seed_default_categories(categories, user_id)

    entity_ids: dict[str, ObjectId] = {}
    for name, kind in DEMO_ENTITIES:
        entity = entities.insert(
            {
                "user_id": user_id,
                "name": name,
                "kind": kind,
                "created_at": now,
                "updated_at": now,
                "version": 1,
            }
        )
        entity_ids[name] = entity["_id"]

    account_ids: dict[str, ObjectId] = {}
    for name, account_type, entity_name, opening in DEMO_ACCOUNTS:
        account = accounts.insert(
            {
                "user_id": user_id,
                "name": name,
                "type": account_type,
                "currency": "TND",
                "entity_id": entity_ids[entity_name],
                "opening_balance": to_decimal128(Decimal(opening)),
                "archived": False,
                "created_at": now,
                "updated_at": now,
                "version": 1,
            }
        )
        account_ids[name] = account["_id"]

    category_ids = {
        doc["name"]: doc["_id"]
        for doc in categories.list_for_user(user_id)  # type: ignore[attr-defined]
    }

    for entry_type, category_name, account_name, note, days_ago, amount in DEMO_TRANSACTIONS:
        transactions.insert(
            {
                "user_id": user_id,
                "type": entry_type,
                "amount": to_decimal128(Decimal(amount)),
                "currency": "TND",
                "category_id": category_ids.get(category_name),
                "account_id": account_ids[account_name],
                "note": note,
                "date": now - timedelta(days=days_ago),
                "created_at": now,
                "updated_at": now,
                "version": 1,
            }
        )

    month = f"{now.year:04d}-{now.month:02d}"
    for category_name, limit, threshold in DEMO_BUDGETS:
        budgets.insert(
            {
                "user_id": user_id,
                "category_id": category_ids.get(category_name),
                "month": month,
                "amount_limit": to_decimal128(Decimal(limit)),
                "alert_threshold": threshold,
                "created_at": now,
                "updated_at": now,
                "version": 1,
            }
        )

    return {
        "status": "created",
        "email": email,
        "entities": len(DEMO_ENTITIES),
        "accounts": len(DEMO_ACCOUNTS),
        "transactions": len(DEMO_TRANSACTIONS),
        "budgets": len(DEMO_BUDGETS),
    }


def main() -> int:
    """Entry point: configure from the environment, connect and seed."""
    # Local development convenience (mirrors create_app behavior).
    if os.environ.get("APP_ENV", "development") == "development":
        try:
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:  # pragma: no cover - dotenv is a hard dependency
            pass

    db_name = os.environ.get("MONGO_DB_NAME", "finsight")
    if not db_name.startswith("finsight"):
        print(
            f"Refusing to seed database {db_name!r}: the name must start with 'finsight'.",
            file=sys.stderr,
        )
        return 1

    from pymongo import MongoClient

    from app.config import load_config
    from app.db.schema import ensure_schema

    config = load_config(None)
    config.validate()

    client = MongoClient(
        config.MONGO_URI,
        tz_aware=True,
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=5000,
        appName="finsight-seed",
    )
    try:
        client.admin.command("ping")
    except Exception as exc:
        print(f"Cannot reach MongoDB ({config.MONGO_URI!r}): {exc}", file=sys.stderr)
        return 1

    db = client[config.MONGO_DB_NAME]
    ensure_schema(db)

    try:
        summary = run_seed(db)
    except WeakPasswordError as exc:
        print(f"Seed passwords must meet the security policy: {exc}", file=sys.stderr)
        return 1

    for role, info in summary.items():
        if info["status"] == "exists":
            print(f"[seed] {role}: {info['email']} already exists — skipped")
        else:
            details = ", ".join(
                f"{key}={value}" for key, value in info.items() if key not in ("status", "email")
            )
            suffix = f" ({details})" if details else ""
            print(f"[seed] {role}: {info['email']} created{suffix}")
    print("[seed] done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
