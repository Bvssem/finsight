"""Refresh-token rotation, reuse detection, logout and profile tests."""

from __future__ import annotations

from datetime import timedelta

from flask import Flask
from flask.testing import FlaskClient

REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
LOGOUT_ALL = "/api/v1/auth/logout-all"
ME = "/api/v1/auth/me"


class TestRefreshRotation:
    def test_refresh_returns_new_pair(self, client: FlaskClient, refresh_headers: dict) -> None:
        response = client.post(REFRESH, headers=refresh_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["access_token"] and body["refresh_token"]
        assert body["user"]["email"]

    def test_rotation_invalidates_old_refresh(
        self, client: FlaskClient, refresh_headers: dict
    ) -> None:
        first = client.post(REFRESH, headers=refresh_headers)
        assert first.status_code == 200
        new_refresh = first.get_json()["refresh_token"]
        assert new_refresh != refresh_headers["Authorization"].split(" ")[1]

        # Replaying the OLD token is theft: 401 and the whole family dies.
        replay = client.post(REFRESH, headers=refresh_headers)
        assert replay.status_code == 401
        assert replay.get_json()["error"]["code"] == "invalid_token"

        # The NEW (rotated) token is also dead after reuse detection.
        retry = client.post(REFRESH, headers={"Authorization": f"Bearer {new_refresh}"})
        assert retry.status_code == 401

    def test_reuse_is_audited_and_revokes_all_sessions(
        self, app: Flask, client: FlaskClient, refresh_headers: dict
    ) -> None:
        client.post(REFRESH, headers=refresh_headers)  # rotate
        client.post(REFRESH, headers=refresh_headers)  # replay old -> reuse detected
        with app.app_context():
            from app.constants import AuditAction
            from app.db.mongo import get_db

            reuse_events = list(
                get_db().audit_logs.find({"action": AuditAction.REFRESH_REUSE.value})
            )
            active_tokens = get_db().refresh_tokens.count_documents({"revoked": False})
        assert len(reuse_events) == 1
        assert active_tokens == 0


class TestLogout:
    def test_logout_revokes_refresh_token(self, client: FlaskClient, refresh_headers: dict) -> None:
        response = client.post(LOGOUT, headers=refresh_headers)
        assert response.status_code == 200
        assert response.get_json() == {"status": "ok"}

        # The revoked refresh token cannot be used anymore.
        refresh_after = client.post(REFRESH, headers=refresh_headers)
        assert refresh_after.status_code == 401

    def test_logout_all_revokes_every_session(
        self, client: FlaskClient, registered: dict, auth_headers: dict, user_payload: dict
    ) -> None:
        # Create a second concurrent session by logging in again.
        second_login = client.post(
            "/api/v1/auth/login",
            json={"email": user_payload["email"], "password": user_payload["password"]},
        )
        assert second_login.status_code == 200

        response = client.post(LOGOUT_ALL, headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json()["revoked_count"] == 2

        latest_refresh = second_login.get_json()["refresh_token"]
        dead = client.post(REFRESH, headers={"Authorization": f"Bearer {latest_refresh}"})
        assert dead.status_code == 401


class TestProfile:
    def test_me_returns_profile(
        self, client: FlaskClient, auth_headers: dict, user_payload: dict
    ) -> None:
        response = client.get(ME, headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json()["email"] == user_payload["email"]

    def test_me_requires_token(self, client: FlaskClient) -> None:
        response = client.get(ME)
        assert response.status_code == 401
        body = response.get_json()
        assert body["error"]["code"] == "unauthorized"
        assert "traceback" not in str(body).lower()

    def test_me_rejects_garbage_token(self, client: FlaskClient) -> None:
        response = client.get(ME, headers={"Authorization": "Bearer not-a-jwt"})
        assert response.status_code == 401
        assert response.get_json()["error"]["code"] == "invalid_token"

    def test_expired_token_uniform_error(
        self, app: Flask, client: FlaskClient, registered: dict
    ) -> None:
        user_id = registered["user"]["id"]
        with app.test_request_context():
            from flask_jwt_extended import create_access_token

            expired = create_access_token(identity=user_id, expires_delta=timedelta(seconds=-10))
        response = client.get(ME, headers={"Authorization": f"Bearer {expired}"})
        assert response.status_code == 401
        assert response.get_json()["error"]["code"] == "token_expired"
