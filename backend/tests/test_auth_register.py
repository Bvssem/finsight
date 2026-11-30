"""Registration endpoint tests (validation, policy, persistence, audit)."""

from __future__ import annotations

from flask import Flask
from flask.testing import FlaskClient


def _user_doc(app: Flask, email: str) -> dict:
    with app.app_context():
        from app.db.mongo import get_db

        return get_db().users.find_one({"email": email})  # type: ignore[no-any-return]


class TestRegister:
    def test_register_success(self, client: FlaskClient, user_payload: dict) -> None:
        response = client.post("/api/v1/auth/register", json=user_payload)
        assert response.status_code == 201
        body = response.get_json()
        assert body["token_type"] == "Bearer"
        assert body["expires_in"] == 900
        assert body["access_token"] and body["refresh_token"]
        assert body["user"]["email"] == user_payload["email"]
        assert body["user"]["role"] == "user"
        assert body["user"]["is_active"] is True
        # The password must never leak in any response.
        assert user_payload["password"] not in response.get_data(as_text=True)

    def test_password_hashed_with_argon2id(
        self, app: Flask, client: FlaskClient, user_payload: dict
    ) -> None:
        client.post("/api/v1/auth/register", json=user_payload)
        doc = _user_doc(app, user_payload["email"])
        assert doc is not None
        assert doc["password_hash"].startswith("$argon2id$")
        assert doc["role"] == "user"
        assert doc["version"] == 1

    def test_duplicate_email_conflicts(self, client: FlaskClient, user_payload: dict) -> None:
        client.post("/api/v1/auth/register", json=user_payload)
        response = client.post("/api/v1/auth/register", json=user_payload)
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "email_taken"

    def test_short_password_rejected(self, client: FlaskClient, user_payload: dict) -> None:
        payload = {**user_payload, "password": "TropCourt1"}
        response = client.post("/api/v1/auth/register", json=payload)
        assert response.status_code == 422
        error = response.get_json()["error"]
        assert error["code"] == "validation_error"
        assert any(d["field"] == "password" for d in error["details"])

    def test_common_password_rejected(self, client: FlaskClient, user_payload: dict) -> None:
        payload = {**user_payload, "password": "motdepasse123"}  # in the deny-list
        response = client.post("/api/v1/auth/register", json=payload)
        assert response.status_code == 422
        error = response.get_json()["error"]
        assert error["code"] == "weak_password"
        assert error["details"]["reason"] == "too_common"

    def test_password_containing_email_rejected(self, client: FlaskClient) -> None:
        payload = {
            "email": "claire@example.tn",
            "password": "xxclairexx12345",
            "full_name": "Claire Dupont",
        }
        response = client.post("/api/v1/auth/register", json=payload)
        assert response.status_code == 422
        assert response.get_json()["error"]["details"]["reason"] == "contains_email"

    def test_invalid_email_rejected(self, client: FlaskClient, user_payload: dict) -> None:
        payload = {**user_payload, "email": "not-an-email"}
        response = client.post("/api/v1/auth/register", json=payload)
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "validation_error"

    def test_missing_body_rejected(self, client: FlaskClient) -> None:
        response = client.post("/api/v1/auth/register", data="", content_type="application/json")
        assert response.status_code == 400
        assert response.get_json()["error"]["code"] == "bad_json"

    def test_register_is_audited(self, app: Flask, client: FlaskClient, user_payload: dict) -> None:
        client.post("/api/v1/auth/register", json=user_payload)
        with app.app_context():
            from app.constants import AuditAction
            from app.db.mongo import get_db

            entries = list(get_db().audit_logs.find({"action": AuditAction.REGISTER.value}))
        assert len(entries) == 1
        assert entries[0]["user_id"] is not None
        assert entries[0]["ip"] is not None
