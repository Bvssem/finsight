"""Login endpoint tests: success, failures, account state, progressive lockout."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from flask import Flask
from flask.testing import FlaskClient

LOGIN = "/api/v1/auth/login"


def _login(client: FlaskClient, email: str, password: str):
    return client.post(LOGIN, json={"email": email, "password": password})


class TestLogin:
    def test_login_success(self, client: FlaskClient, registered: dict, user_payload: dict) -> None:
        response = _login(client, user_payload["email"], user_payload["password"])
        assert response.status_code == 200
        body = response.get_json()
        assert body["access_token"] and body["refresh_token"]
        assert body["user"]["email"] == user_payload["email"]

    def test_wrong_password(
        self, client: FlaskClient, registered: dict, user_payload: dict
    ) -> None:
        response = _login(client, user_payload["email"], "MauvaisMotDePasse9")
        assert response.status_code == 401
        assert response.get_json()["error"]["code"] == "invalid_credentials"

    def test_unknown_email_same_error(self, client: FlaskClient, registered: dict) -> None:
        response = _login(client, "inconnu@example.tn", "NimporteQuoi123")
        assert response.status_code == 401
        assert response.get_json()["error"]["code"] == "invalid_credentials"

    def test_disabled_account_with_correct_password(
        self, app: Flask, client: FlaskClient, registered: dict, user_payload: dict
    ) -> None:
        with app.app_context():
            from app.db.mongo import get_db

            get_db().users.update_one(
                {"email": user_payload["email"]}, {"$set": {"is_active": False}}
            )
        response = _login(client, user_payload["email"], user_payload["password"])
        assert response.status_code == 403
        assert response.get_json()["error"]["code"] == "account_disabled"


class TestProgressiveLockout:
    def test_lockout_after_max_failures(
        self, app: Flask, client: FlaskClient, registered: dict, user_payload: dict
    ) -> None:
        for _ in range(5):
            response = _login(client, user_payload["email"], "MauvaisMotDePasse9")
            assert response.status_code == 401

        # Even the CORRECT password is refused while locked.
        response = _login(client, user_payload["email"], user_payload["password"])
        assert response.status_code == 429
        assert response.get_json()["error"]["code"] == "account_locked"

        with app.app_context():
            from app.db.mongo import get_db

            doc = get_db().users.find_one({"email": user_payload["email"]})
        assert doc is not None
        locked_until: datetime = doc["locked_until"]
        assert locked_until > datetime.now(UTC)
        # Base lockout: 15 minutes.
        assert locked_until <= datetime.now(UTC) + timedelta(minutes=16)

    def test_lockout_is_progressive(
        self, app: Flask, client: FlaskClient, registered: dict, user_payload: dict
    ) -> None:
        for _ in range(5):
            _login(client, user_payload["email"], "MauvaisMotDePasse9")

        # Expire the first lockout, then fail once more: 30 minutes expected.
        with app.app_context():
            from app.db.mongo import get_db

            get_db().users.update_one(
                {"email": user_payload["email"]},
                {"$set": {"locked_until": datetime.now(UTC) - timedelta(minutes=1)}},
            )
        _login(client, user_payload["email"], "MauvaisMotDePasse9")

        with app.app_context():
            from app.db.mongo import get_db

            doc = get_db().users.find_one({"email": user_payload["email"]})
        locked_until: datetime = doc["locked_until"]
        assert locked_until > datetime.now(UTC) + timedelta(minutes=25)
        assert locked_until <= datetime.now(UTC) + timedelta(minutes=31)

    def test_successful_login_resets_counters(
        self, app: Flask, client: FlaskClient, registered: dict, user_payload: dict
    ) -> None:
        for _ in range(3):
            _login(client, user_payload["email"], "MauvaisMotDePasse9")
        response = _login(client, user_payload["email"], user_payload["password"])
        assert response.status_code == 200
        with app.app_context():
            from app.db.mongo import get_db

            doc = get_db().users.find_one({"email": user_payload["email"]})
        assert doc["failed_login_attempts"] == 0
        assert doc["locked_until"] is None

    def test_lockout_is_audited(
        self, app: Flask, client: FlaskClient, registered: dict, user_payload: dict
    ) -> None:
        for _ in range(5):
            _login(client, user_payload["email"], "MauvaisMotDePasse9")
        _login(client, user_payload["email"], user_payload["password"])  # locked attempt
        with app.app_context():
            from app.constants import AuditAction
            from app.db.mongo import get_db

            locked = list(get_db().audit_logs.find({"action": AuditAction.LOGIN_LOCKED.value}))
            failures = list(get_db().audit_logs.find({"action": AuditAction.LOGIN_FAILURE.value}))
        assert len(locked) == 1
        assert len(failures) == 5
