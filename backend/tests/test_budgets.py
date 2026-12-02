"""Budgets API tests: CRUD, TND limits, month window, progress, IDOR, audit."""

from __future__ import annotations

from datetime import UTC, datetime

from flask import Flask
from flask.testing import FlaskClient

BUDGET = {
    "month": None,  # filled dynamically: the current UTC month
    "amount_limit": "500.000",
}


def _month_key(offset: int = 0) -> str:
    """The current UTC month shifted by ``offset`` months, as "YYYY-MM"."""
    now = datetime.now(UTC)
    total = now.year * 12 + (now.month - 1) + offset
    year, mon = divmod(total, 12)
    return f"{year:04d}-{mon + 1:02d}"


def _month_day(day: int) -> str:
    """An ISO date-time inside the current month (day 1-28 is always valid)."""
    now = datetime.now(UTC)
    return f"{now.year:04d}-{now.month:02d}-{day:02d}T00:00:00Z"


def _budget_payload(**overrides) -> dict:
    payload = {**BUDGET, "month": _month_key(), **overrides}
    return {key: value for key, value in payload.items() if value is not None}


def _create_budget(client: FlaskClient, headers: dict[str, str], **overrides):
    return client.post("/api/v1/budgets", json=_budget_payload(**overrides), headers=headers)


def _category_id_by_name(client: FlaskClient, headers: dict[str, str], name: str) -> str:
    listing = client.get(
        "/api/v1/categories", query_string={"kind": "expense"}, headers=headers
    ).get_json()
    return next(item["id"] for item in listing["items"] if item["name"] == name)


def _create_transaction(
    client: FlaskClient,
    headers: dict[str, str],
    *,
    amount: str = "125.500",
    category_id: str | None = None,
    date: str | None = None,
    type_: str = "expense",
):
    payload = {
        "type": type_,
        "amount": amount,
        "date": date or _month_day(5),
        "category_id": category_id,
    }
    return client.post("/api/v1/transactions", json=payload, headers=headers)


