"""Statistics API tests: totals, category breakdown, monthly trend, IDOR."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from flask.testing import FlaskClient


def _now() -> datetime:
    return datetime.now(UTC)


def _shift(year: int, month: int, delta: int) -> tuple[int, int]:
    total = year * 12 + (month - 1) + delta
    return total // 12, total % 12 + 1


def _iso(year: int, month: int, day: int = 15, hour: int = 10) -> str:
    return f"{year:04d}-{month:02d}-{day:02d}T{hour:02d}:00:00Z"


def _create(
    client: FlaskClient,
    headers: dict[str, str],
    *,
    type: str,
    amount: str,
    date: str,
    category_id: str | None = None,
):
    payload: dict[str, Any] = {"type": type, "amount": amount, "date": date}
    if category_id is not None:
        payload["category_id"] = category_id
    response = client.post("/api/v1/transactions", json=payload, headers=headers)
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def _category_id_by_name(client: FlaskClient, headers: dict[str, str], name: str) -> str:
    listing = client.get("/api/v1/categories", headers=headers).get_json()
    for category in listing["items"]:
        if category["name"] == name:
            return category["id"]
    raise AssertionError(f"default category {name!r} not found")


def _summary(client: FlaskClient, headers: dict[str, str], **params) -> Any:
    return client.get("/api/v1/stats/summary", query_string=params, headers=headers)


class TestSummaryAccess:
    def test_requires_authentication(self, client: FlaskClient):
        assert client.get("/api/v1/stats/summary").status_code == 401

    def test_invalid_token_rejected(self, client: FlaskClient):
        headers = {"Authorization": "Bearer not-a-jwt"}
        assert _summary(client, headers).status_code == 401


class TestEmptySummary:
    def test_new_account_returns_zeroes(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _summary(client, auth_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["currency"] == "TND"
        assert body["months"] == 6
        assert body["totals"] == {"income": "0.000", "expense": "0.000", "balance": "0.000"}
        assert body["by_category"] == {"income": [], "expense": []}
        assert len(body["monthly"]) == 6
        for point in body["monthly"]:
            assert point["income"] == "0.000"
            assert point["expense"] == "0.000"
            assert point["balance"] == "0.000"

    def test_default_window_is_last_six_calendar_months(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        body = _summary(client, auth_headers).get_json()
        now = _now()
        first_year, first_month = _shift(now.year, now.month, -5)
        assert body["monthly"][0]["month"] == f"{first_year:04d}-{first_month:02d}"
        assert body["monthly"][-1]["month"] == f"{now.year:04d}-{now.month:02d}"
        assert body["period"]["date_from"] == _iso(first_year, first_month, day=1, hour=0)
        end_year, end_month = _shift(now.year, now.month, 1)
        assert body["period"]["date_to"] == _iso(end_year, end_month, day=1, hour=0)

    def test_months_one_returns_single_point(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        body = _summary(client, auth_headers, months=1).get_json()
        assert body["months"] == 1
        assert len(body["monthly"]) == 1
        now = _now()
        assert body["monthly"][0]["month"] == f"{now.year:04d}-{now.month:02d}"


class TestValidation:
    def test_months_below_one_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _summary(client, auth_headers, months=0)
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "validation_error"

    def test_months_above_twelve_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert _summary(client, auth_headers, months=13).status_code == 422

    def test_months_not_an_integer_rejected(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        assert _summary(client, auth_headers, months="beaucoup").status_code == 422


class TestTotals:
    def test_sums_income_and_expense_exactly(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        now = _now()
        _create(
            client, auth_headers, type="income", amount="800.001", date=_iso(now.year, now.month)
        )
        _create(
            client, auth_headers, type="income", amount="400.002", date=_iso(now.year, now.month)
        )
        _create(
            client, auth_headers, type="expense", amount="125.500", date=_iso(now.year, now.month)
        )
        _create(
            client, auth_headers, type="expense", amount="10.250", date=_iso(now.year, now.month)
        )
        _create(
            client, auth_headers, type="expense", amount="0.001", date=_iso(now.year, now.month)
        )

        body = _summary(client, auth_headers, months=1).get_json()
        assert body["totals"]["income"] == "1200.003"
        assert body["totals"]["expense"] == "135.751"
        assert body["totals"]["balance"] == "1064.252"

    def test_balance_can_be_negative(self, client: FlaskClient, auth_headers: dict[str, str]):
        now = _now()
        _create(
            client, auth_headers, type="income", amount="100.000", date=_iso(now.year, now.month)
        )
        _create(
            client, auth_headers, type="expense", amount="135.751", date=_iso(now.year, now.month)
        )

        body = _summary(client, auth_headers, months=1).get_json()
        assert body["totals"]["balance"] == "-35.751"


class TestCategoryBreakdown:
    def test_expense_buckets_sorted_desc_with_share(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        now = _now()
        food = _category_id_by_name(client, auth_headers, "Alimentation")
        transport = _category_id_by_name(client, auth_headers, "Transport")
        _create(
            client,
            auth_headers,
            type="expense",
            amount="80.000",
            date=_iso(now.year, now.month),
            category_id=food,
        )
        _create(
            client,
            auth_headers,
            type="expense",
            amount="20.000",
            date=_iso(now.year, now.month),
            category_id=food,
        )
        _create(
            client,
            auth_headers,
            type="expense",
            amount="25.000",
            date=_iso(now.year, now.month),
            category_id=transport,
        )

        body = _summary(client, auth_headers, months=1).get_json()
        buckets = body["by_category"]["expense"]
        assert [bucket["name"] for bucket in buckets] == ["Alimentation", "Transport"]
        assert buckets[0]["total"] == "100.000"
        assert buckets[0]["count"] == 2
        assert buckets[0]["share"] == 0.8
        assert buckets[1]["total"] == "25.000"
        assert buckets[1]["count"] == 1
        assert buckets[1]["share"] == 0.2

    def test_uncategorized_bucket(self, client: FlaskClient, auth_headers: dict[str, str]):
        now = _now()
        _create(
            client, auth_headers, type="expense", amount="50.000", date=_iso(now.year, now.month)
        )

        body = _summary(client, auth_headers, months=1).get_json()
        buckets = body["by_category"]["expense"]
        assert len(buckets) == 1
        assert buckets[0]["category_id"] is None
        assert buckets[0]["name"] == "Sans catégorie"
        assert buckets[0]["share"] == 1.0

    def test_income_and_expense_buckets_separated(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        now = _now()
        salary = _category_id_by_name(client, auth_headers, "Salaire")
        food = _category_id_by_name(client, auth_headers, "Alimentation")
        _create(
            client,
            auth_headers,
            type="income",
            amount="1500.000",
            date=_iso(now.year, now.month),
            category_id=salary,
        )
        _create(
            client,
            auth_headers,
            type="expense",
            amount="60.000",
            date=_iso(now.year, now.month),
            category_id=food,
        )

        body = _summary(client, auth_headers, months=1).get_json()
        assert [bucket["name"] for bucket in body["by_category"]["income"]] == ["Salaire"]
        assert [bucket["name"] for bucket in body["by_category"]["expense"]] == ["Alimentation"]

    def test_bucket_carries_category_color(self, client: FlaskClient, auth_headers: dict[str, str]):
        now = _now()
        food = _category_id_by_name(client, auth_headers, "Alimentation")
        _create(
            client,
            auth_headers,
            type="expense",
            amount="10.000",
            date=_iso(now.year, now.month),
            category_id=food,
        )

        body = _summary(client, auth_headers, months=1).get_json()
        assert body["by_category"]["expense"][0]["color"] == "#F59E0B"


class TestMonthlySeries:
    def test_empty_months_filled_with_zeroes(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        now = _now()
        _create(
            client, auth_headers, type="expense", amount="70.000", date=_iso(now.year, now.month)
        )

        body = _summary(client, auth_headers, months=6).get_json()
        assert len(body["monthly"]) == 6
        for point in body["monthly"][:-1]:
            assert point["expense"] == "0.000"
        assert body["monthly"][-1]["expense"] == "70.000"
        assert body["monthly"][-1]["balance"] == "-70.000"

    def test_multiple_months_aggregated(self, client: FlaskClient, auth_headers: dict[str, str]):
        now = _now()
        old_year, old_month = _shift(now.year, now.month, -5)
        _create(
            client,
            auth_headers,
            type="expense",
            amount="10.000",
            date=_iso(old_year, old_month),
        )
        _create(
            client, auth_headers, type="income", amount="90.000", date=_iso(now.year, now.month)
        )

        body = _summary(client, auth_headers, months=6).get_json()
        assert body["monthly"][0]["expense"] == "10.000"
        assert body["monthly"][0]["balance"] == "-10.000"
        for point in body["monthly"][1:-1]:
            assert point["income"] == "0.000"
        assert body["monthly"][-1]["income"] == "90.000"
        assert body["monthly"][-1]["balance"] == "90.000"

    def test_transaction_before_window_excluded(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        now = _now()
        old_year, old_month = _shift(now.year, now.month, -7)
        _create(
            client,
            auth_headers,
            type="expense",
            amount="999.000",
            date=_iso(old_year, old_month),
        )

        body = _summary(client, auth_headers, months=6).get_json()
        assert body["totals"]["expense"] == "0.000"
        assert all(point["expense"] == "0.000" for point in body["monthly"])

    def test_transaction_next_month_excluded(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        now = _now()
        next_year, next_month = _shift(now.year, now.month, 1)
        _create(
            client,
            auth_headers,
            type="expense",
            amount="500.000",
            date=_iso(next_year, next_month, day=2),
        )

        body = _summary(client, auth_headers, months=1).get_json()
        assert body["totals"]["expense"] == "0.000"


class TestIsolation:
    def test_other_users_transactions_excluded(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        now = _now()
        _create(
            client,
            second_user_headers,
            type="expense",
            amount="777.000",
            date=_iso(now.year, now.month),
        )

        body = _summary(client, auth_headers, months=6).get_json()
        assert body["totals"]["expense"] == "0.000"
        assert body["by_category"]["expense"] == []
