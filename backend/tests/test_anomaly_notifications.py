"""Anomaly alert tests (Task 8): notification on a flagged new expense.

The lifecycle is driven end-to-end through the public API (transaction
create), exactly like the mobile app; one test re-invokes the service
directly to prove the dedupe contract, mirroring the Sprint 8 budget-alert
test style.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from bson import ObjectId
from flask import Flask
from flask.testing import FlaskClient

WINDOW_DAYS = 180


def _days_ago(days: int) -> str:
    """ISO date ``days`` days before now (inside the detector window)."""
    moment = datetime.now(UTC) - timedelta(days=days)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _category_id(client: FlaskClient, headers: dict[str, str], name: str) -> str:
    response = client.get("/api/v1/categories", headers=headers)
    assert response.status_code == 200
    return next(str(item["id"]) for item in response.get_json()["items"] if item["name"] == name)


def _expense(
    client: FlaskClient,
    headers: dict[str, str],
    amount: str,
    category_id: str,
    *,
    days_ago: int,
    note: str = "courses",
) -> dict[str, Any]:
    response = client.post(
        "/api/v1/transactions",
        json={
            "type": "expense",
            "amount": amount,
            "category_id": category_id,
            "note": note,
            "date": _days_ago(days_ago),
        },
        headers=headers,
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def _seed_baseline(client: FlaskClient, headers: dict[str, str], category_id: str) -> None:
    """Eight ordinary expenses: the minimum baseline the detector needs."""
    amounts = ["18.500", "19.000", "20.000", "20.500", "21.000", "19.500", "20.000", "20.500"]
    for index, amount in enumerate(amounts):
        _expense(client, headers, amount, category_id, days_ago=60 - index, note="courses")


def _flagged_expense(
    client: FlaskClient, headers: dict[str, str], category_id: str
) -> dict[str, Any]:
    """A wild outlier on top of the baseline (newest expense of the window)."""
    return _expense(client, headers, "2000.000", category_id, days_ago=1, note="grosse dépense")


def _inbox(client: FlaskClient, headers: dict[str, str]) -> dict[str, Any]:
    response = client.get("/api/v1/notifications", headers=headers)
    assert response.status_code == 200
    return response.get_json()


class TestAnomalyAlerts:
    def test_flagged_expense_creates_notification(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        _seed_baseline(client, auth_headers, food)

        # The baseline itself is never flagged (fewer than 8 priors each).
        assert _inbox(client, auth_headers) == {"items": [], "unread_count": 0}

        outlier = _flagged_expense(client, auth_headers, food)
        inbox = _inbox(client, auth_headers)
        assert inbox["unread_count"] == 1

        alert = inbox["items"][0]
        assert alert["type"] == "anomaly_alert"
        assert alert["title"] == "Dépense atypique — Alimentation"
        assert "2000.000 TND" in alert["body"]
        assert "médiane habituelle est de 20.000 TND" in alert["body"]
        assert alert["read_at"] is None
        assert alert["data"]["transaction_id"] == outlier["id"]
        assert alert["data"]["category_id"] == food
        assert alert["data"]["amount"] == "2000.000"
        assert alert["data"]["median"] == "20.000"
        assert alert["data"]["sample_size"] == 8
        assert alert["data"]["z_score"] >= 3.5
        assert alert["data"]["severity"] == "high"

        # Consistency with the public detector: same transaction flagged.
        anomalies = client.get("/api/v1/ml/anomalies", headers=auth_headers).get_json()
        assert any(
            item["transaction_id"] == outlier["id"] for item in anomalies["items"]
        ), anomalies

    def test_normal_expense_creates_no_notification(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        _seed_baseline(client, auth_headers, food)
        _expense(client, auth_headers, "20.000", food, days_ago=1)
        assert _inbox(client, auth_headers) == {"items": [], "unread_count": 0}

    def test_income_is_never_checked(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        _seed_baseline(client, auth_headers, food)
        response = client.post(
            "/api/v1/transactions",
            json={
                "type": "income",
                "amount": "2000.000",
                "note": "salaire",
                "date": _days_ago(1),
            },
            headers=auth_headers,
        )
        assert response.status_code == 201
        assert _inbox(client, auth_headers) == {"items": [], "unread_count": 0}

    def test_deduplicated_on_re_evaluation(
        self, client: FlaskClient, auth_headers: dict, app: Flask, registered: dict
    ) -> None:
        from app.api.dependencies import get_notifications_service

        food = _category_id(client, auth_headers, "Alimentation")
        _seed_baseline(client, auth_headers, food)
        outlier = _flagged_expense(client, auth_headers, food)
        assert _inbox(client, auth_headers)["unread_count"] == 1

        # A replayed evaluation of the same transaction is a no-op.
        with app.app_context():
            created = get_notifications_service().evaluate_anomaly(
                user_id=ObjectId(registered["user"]["id"]),
                transaction_id=ObjectId(outlier["id"]),
            )
        assert created == 0
        assert _inbox(client, auth_headers)["unread_count"] == 1

        # A second, distinct outlier earns its own notification.
        other = _expense(client, auth_headers, "1800.000", food, days_ago=1, note="encore")
        assert other["id"] != outlier["id"]
        inbox = _inbox(client, auth_headers)
        assert inbox["unread_count"] == 2
        assert {item["data"]["transaction_id"] for item in inbox["items"]} == {
            outlier["id"],
            other["id"],
        }

    def test_respects_the_anomaly_toggle(self, client: FlaskClient, auth_headers: dict) -> None:
        off = client.put(
            "/api/v1/notifications/settings",
            json={"anomaly_alerts": False},
            headers=auth_headers,
        )
        assert off.status_code == 200
        assert off.get_json() == {
            "budget_alerts": True,
            "weekly_report": False,
            "anomaly_alerts": False,
        }

        food = _category_id(client, auth_headers, "Alimentation")
        _seed_baseline(client, auth_headers, food)
        _flagged_expense(client, auth_headers, food)
        assert _inbox(client, auth_headers) == {"items": [], "unread_count": 0}

        # Budget alerts keep their own, independent toggle (still on).
        month = datetime.now(UTC).strftime("%Y-%m")
        created = client.post(
            "/api/v1/budgets",
            json={"month": month, "amount_limit": "100.000", "category_id": food},
            headers=auth_headers,
        )
        assert created.status_code == 201
        _expense(client, auth_headers, "120.000", food, days_ago=0)
        inbox = _inbox(client, auth_headers)
        assert inbox["unread_count"] == 1
        assert inbox["items"][0]["type"] == "budget_alert"

    def test_isolated_between_users(
        self, client: FlaskClient, auth_headers: dict, second_user_headers: dict
    ) -> None:
        food_a = _category_id(client, auth_headers, "Alimentation")
        _seed_baseline(client, auth_headers, food_a)
        _flagged_expense(client, auth_headers, food_a)
        assert _inbox(client, auth_headers)["unread_count"] == 1

        # The other user's inbox stays empty...
        assert _inbox(client, second_user_headers) == {"items": [], "unread_count": 0}

        # ...and their own flagged expense alerts only them.
        food_b = _category_id(client, second_user_headers, "Alimentation")
        _seed_baseline(client, second_user_headers, food_b)
        _flagged_expense(client, second_user_headers, food_b)
        inbox_b = _inbox(client, second_user_headers)
        assert inbox_b["unread_count"] == 1
        assert inbox_b["items"][0]["type"] == "anomaly_alert"
        assert _inbox(client, auth_headers)["unread_count"] == 1

    def test_anomaly_notification_in_export(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        _seed_baseline(client, auth_headers, food)
        outlier = _flagged_expense(client, auth_headers, food)

        response = client.get("/api/v1/users/me/export", headers=auth_headers)
        assert response.status_code == 200
        export = response.get_json()
        entries = [item for item in export["notifications"] if item["type"] == "anomaly_alert"]
        assert len(entries) == 1
        assert entries[0]["dedupe_key"] == f"anomaly:{outlier['id']}"
        assert entries[0]["data"]["transaction_id"] == outlier["id"]

    def test_backdated_outside_detector_window_never_notifies(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        _seed_baseline(client, auth_headers, food)
        # 400 days ago: outside the 180-day scan window, the detector never
        # sees it (same semantics as GET /ml/anomalies).
        _expense(client, auth_headers, "2000.000", food, days_ago=400)
        assert _inbox(client, auth_headers) == {"items": [], "unread_count": 0}
