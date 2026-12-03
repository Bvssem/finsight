"""Seed script tests: idempotency, credentials, demo content, safety guard."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.seed import (
    DEFAULT_DEMO_EMAIL,
    DEFAULT_DEMO_PASSWORD,
    run_seed,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture()
def seeded_app(app):
    """A clean test application whose database is seeded once."""
    with app.app_context():
        from app.db.mongo import get_db

        run_seed(get_db())
    return app


def login_demo(seeded_app) -> dict[str, str]:
    client = seeded_app.test_client()
    login = client.post(
        "/api/v1/auth/login",
        json={"email": DEFAULT_DEMO_EMAIL, "password": DEFAULT_DEMO_PASSWORD},
    )
    assert login.status_code == 200, login.get_json()
    return {"Authorization": f"Bearer {login.get_json()['access_token']}"}


def test_seed_creates_admin_and_demo_users(seeded_app):
    with seeded_app.app_context():
        from app.db.mongo import get_db

        users = list(get_db()["users"].find())
    roles = {user["email"]: user["role"] for user in users}
    assert roles["admin@finsight.tn"] == "admin"
    assert roles[DEFAULT_DEMO_EMAIL] == "user"


def test_seed_is_idempotent(seeded_app):
    with seeded_app.app_context():
        from app.db.mongo import get_db

        db = get_db()
        collections = (
            "users",
            "categories",
            "entities",
            "accounts",
            "transactions",
            "budgets",
        )
        counts_before = {name: db[name].count_documents({}) for name in collections}
        summary = run_seed(db)
        counts_after = {name: db[name].count_documents({}) for name in collections}

    assert summary["admin"]["status"] == "exists"
    assert summary["demo"]["status"] == "exists"
    assert counts_before == counts_after


def test_demo_login_and_content(seeded_app):
    client = seeded_app.test_client()
    headers = login_demo(seeded_app)

    categories = client.get("/api/v1/categories", headers=headers)
    assert categories.status_code == 200
    assert len(categories.get_json()["items"]) >= 8  # default French categories

    entities = client.get("/api/v1/entities", headers=headers)
    entity_names = {item["name"] for item in entities.get_json()["items"]}
    assert {"Personnel", "Professionnel"} <= entity_names

    accounts = client.get("/api/v1/accounts?include_archived=true", headers=headers)
    account_names = {item["name"] for item in accounts.get_json()["items"]}
    assert {"Compte courant", "Espèces", "Carte bancaire"} <= account_names

    transactions = client.get("/api/v1/transactions?page_size=100", headers=headers)
    assert transactions.get_json()["total"] == 14

    # 4 calendar months always cover the oldest seeded transaction (65 days).
    stats = client.get("/api/v1/stats/summary?months=4", headers=headers)
    assert stats.status_code == 200
    totals = stats.get_json()["totals"]
    assert totals["income"] == "8700.500"
    assert totals["expense"] == "2455.199"
    assert totals["balance"] == "6245.301"


def test_seeded_account_balances_match_transactions(seeded_app):
    client = seeded_app.test_client()
    headers = login_demo(seeded_app)
    accounts = client.get("/api/v1/accounts?include_archived=true", headers=headers).get_json()[
        "items"
    ]
    balances = {item["name"]: item["balance"] for item in accounts}

    # Compte courant: 1200.000 + 3 salaries (2800+2800+2650) - 2 rents (850+850)
    assert balances["Compte courant"] == "7750.000"
    # Espèces: 150.000 - 45.250 - 18.500 - 120.000 - 62.300
    assert balances["Espèces"] == "-96.050"
    # Carte bancaire: 0 + 450.500 - 182.750 - 205.400 - 25.000 - 95.999
    assert balances["Carte bancaire"] == "-58.649"


def test_weak_seed_password_is_refused(app):
    from app.core.passwords import WeakPasswordError

    with app.app_context():
        from app.db.mongo import get_db

        with pytest.raises(WeakPasswordError):
            run_seed(
                get_db(),
                admin_email="root@finsight.tn",
                admin_password="motdepasse123",  # common password — refused
            )


def test_seed_refuses_non_finsight_database():
    """The CLI guard refuses to touch databases not named finsight*."""
    env = {
        "APP_ENV": "testing",
        "JWT_SECRET_KEY": "test-jwt-secret-0123456789abcdef0123456789abcdef",
        "MONGO_URI": "mongodb://127.0.0.1:27017",
        "MONGO_DB_NAME": "production_db",
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONPATH": str(BACKEND_DIR),
    }
    result = subprocess.run(  # fixed argv, no user input
        [sys.executable, str(BACKEND_DIR / "scripts" / "seed.py")],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    assert result.returncode == 1
    assert "must start with 'finsight'" in result.stderr
