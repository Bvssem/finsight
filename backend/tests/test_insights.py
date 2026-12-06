"""ML insights endpoint tests (Phase 4): auto-label, anomalies, recommendations.

The endpoints are exercised through the API with a real MongoDB: per-user
isolation (IDOR), persistence + audit of auto-label runs, dry-run
immutability, anomaly math against seeded history and the shape/order of
recommendations. Dates are computed relative to "now" so the tests stay
inside the scan windows whenever they run.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from flask.testing import FlaskClient


def _days_ago(days: int) -> str:
    """An ISO date-time ``days`` days before now (inside every window)."""
    return (datetime.now(UTC) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _months_ago(months: int, day: int = 15) -> str:
    """An ISO date-time on day ``day`` of the month ``months`` before now."""
    now = datetime.now(UTC)
    total = now.year * 12 + (now.month - 1) - months
    year, month = divmod(total, 12)
    return f"{year:04d}-{month + 1:02d}-{day:02d}T12:00:00Z"


def _current_month() -> str:
    now = datetime.now(UTC)
    return f"{now.year:04d}-{now.month:02d}"


def _category_id(client: FlaskClient, headers: dict[str, str], name: str) -> str:
    response = client.get("/api/v1/categories", headers=headers)
    assert response.status_code == 200
    return next(str(item["id"]) for item in response.get_json()["items"] if item["name"] == name)


def _create_transaction(
    client: FlaskClient,
    headers: dict[str, str],
    *,
    amount: str,
    date: str,
    category_id: str | None = None,
    note: str | None = None,
    type_: str = "expense",
) -> str:
    payload: dict[str, Any] = {
        "type": type_,
        "amount": amount,
        "date": date,
    }
    if category_id is not None:
        payload["category_id"] = category_id
    if note is not None:
        payload["note"] = note
    response = client.post("/api/v1/transactions", json=payload, headers=headers)
    assert response.status_code == 201, response.get_json()
    return str(response.get_json()["id"])


def _train_food_and_transport(
    client: FlaskClient, headers: dict[str, str], food: str, transport: str
) -> None:
    """5 labelled expenses for food, 2 for transport (both classes usable)."""
    for note in ("courses carrefour", "courses monoprix", "carrefour market"):
        _create_transaction(
            client, headers, amount="30.000", date=_days_ago(100), category_id=food, note=note
        )
    for note in ("essence total", "essence shell"):
        _create_transaction(
            client, headers, amount="60.000", date=_days_ago(99), category_id=transport, note=note
        )
    # A fifth food sample (needed: ML_MIN_TRAINING_SAMPLES = 5 overall).
    _create_transaction(
        client,
        headers,
        amount="25.000",
        date=_days_ago(98),
        category_id=food,
        note="supermarché carrefour",
    )


class TestAutoLabelEndpoint:
    def test_requires_auth(self, client: FlaskClient) -> None:
        assert client.post("/api/v1/ml/auto-label").status_code == 401

    def test_untrained_returns_zero(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.post("/api/v1/ml/auto-label", headers=auth_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["trained"] is False
        assert body["candidates"] == 0
        assert body["labeled"] == 0
        assert body["items"] == []
        assert body["average_confidence"] is None

    def test_labels_and_persists(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        transport = _category_id(client, auth_headers, "Transport")
        _train_food_and_transport(client, auth_headers, food, transport)

        unlabeled = _create_transaction(
            client, auth_headers, amount="42.000", date=_days_ago(10), note="courses carrefour"
        )

        response = client.post("/api/v1/ml/auto-label", headers=auth_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["trained"] is True
        assert body["candidates"] == 1
        assert body["labeled"] == 1
        assert body["skipped"] == 0
        assert body["average_confidence"] is not None
        assert body["items"][0]["transaction_id"] == unlabeled
        assert body["items"][0]["category_id"] == food
        assert body["items"][0]["category_name"] == "Alimentation"
        assert 0.6 <= body["items"][0]["confidence"] <= 1.0

        # The assignment is persisted on the transaction.
        detail = client.get(f"/api/v1/transactions/{unlabeled}", headers=auth_headers)
        assert detail.status_code == 200
        assert detail.get_json()["category"]["id"] == food

    def test_untrained_type_is_skipped(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        transport = _category_id(client, auth_headers, "Transport")
        _train_food_and_transport(client, auth_headers, food, transport)

        # Income candidate: no income model (no income history) -> skipped.
        _create_transaction(
            client,
            auth_headers,
            amount="900.000",
            date=_days_ago(10),
            note="virement spécial",
            type_="income",
        )

        response = client.post("/api/v1/ml/auto-label", headers=auth_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["candidates"] == 1
        assert body["labeled"] == 0
        assert body["skipped"] == 1

    def test_dry_run_previews_without_persisting(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        transport = _category_id(client, auth_headers, "Transport")
        _train_food_and_transport(client, auth_headers, food, transport)

        unlabeled = _create_transaction(
            client, auth_headers, amount="42.000", date=_days_ago(10), note="courses carrefour"
        )

        response = client.post(
            "/api/v1/ml/auto-label", json={"dry_run": True}, headers=auth_headers
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["labeled"] == 1  # previewed...

        # ...but nothing was written.
        detail = client.get(f"/api/v1/transactions/{unlabeled}", headers=auth_headers)
        assert detail.get_json()["category"] is None

    def test_apply_is_audited_dry_run_is_not(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        from pymongo import MongoClient

        food = _category_id(client, auth_headers, "Alimentation")
        transport = _category_id(client, auth_headers, "Transport")
        _train_food_and_transport(client, auth_headers, food, transport)
        _create_transaction(
            client, auth_headers, amount="42.000", date=_days_ago(10), note="courses carrefour"
        )

        client.post("/api/v1/ml/auto-label", json={"dry_run": True}, headers=auth_headers)
        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        assert db.audit_logs.count_documents({"action": "ml.auto_label"}) == 0

        client.post("/api/v1/ml/auto-label", headers=auth_headers)
        entries = list(db.audit_logs.find({"action": "ml.auto_label"}))
        assert len(entries) == 1
        assert entries[0]["details"]["labeled"] == 1
        assert entries[0]["details"]["candidates"] == 1

    def test_no_cross_user_labeling(
        self, client: FlaskClient, auth_headers: dict, second_user_headers: dict
    ) -> None:
        # Sofiane trains his own model and has an unlabeled transaction.
        sofiane_food = _category_id(client, second_user_headers, "Alimentation")
        sofiane_transport = _category_id(client, second_user_headers, "Transport")
        _train_food_and_transport(client, second_user_headers, sofiane_food, sofiane_transport)
        sofiane_unlabeled = _create_transaction(
            client,
            second_user_headers,
            amount="42.000",
            date=_days_ago(10),
            note="courses carrefour",
        )

        # Claire (no history at all) runs auto-label: nothing happens,
        # and Sofiane's transaction is untouched.
        response = client.post("/api/v1/ml/auto-label", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json()["labeled"] == 0

        detail = client.get(
            f"/api/v1/transactions/{sofiane_unlabeled}", headers=second_user_headers
        )
        assert detail.get_json()["category"] is None

    def test_invalid_body_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.post(
            "/api/v1/ml/auto-label", json={"dry_run": "maybe"}, headers=auth_headers
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "validation_error"


class TestAnomaliesEndpoint:
    def test_requires_auth(self, client: FlaskClient) -> None:
        assert client.get("/api/v1/ml/anomalies").status_code == 401

    def test_empty_history(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get("/api/v1/ml/anomalies", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json() == {"window_days": 180, "scanned": 0, "items": []}

    def test_flags_category_outlier(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        for index in range(8):
            _create_transaction(
                client,
                auth_headers,
                amount="30.000",
                date=_days_ago(60 - index),
                category_id=food,
                note="courses",
            )
        outlier = _create_transaction(
            client,
            auth_headers,
            amount="500.000",
            date=_days_ago(5),
            category_id=food,
            note="grosse courses",
        )
        # A normal later expense: must NOT be flagged.
        _create_transaction(
            client, auth_headers, amount="32.000", date=_days_ago(4), category_id=food
        )

        response = client.get("/api/v1/ml/anomalies", headers=auth_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["scanned"] == 10
        assert len(body["items"]) == 1
        item = body["items"][0]
        assert item["transaction_id"] == outlier
        assert item["category_name"] == "Alimentation"
        assert item["amount"] == "500.000"
        assert item["median"] == "30.000"
        assert item["sample_size"] == 8
        assert item["z_score"] >= 3.5
        assert item["severity"] == "high"

    def test_idor_isolation(
        self, client: FlaskClient, auth_headers: dict, second_user_headers: dict
    ) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        for index in range(8):
            _create_transaction(
                client,
                auth_headers,
                amount="30.000",
                date=_days_ago(60 - index),
                category_id=food,
            )
        _create_transaction(
            client, auth_headers, amount="500.000", date=_days_ago(5), category_id=food
        )

        # Sofiane sees none of Claire's expenses.
        response = client.get("/api/v1/ml/anomalies", headers=second_user_headers)
        assert response.status_code == 200
        assert response.get_json()["scanned"] == 0
        assert response.get_json()["items"] == []

    def test_uncategorized_bucket_is_scored(self, client: FlaskClient, auth_headers: dict) -> None:
        for index in range(8):
            _create_transaction(
                client, auth_headers, amount="25.000", date=_days_ago(60 - index)
            )
        _create_transaction(client, auth_headers, amount="400.000", date=_days_ago(5))

        response = client.get("/api/v1/ml/anomalies", headers=auth_headers)
        items = response.get_json()["items"]
        assert len(items) == 1
        assert items[0]["category_id"] is None
        assert items[0]["category_name"] is None

    def test_days_validation(self, client: FlaskClient, auth_headers: dict) -> None:
        assert (
            client.get(
                "/api/v1/ml/anomalies", query_string={"days": "6"}, headers=auth_headers
            ).status_code
            == 422
        )
        assert (
            client.get(
                "/api/v1/ml/anomalies", query_string={"days": "abc"}, headers=auth_headers
            ).status_code
            == 422
        )
        response = client.get(
            "/api/v1/ml/anomalies", query_string={"days": "90"}, headers=auth_headers
        )
        assert response.status_code == 200
        assert response.get_json()["window_days"] == 90


class TestRecommendationsEndpoint:
    def test_requires_auth(self, client: FlaskClient) -> None:
        assert client.get("/api/v1/ml/recommendations").status_code == 401

    def test_empty_history(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get("/api/v1/ml/recommendations", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json() == {"items": []}

    def test_budget_overrun_risk(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        response = client.post(
            "/api/v1/budgets",
            json={"month": _current_month(), "amount_limit": "50.000", "category_id": food},
            headers=auth_headers,
        )
        assert response.status_code == 201, response.get_json()

        # 100 TND spent this month against a 50 TND budget: a risk on any
        # day of the month (projection >= spent > budget).
        _create_transaction(
            client, auth_headers, amount="60.000", date=_days_ago(2), category_id=food
        )
        _create_transaction(
            client, auth_headers, amount="40.000", date=_days_ago(1), category_id=food
        )

        body = client.get("/api/v1/ml/recommendations", headers=auth_headers).get_json()
        kinds = [item["kind"] for item in body["items"]]
        assert "budget_overrun_risk" in kinds
        risk = next(item for item in body["items"] if item["kind"] == "budget_overrun_risk")
        assert risk["category_name"] == "Alimentation"
        assert risk["budget"] == "50.000"
        assert risk["spent"] == "100.000"
        assert float(risk["projection"]) > 100.0

    def test_recurring_expense(self, client: FlaskClient, auth_headers: dict) -> None:
        for days in (65, 35, 5):
            _create_transaction(
                client,
                auth_headers,
                amount="45.000",
                date=_days_ago(days),
                note="Netflix abonnement",
            )

        body = client.get("/api/v1/ml/recommendations", headers=auth_headers).get_json()
        recurring = [item for item in body["items"] if item["kind"] == "recurring_expense"]
        assert len(recurring) == 1
        assert recurring[0]["note"] == "Netflix abonnement"
        assert recurring[0]["amount"] == "45.000"
        assert recurring[0]["occurrences"] == 3

    def test_budget_suggestion_and_savings_hint(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        transport = _category_id(client, auth_headers, "Transport")

        # Food: 3 stable months (top category -> savings hint).
        for months in (2, 1, 0):
            _create_transaction(
                client, auth_headers, amount="300.000", date=_months_ago(months), category_id=food
            )
        # Transport: 2 of the last 3 months, unbudgeted -> suggestion.
        for months in (1, 0):
            _create_transaction(
                client,
                auth_headers,
                amount="100.000",
                date=_months_ago(months),
                category_id=transport,
            )

        body = client.get("/api/v1/ml/recommendations", headers=auth_headers).get_json()
        kinds = {item["kind"] for item in body["items"]}
        assert "budget_suggestion" in kinds
        assert "savings_hint" in kinds

        suggestions = [item for item in body["items"] if item["kind"] == "budget_suggestion"]
        # Both unbudgeted categories earn a suggestion, ranked by amount:
        # Alimentation (300/mo) before Transport (100/mo).
        assert [item["category_name"] for item in suggestions] == ["Alimentation", "Transport"]
        suggestion = next(
            item for item in suggestions if item["category_name"] == "Transport"
        )
        assert suggestion["amount"] == "100.000"
        assert suggestion["months_present"] == 2

        hint = next(item for item in body["items"] if item["kind"] == "savings_hint")
        assert hint["category_name"] == "Alimentation"
        assert hint["amount"] == "60.000"  # 20 % of 300.000

    def test_risk_ordered_first_and_capped(self, client: FlaskClient, auth_headers: dict) -> None:
        from app.constants import ML_MAX_RECOMMENDATIONS

        food = _category_id(client, auth_headers, "Alimentation")
        transport = _category_id(client, auth_headers, "Transport")

        for name, budget, spend in (
            ("Alimentation", "50.000", "200.000"),
            ("Transport", "30.000", "150.000"),
        ):
            category = food if name == "Alimentation" else transport
            response = client.post(
                "/api/v1/budgets",
                json={
                    "month": _current_month(),
                    "amount_limit": budget,
                    "category_id": category,
                },
                headers=auth_headers,
            )
            assert response.status_code == 201
            _create_transaction(
                client, auth_headers, amount=spend, date=_days_ago(1), category_id=category
            )

        body = client.get("/api/v1/ml/recommendations", headers=auth_headers).get_json()
        items = body["items"]
        assert len(items) <= ML_MAX_RECOMMENDATIONS
        if len(items) > 1:
            assert items[0]["kind"] == "budget_overrun_risk"
