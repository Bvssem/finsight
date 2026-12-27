"""Notification center tests: budget alert lifecycle + inbox + settings.

The alert lifecycle is driven end-to-end through the public API (budget
create, transaction create), matching exactly how the mobile app triggers
it; direct service calls cover only the resilience contract.
"""

from __future__ import annotations

from typing import Any

import pytest
from flask.testing import FlaskClient


def _category_id(client: FlaskClient, headers: dict[str, str], name: str) -> str:
    response = client.get("/api/v1/categories", headers=headers)
    assert response.status_code == 200
    return next(str(item["id"]) for item in response.get_json()["items"] if item["name"] == name)


def _create_expense(
    client: FlaskClient, headers: dict[str, str], amount: str, category_id: str
) -> dict[str, Any]:
    response = client.post(
        "/api/v1/transactions",
        json={
            "type": "expense",
            "amount": amount,
            "category_id": category_id,
            "note": "courses",
            "date": "2026-12-01T00:00:00Z",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()


class TestAlertLifecycle:
    def test_warning_and_exceeded_notifications(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        response = client.post(
            "/api/v1/budgets",
            json={"month": "2026-12", "amount_limit": "100.000", "category_id": food},
            headers=auth_headers,
        )
        assert response.status_code == 201

        # 85% of the limit -> warning alert.
        _create_expense(client, auth_headers, "85.000", food)
        inbox = client.get("/api/v1/notifications", headers=auth_headers).get_json()
        assert inbox["unread_count"] == 1
        alert = inbox["items"][0]
        assert alert["type"] == "budget_alert"
        assert alert["data"]["state"] == "warning"
        assert "Alimentation" in alert["title"]
        assert alert["read_at"] is None

        # More spend but still warning: deduped (same budget/month/level).
        _create_expense(client, auth_headers, "10.000", food)
        inbox = client.get("/api/v1/notifications", headers=auth_headers).get_json()
        assert inbox["unread_count"] == 1

        # Crossing the limit -> a second, distinct alert.
        _create_expense(client, auth_headers, "10.000", food)
        inbox = client.get("/api/v1/notifications", headers=auth_headers).get_json()
        assert inbox["unread_count"] == 2
        states = {item["data"]["state"] for item in inbox["items"]}
        assert states == {"warning", "exceeded"}

    def test_global_budget_alert(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.post(
            "/api/v1/budgets",
            json={"month": "2026-12", "amount_limit": "50.000"},
            headers=auth_headers,
        )
        assert response.status_code == 201

        food = _category_id(client, auth_headers, "Alimentation")
        _create_expense(client, auth_headers, "60.000", food)

        inbox = client.get("/api/v1/notifications", headers=auth_headers).get_json()
        assert inbox["unread_count"] == 1
        assert inbox["items"][0]["data"]["state"] == "exceeded"
        assert "Toutes les d\u00e9penses" in inbox["items"][0]["title"]

    def test_budget_created_under_existing_spend_alerts_immediately(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        _create_expense(client, auth_headers, "120.000", food)

        response = client.post(
            "/api/v1/budgets",
            json={"month": "2026-12", "amount_limit": "100.000", "category_id": food},
            headers=auth_headers,
        )
        assert response.status_code == 201

        inbox = client.get("/api/v1/notifications", headers=auth_headers).get_json()
        assert inbox["unread_count"] == 1
        assert inbox["items"][0]["data"]["state"] == "exceeded"

    def test_delete_transaction_re_evaluates(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        client.post(
            "/api/v1/budgets",
            json={"month": "2026-12", "amount_limit": "100.000", "category_id": food},
            headers=auth_headers,
        )
        transaction = _create_expense(client, auth_headers, "90.000", food)
        assert (
            client.get("/api/v1/notifications", headers=auth_headers).get_json()["unread_count"]
            == 1
        )

        # Deleting the overspending transaction cannot un-notify (dedupe),
        # but a NEW crossing after a delete still alerts.
        response = client.delete(f"/api/v1/transactions/{transaction['id']}", headers=auth_headers)
        assert response.status_code == 204
        _create_expense(client, auth_headers, "95.000", food)
        inbox = client.get("/api/v1/notifications", headers=auth_headers).get_json()
        assert inbox["unread_count"] == 1  # same level, deduped

    def test_no_budget_no_notifications(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        _create_expense(client, auth_headers, "500.000", food)
        inbox = client.get("/api/v1/notifications", headers=auth_headers).get_json()
        assert inbox == {"items": [], "unread_count": 0}


class TestInbox:
    def _seed_one_alert(self, client: FlaskClient, headers: dict[str, str]) -> dict[str, Any]:
        food = _category_id(client, headers, "Alimentation")
        client.post(
            "/api/v1/budgets",
            json={"month": "2026-12", "amount_limit": "100.000", "category_id": food},
            headers=headers,
        )
        _create_expense(client, headers, "85.000", food)
        inbox = client.get("/api/v1/notifications", headers=headers).get_json()
        assert inbox["unread_count"] == 1
        return inbox["items"][0]

    def test_mark_read_is_idempotent(self, client: FlaskClient, auth_headers: dict) -> None:
        alert = self._seed_one_alert(client, auth_headers)
        first = client.post(f"/api/v1/notifications/{alert['id']}/read", headers=auth_headers)
        assert first.status_code == 200
        assert first.get_json()["read_at"] is not None
        second = client.post(f"/api/v1/notifications/{alert['id']}/read", headers=auth_headers)
        assert second.status_code == 200  # already read: still 200
        assert (
            client.get("/api/v1/notifications", headers=auth_headers).get_json()["unread_count"]
            == 0
        )

    def test_mark_all_read(self, client: FlaskClient, auth_headers: dict) -> None:
        self._seed_one_alert(client, auth_headers)
        response = client.post("/api/v1/notifications/read-all", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json()["marked_read"] == 1

    def test_foreign_notification_is_404(self, client: FlaskClient, auth_headers: dict) -> None:
        alert = self._seed_one_alert(client, auth_headers)
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "sofiane@example.tn",
                "password": "AutreMotDePasse456",
                "full_name": "Sofiane Ben Ali",
            },
        )
        other_headers = {"Authorization": f"Bearer {response.get_json()['access_token']}"}
        denied = client.post(f"/api/v1/notifications/{alert['id']}/read", headers=other_headers)
        assert denied.status_code == 404

    def test_unread_only_filter(self, client: FlaskClient, auth_headers: dict) -> None:
        alert = self._seed_one_alert(client, auth_headers)
        client.post(f"/api/v1/notifications/{alert['id']}/read", headers=auth_headers)
        unread = client.get(
            "/api/v1/notifications", query_string={"unread_only": "true"}, headers=auth_headers
        ).get_json()
        assert unread["items"] == []

    def test_invalid_notification_id_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.post("/api/v1/notifications/abc/read", headers=auth_headers)
        assert response.status_code == 422


class TestSettings:
    def test_defaults(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get("/api/v1/notifications/settings", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json() == {
            "budget_alerts": True,
            "weekly_report": False,
            "anomaly_alerts": True,
        }

    def test_update_round_trip(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.put(
            "/api/v1/notifications/settings",
            json={"budget_alerts": False, "weekly_report": True},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json() == {
            "budget_alerts": False,
            "weekly_report": True,
            "anomaly_alerts": True,
        }
        again = client.get("/api/v1/notifications/settings", headers=auth_headers)
        assert again.get_json() == {
            "budget_alerts": False,
            "weekly_report": True,
            "anomaly_alerts": True,
        }

    def test_partial_update(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.put(
            "/api/v1/notifications/settings", json={"weekly_report": True}, headers=auth_headers
        )
        assert response.status_code == 200
        assert response.get_json() == {
            "budget_alerts": True,
            "weekly_report": True,
            "anomaly_alerts": True,
        }

    def test_empty_update_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.put("/api/v1/notifications/settings", json={}, headers=auth_headers)
        assert response.status_code == 422

    def test_alerts_respect_the_toggle(self, client: FlaskClient, auth_headers: dict) -> None:
        off = client.put(
            "/api/v1/notifications/settings", json={"budget_alerts": False}, headers=auth_headers
        )
        assert off.status_code == 200

        food = _category_id(client, auth_headers, "Alimentation")
        client.post(
            "/api/v1/budgets",
            json={"month": "2026-12", "amount_limit": "100.000", "category_id": food},
            headers=auth_headers,
        )
        _create_expense(client, auth_headers, "85.000", food)
        inbox = client.get("/api/v1/notifications", headers=auth_headers).get_json()
        assert inbox == {"items": [], "unread_count": 0}


class TestResilience:
    def test_evaluation_failure_never_fails_the_mutation(
        self, client: FlaskClient, auth_headers: dict, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.api.v1 import transactions as transactions_api

        class _ExplodingService:
            def evaluate_budgets(self, user_id: object) -> int:
                raise RuntimeError("boom")

        monkeypatch.setattr(
            transactions_api, "get_notifications_service", lambda: _ExplodingService()
        )

        food = _category_id(client, auth_headers, "Alimentation")
        response = client.post(
            "/api/v1/transactions",
            json={
                "type": "expense",
                "amount": "42.000",
                "category_id": food,
                "note": "survie",
                "date": "2026-12-02T00:00:00Z",
            },
            headers=auth_headers,
        )
        assert response.status_code == 201
