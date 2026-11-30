"""Uniform error envelope and audit-log hygiene tests."""

from __future__ import annotations

from typing import Any

from flask import Flask
from flask.testing import FlaskClient


class TestErrorEnvelope:
    def test_unknown_route_is_404_envelope(self, client: FlaskClient) -> None:
        response = client.get("/api/v1/does-not-exist")
        assert response.status_code == 404
        body = response.get_json()
        assert set(body.keys()) == {"error"}
        assert body["error"]["code"] == "not_found"
        assert body["error"]["message"]

    def test_wrong_method_is_405_envelope(self, client: FlaskClient) -> None:
        response = client.post("/api/v1/health")
        assert response.status_code == 405
        assert response.get_json()["error"]["code"] == "method_not_allowed"

    def test_validation_error_carries_field_details(
        self, client: FlaskClient, user_payload: dict
    ) -> None:
        payload = {**user_payload, "email": "pas-un-email", "password": "court"}
        response = client.post("/api/v1/auth/register", json=payload)
        assert response.status_code == 422
        error = response.get_json()["error"]
        assert error["code"] == "validation_error"
        fields = {detail["field"] for detail in error["details"]}
        assert "email" in fields
        assert "password" in fields

    def test_no_stack_traces_in_responses(self, client: FlaskClient) -> None:
        response = client.post(
            "/api/v1/auth/register", data="{broken", content_type="application/json"
        )
        text = response.get_data(as_text=True)
        assert response.status_code == 400
        assert "Traceback" not in text
        assert ".py" not in text


class TestAuditHygiene:
    def test_audit_entries_never_contain_credentials(
        self, app: Flask, client: FlaskClient, user_payload: dict
    ) -> None:
        client.post("/api/v1/auth/register", json=user_payload)
        client.post(
            "/api/v1/auth/login",
            json={"email": user_payload["email"], "password": "MauvaisMotDePasse9"},
        )
        client.post(
            "/api/v1/auth/login",
            json={"email": user_payload["email"], "password": user_payload["password"]},
        )
        with app.app_context():
            from app.db.mongo import get_db

            entries: list[dict[str, Any]] = list(get_db().audit_logs.find({}))

        assert len(entries) == 3  # register + login failure + login success
        for entry in entries:
            blob = str(entry).lower()
            assert "password" not in blob
            assert "monmotdepasse" not in blob
            assert "mauvaismotdepasse" not in blob

    def test_audit_actions_recorded(
        self, app: Flask, client: FlaskClient, user_payload: dict
    ) -> None:
        client.post("/api/v1/auth/register", json=user_payload)
        client.post(
            "/api/v1/auth/login",
            json={"email": user_payload["email"], "password": user_payload["password"]},
        )
        with app.app_context():
            from app.db.mongo import get_db

            actions = {doc["action"] for doc in get_db().audit_logs.find({}, {"action": 1})}
        assert "auth.register" in actions
        assert "auth.login.success" in actions