class TestCreateBudget:
    def test_create_category_budget(self, client: FlaskClient, auth_headers: dict[str, str]):
        category_id = _category_id_by_name(client, auth_headers, "Alimentation")
        response = _create_budget(client, auth_headers, category_id=category_id)
        assert response.status_code == 201
        body = response.get_json()
        assert body["month"] == _month_key()
        assert body["category"]["id"] == category_id
        assert body["category"]["name"] == "Alimentation"
        assert body["amount_limit"] == "500.000"
        assert body["alert_threshold"] == 80  # default
        assert body["spent"] == "0.000"
        assert body["remaining"] == "500.000"
        assert body["percentage"] == 0.0
        assert body["state"] == "ok"
        assert body["version"] == 1

    def test_create_total_budget_without_category(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        response = _create_budget(client, auth_headers, category_id=None)
        assert response.status_code == 201
        body = response.get_json()
        assert body["category"] is None

    def test_create_progress_reflects_existing_transactions(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        category_id = _category_id_by_name(client, auth_headers, "Alimentation")
        _create_transaction(client, auth_headers, amount="250.500", category_id=category_id)
        response = _create_budget(client, auth_headers, category_id=category_id)
        assert response.status_code == 201
        body = response.get_json()
        assert body["spent"] == "250.500"
        assert body["remaining"] == "249.500"
        assert body["state"] == "ok"  # 50.1% < 80%

    def test_requires_authentication(self, client: FlaskClient):
        assert client.get("/api/v1/budgets").status_code == 401
        assert _create_budget(client, {}).status_code == 401

    def test_non_positive_limit_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert _create_budget(client, auth_headers, amount_limit="0").status_code == 422
        assert _create_budget(client, auth_headers, amount_limit="-3").status_code == 422

    def test_more_than_three_decimals_rejected(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        assert _create_budget(client, auth_headers, amount_limit="10.2345").status_code == 422

    def test_amount_above_maximum_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert _create_budget(client, auth_headers, amount_limit="1000000000").status_code == 422

    def test_alert_threshold_bounds(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert _create_budget(client, auth_headers, alert_threshold=0).status_code == 422
        assert _create_budget(client, auth_headers, alert_threshold=101).status_code == 422
        assert _create_budget(client, auth_headers, alert_threshold=1).status_code == 201
        # Different month: a second total budget for the same month would 409.
        assert (
            _create_budget(
                client, auth_headers, alert_threshold=100, month=_month_key(1)
            ).status_code
            == 201
        )

    def test_invalid_month_format_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert _create_budget(client, auth_headers, month="2026-13").status_code == 422
        assert _create_budget(client, auth_headers, month="2026-1").status_code == 422
        assert _create_budget(client, auth_headers, month="2026/12").status_code == 422
        assert _create_budget(client, auth_headers, month="décembre").status_code == 422

    def test_month_outside_window_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert _create_budget(client, auth_headers, month=_month_key(-25)).status_code == 422
        assert _create_budget(client, auth_headers, month=_month_key(13)).status_code == 422

    def test_month_window_boundaries_accepted(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        assert _create_budget(client, auth_headers, month=_month_key(-24)).status_code == 201
        assert _create_budget(client, auth_headers, month=_month_key(12)).status_code == 201

    def test_unknown_category_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _create_budget(client, auth_headers, category_id="64b000000000000000000000")
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "category_not_found"

    def test_foreign_category_rejected(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        foreign_category = _category_id_by_name(client, second_user_headers, "Alimentation")
        response = _create_budget(client, auth_headers, category_id=foreign_category)
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "category_not_found"

    def test_income_category_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        listing = client.get(
            "/api/v1/categories", query_string={"kind": "income"}, headers=auth_headers
        ).get_json()
        income_category = listing["items"][0]["id"]
        response = _create_budget(client, auth_headers, category_id=income_category)
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "category_kind_mismatch"

    def test_duplicate_budget_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        category_id = _category_id_by_name(client, auth_headers, "Alimentation")
        assert _create_budget(client, auth_headers, category_id=category_id).status_code == 201
        response = _create_budget(client, auth_headers, category_id=category_id)
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "budget_exists"

    def test_duplicate_total_budget_rejected(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        assert _create_budget(client, auth_headers, category_id=None).status_code == 201
        assert _create_budget(client, auth_headers, category_id=None).status_code == 409

    def test_same_category_other_month_allowed(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        category_id = _category_id_by_name(client, auth_headers, "Alimentation")
        assert _create_budget(client, auth_headers, category_id=category_id).status_code == 201
        response = _create_budget(
            client, auth_headers, category_id=category_id, month=_month_key(1)
        )
        assert response.status_code == 201

    def test_malformed_category_id_rejected(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        assert _create_budget(client, auth_headers, category_id="not-an-id").status_code == 422


class TestListBudgets:
    def test_default_month_is_current(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert _create_budget(client, auth_headers).status_code == 201
        response = client.get("/api/v1/budgets", headers=auth_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["month"] == _month_key()
        assert len(body["items"]) == 1

    def test_explicit_month_filter(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert _create_budget(client, auth_headers, month=_month_key(-1)).status_code == 201
        listing = client.get(
            "/api/v1/budgets", query_string={"month": _month_key(-1)}, headers=auth_headers
        ).get_json()
        assert len(listing["items"]) == 1
        current = client.get(
            "/api/v1/budgets", query_string={"month": _month_key()}, headers=auth_headers
        ).get_json()
        assert current["items"] == []

    def test_total_budget_first_then_categories_by_name(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        transport = _category_id_by_name(client, auth_headers, "Transport")
        alimentation = _category_id_by_name(client, auth_headers, "Alimentation")
        _create_budget(client, auth_headers, category_id=transport)
        _create_budget(client, auth_headers, category_id=alimentation)
        _create_budget(client, auth_headers, category_id=None)

        items = client.get("/api/v1/budgets", headers=auth_headers).get_json()["items"]
        assert [item["category"] is None for item in items] == [True, False, False]
        assert [item["category"]["name"] for item in items[1:]] == ["Alimentation", "Transport"]

    def test_invalid_month_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get(
            "/api/v1/budgets", query_string={"month": "2026-13"}, headers=auth_headers
        )
        assert response.status_code == 422

    def test_lists_are_user_scoped(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        assert _create_budget(client, auth_headers).status_code == 201
        other = client.get("/api/v1/budgets", headers=second_user_headers).get_json()
        assert other["items"] == []


class TestProgress:
    def _budget_with_spend(
        self,
        client: FlaskClient,
        headers: dict[str, str],
        *,
        limit: str,
        spent: str,
        threshold: int = 80,
        category_id: str | None = None,
        date: str | None = None,
    ):
        if spent != "0.000":
            created = _create_transaction(
                client, headers, amount=spent, category_id=category_id, date=date
            )
            assert created.status_code == 201, created.get_json()
        response = _create_budget(
            client,
            headers,
            category_id=category_id,
            amount_limit=limit,
            alert_threshold=threshold,
        )
        assert response.status_code == 201, response.get_json()
        return response.get_json()

    def test_state_ok_below_threshold(self, client: FlaskClient, auth_headers: dict[str, str]):
        body = self._budget_with_spend(client, auth_headers, limit="500.000", spent="250.000")
        assert body["percentage"] == 0.5
        assert body["state"] == "ok"

    def test_state_warning_at_threshold(self, client: FlaskClient, auth_headers: dict[str, str]):
        body = self._budget_with_spend(
            client, auth_headers, limit="500.000", spent="400.000"
        )  # exactly 80%
        assert body["state"] == "warning"

    def test_state_exceeded_at_limit(self, client: FlaskClient, auth_headers: dict[str, str]):
        body = self._budget_with_spend(client, auth_headers, limit="500.000", spent="500.000")
        assert body["state"] == "exceeded"
        assert body["remaining"] == "0.000"
        assert body["percentage"] == 1.0

    def test_overspent_budget(self, client: FlaskClient, auth_headers: dict[str, str]):
        body = self._budget_with_spend(client, auth_headers, limit="400.000", spent="500.000")
        assert body["state"] == "exceeded"
        assert body["remaining"] == "-100.000"
        assert body["percentage"] == 1.25

    def test_custom_threshold_honored(self, client: FlaskClient, auth_headers: dict[str, str]):
        body = self._budget_with_spend(
            client, auth_headers, limit="500.000", spent="300.000", threshold=50
        )
        assert body["state"] == "warning"  # 60% >= 50%

    def test_income_and_other_months_excluded(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        body = self._budget_with_spend(
            client,
            auth_headers,
            limit="500.000",
            spent="200.000",
            date=_month_day(10),
        )
        # Income transaction (excluded) and an expense in the previous month.
        _create_transaction(client, auth_headers, amount="900.000", type_="income")
        _create_transaction(
            client,
            auth_headers,
            amount="800.000",
            date=_previous_month_day(client, auth_headers),
        )
        refreshed = client.get(f"/api/v1/budgets/{body['id']}", headers=auth_headers).get_json()
        assert refreshed["spent"] == "200.000"

    def test_uncategorized_expenses_count_only_for_total_budget(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _create_transaction(client, auth_headers, amount="150.000")  # no category
        category_id = _category_id_by_name(client, auth_headers, "Alimentation")
        _create_transaction(client, auth_headers, amount="100.000", category_id=category_id)

        category_budget = _create_budget(client, auth_headers, category_id=category_id).get_json()
        total_budget = _create_budget(client, auth_headers, category_id=None).get_json()
        assert category_budget["spent"] == "100.000"
        assert total_budget["spent"] == "250.000"


def _previous_month_day(client: FlaskClient, headers: dict[str, str]) -> str:
    """An ISO date in the month before the current one."""
    now = datetime.now(UTC)
    total = now.year * 12 + (now.month - 1) - 1
    year, mon = divmod(total, 12)
    return f"{year:04d}-{mon + 1:02d}-05T00:00:00Z"


class TestGetBudget:
    def test_get_own_budget(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = _create_budget(client, auth_headers).get_json()
        response = client.get(f"/api/v1/budgets/{created['id']}", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json()["id"] == created["id"]

    def test_get_other_users_budget_404(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        created = _create_budget(client, auth_headers).get_json()
        response = client.get(f"/api/v1/budgets/{created['id']}", headers=second_user_headers)
        assert response.status_code == 404

    def test_get_unknown_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get("/api/v1/budgets/64b000000000000000000000", headers=auth_headers)
        assert response.status_code == 404

    def test_get_malformed_id_422(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get("/api/v1/budgets/not-an-id", headers=auth_headers)
        assert response.status_code == 422


class TestUpdateBudget:
    def test_update_amount_limit(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = _create_budget(client, auth_headers).get_json()
        response = client.patch(
            f"/api/v1/budgets/{created['id']}",
            json={"amount_limit": "650.000"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["amount_limit"] == "650.000"
        assert body["version"] == 2

    def test_update_alert_threshold(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = _create_budget(client, auth_headers).get_json()
        response = client.patch(
            f"/api/v1/budgets/{created['id']}",
            json={"alert_threshold": 90},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["alert_threshold"] == 90

    def test_invalid_threshold_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = _create_budget(client, auth_headers).get_json()
        response = client.patch(
            f"/api/v1/budgets/{created['id']}",
            json={"alert_threshold": 0},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_update_requires_a_field(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = _create_budget(client, auth_headers).get_json()
        response = client.patch(f"/api/v1/budgets/{created['id']}", json={}, headers=auth_headers)
        assert response.status_code == 422

    def test_update_other_users_budget_404(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        created = _create_budget(client, auth_headers).get_json()
        response = client.patch(
            f"/api/v1/budgets/{created['id']}",
            json={"amount_limit": "1.000"},
            headers=second_user_headers,
        )
        assert response.status_code == 404


class TestDeleteBudget:
    def test_delete_then_get_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = _create_budget(client, auth_headers).get_json()
        assert (
            client.delete(f"/api/v1/budgets/{created['id']}", headers=auth_headers).status_code
            == 204
        )
        assert (
            client.get(f"/api/v1/budgets/{created['id']}", headers=auth_headers).status_code == 404
        )

    def test_delete_other_users_budget_404(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        created = _create_budget(client, auth_headers).get_json()
        response = client.delete(f"/api/v1/budgets/{created['id']}", headers=second_user_headers)
        assert response.status_code == 404


class TestCategoryProtection:
    def test_category_with_budget_cannot_be_deleted(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        category_id = _category_id_by_name(client, auth_headers, "Alimentation")
        assert _create_budget(client, auth_headers, category_id=category_id).status_code == 201

        response = client.delete(f"/api/v1/categories/{category_id}", headers=auth_headers)
        assert response.status_code == 409
        details = response.get_json()["error"]["details"]
        assert details == {"transaction_count": 0, "budget_count": 1}

    def test_category_deletable_after_budget_removal(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        category_id = _category_id_by_name(client, auth_headers, "Alimentation")
        created = _create_budget(client, auth_headers, category_id=category_id).get_json()
        assert (
            client.delete(f"/api/v1/budgets/{created['id']}", headers=auth_headers).status_code
            == 204
        )
        assert (
            client.delete(f"/api/v1/categories/{category_id}", headers=auth_headers).status_code
            == 204
        )


class TestAuditTrail:
    def test_crud_actions_are_audited(
        self, app: Flask, client: FlaskClient, auth_headers: dict[str, str]
    ):
        created = _create_budget(client, auth_headers).get_json()
        client.patch(
            f"/api/v1/budgets/{created['id']}",
            json={"amount_limit": "650.000"},
            headers=auth_headers,
        )
        client.delete(f"/api/v1/budgets/{created['id']}", headers=auth_headers)

        actions = {
            entry["action"]
            for entry in app.extensions["mongo"]["db"]["audit_logs"].find(
                {"action": {"$regex": "^budget\\."}}
            )
        }
        assert {"budget.create", "budget.update", "budget.delete"} <= actions
