"""Pytest fixtures for the FinSight API test suite.

Requires a running MongoDB (default mongodb://127.0.0.1:27017). Start one
locally with ``node scripts/start_test_mongo.mjs`` (see Makefile target
``test-mongo``); CI provides a service container.
"""

from __future__ import annotations

import os

# Environment must be configured BEFORE importing the application package.
os.environ["APP_ENV"] = "testing"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-0123456789abcdef0123456789abcdef"
os.environ.setdefault("MONGO_URI", "mongodb://127.0.0.1:27017")
os.environ["MONGO_DB_NAME"] = "finsight_test"
# Fast argon2 parameters for the test suite (production defaults stay strong).
os.environ["ARGON2_TIME_COST"] = "1"
os.environ["ARGON2_MEMORY_KIB"] = "8192"
os.environ["ARGON2_PARALLELISM"] = "1"
# Rate limiting is off by default; one dedicated test enables it explicitly.
os.environ["RATELIMIT_ENABLED"] = "false"
os.environ["RATELIMIT_AUTH_REGISTER"] = "3 per hour"

import pytest
from flask import Flask
from flask.testing import FlaskClient
from pymongo import MongoClient

from app import create_app
from app.config import TestingConfig


@pytest.fixture(scope="session", autouse=True)
def _require_mongodb() -> None:
    """Fail fast with a helpful message when MongoDB is not reachable."""
    uri = os.environ["MONGO_URI"]
    try:
        client: MongoClient = MongoClient(uri, serverSelectionTimeoutMS=4000)
        client.admin.command("ping")
        client.close()
    except Exception as exc:
        pytest.fail(
            f"MongoDB is required for the backend tests ({uri}): {exc}\n"
            "Start one with: make test-mongo   (node scripts/start_test_mongo.mjs)"
        )


@pytest.fixture()
def app() -> Flask:
    """A fresh application with a clean database per test."""
    uri = os.environ["MONGO_URI"]
    db_name = os.environ["MONGO_DB_NAME"]
    MongoClient(uri).drop_database(db_name)
    application = create_app(TestingConfig())
    yield application
    MongoClient(uri).drop_database(db_name)


@pytest.fixture()
def client(app: Flask) -> FlaskClient:
    return app.test_client()


@pytest.fixture()
def user_payload() -> dict[str, str]:
    return {
        "email": "claire@example.tn",
        "password": "MonMotDePasse123",
        "full_name": "Claire Dupont",
    }


@pytest.fixture()
def registered(client: FlaskClient, user_payload: dict[str, str]) -> dict[str, object]:
    """A user created through the public register endpoint (response JSON)."""
    response = client.post("/api/v1/auth/register", json=user_payload)
    assert response.status_code == 201, response.get_json()
    return response.get_json()  # type: ignore[no-any-return]


@pytest.fixture()
def auth_headers(registered: dict[str, object]) -> dict[str, str]:
    """Authorization header carrying a valid access token."""
    return {"Authorization": f"Bearer {registered['access_token']}"}


@pytest.fixture()
def second_user_headers(client: FlaskClient) -> dict[str, str]:
    """A second registered user (different account) — for IDOR tests."""
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "sofiane@example.tn",
            "password": "AutreMotDePasse456",
            "full_name": "Sofiane Ben Ali",
        },
    )
    assert response.status_code == 201, response.get_json()
    return {"Authorization": f"Bearer {response.get_json()['access_token']}"}


@pytest.fixture()
def refresh_headers(registered: dict[str, object]) -> dict[str, str]:
    """Authorization header carrying the refresh token."""
    return {"Authorization": f"Bearer {registered['refresh_token']}"}
