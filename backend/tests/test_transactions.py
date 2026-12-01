"""Transactions API tests: CRUD, TND amounts, filters, pagination, IDOR."""

from __future__ import annotations

from flask import Flask
from flask.testing import FlaskClient

TRANSACTION = {
    "type": "expense",
    "amount": "125.500",
    "date": "2026-12-01T00:00:00Z",
}


def _create_transaction(client: FlaskClient, headers: dict[str, str], **overrides):
    payload = {**TRANSACTION, **overrides}
    return client.post("/api/v1/transactions", json=payload, headers=headers)


def _first_category_id(client: FlaskClient, headers: dict[str, str], kind: str = "expense") -> str:
    listing = client.get(
        "/api/v1/categories", query_string={"kind": kind}, headers=headers
    ).get_json()
    return listing["items"][0]["id"]


class TestCreateTransaction:
    def test_create_expense_with_category(self, client: FlaskClient, auth_headers: dict[str, str]):
        category_id = _first_category_id(client, auth_headers)
        response = _create_transaction(
            client, auth_headers, category_id=category_id, note="Courses Monoprix"
        )
        assert response.status_code == 201
        body = response.get_json()
        assert body["amount"] == "125.500"  # string with exactly 3 decimals
        assert body["currency"] == "TND"
        assert body["type"] == "expense"
        assert body["category"]["id"] == category_id
        assert body["note"] == "Courses Monoprix"
        assert body["version"] == 1

    def test_create_income_without_category(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        response = _create_transaction(client, auth_headers, type="income", amount="1800.000")
        assert response.status_code == 201
        body = response.get_json()
        assert body["category"] is None
        assert body["amount"] == "1800.000"

    def test_amount_as_number_is_accepted(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _create_transaction(client, auth_headers, amount=12.5)
        assert response.status_code == 201
        assert response.get_json()["amount"] == "12.500"

    def test_more_than_three_decimals_rejected(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        response = _create_transaction(client, auth_headers, amount="10.2345")
        assert response.status_code == 422

    def test_non_positive_amount_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert _create_transaction(client, auth_headers, amount="0").status_code == 422
        assert _create_transaction(client, auth_headers, amount="-3").status_code == 422

    def test_amount_above_maximum_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _create_transaction(client, auth_headers, amount="1000000000")
        assert response.status_code == 422

    def test_amount_not_a_number_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert _create_transaction(client, auth_headers, amount="beaucoup").status_code == 422

    def test_unknown_category_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _create_transaction(client, auth_headers, category_id="64b000000000000000000000")
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "category_not_found"

    def test_foreign_category_rejected(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        foreign_category = _first_category_id(client, second_user_headers)
        response = _create_transaction(client, auth_headers, category_id=foreign_category)
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "category_not_found"

    def test_category_kind_mismatch_rejected(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        income_category = _first_category_id(client, auth_headers, kind="income")
        response = _create_transaction(
            client, auth_headers, category_id=income_category
        )  # expense transaction with an income category
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "category_kind_mismatch"

    def test_malformed_category_id_rejected(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        response = _create_transaction(client, auth_headers, category_id="abc")
        assert response.status_code == 422

    def test_note_over_500_chars_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _create_transaction(client, auth_headers, note="x" * 501)
        assert response.status_code == 422

    def test_date_is_required(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.post(
            "/api/v1/transactions",
            json={"type": "expense", "amount": "1.000"},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_requires_authentication(self, client: FlaskClient):
        assert client.post("/api/v1/transactions", json=TRANSACTION).status_code == 401


class TestGetTransaction:
    def test_get_own_transaction(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = _create_transaction(client, auth_headers).get_json()
        response = client.get(f"/api/v1/transactions/{created['id']}", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json()["id"] == created["id"]

    def test_get_other_users_transaction_404(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        created = _create_transaction(client, auth_headers).get_json()
        response = client.get(f"/api/v1/transactions/{created['id']}", headers=second_user_headers)
        assert response.status_code == 404

    def test_get_unknown_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get("/api/v1/transactions/64b000000000000000000000", headers=auth_headers)
        assert response.status_code == 404

    def test_get_malformed_id_422(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get("/api/v1/transactions/oops", headers=auth_headers)
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "invalid_id"


class TestListTransactions:
    def _seed(self, client: FlaskClient, headers: dict[str, str], count: int) -> None:
        category_id = _first_category_id(client, headers)
        for index in range(count):
            response = client.post(
                "/api/v1/transactions",
                json={
                    "type": "expense" if index % 2 == 0 else "income",
                    "amount": f"{index + 1}.250",
                    "category_id": category_id if index % 2 == 0 else None,
                    "note": f"Transaction {index}",
                    "date": f"2026-12-{index + 1:02d}T10:00:00Z",
                },
                headers=headers,
            )
            assert response.status_code == 201, response.get_json()

    def test_pagination_metadata(self, client: FlaskClient, auth_headers: dict[str, str]):
        self._seed(client, auth_headers, 25)
        response = client.get("/api/v1/transactions", headers=auth_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert len(body["items"]) == 20  # default page size
        assert body["page"] == 1
        assert body["total"] == 25
        assert body["total_pages"] == 2

        page2 = client.get(
            "/api/v1/transactions", query_string={"page": 2}, headers=auth_headers
        ).get_json()
        assert len(page2["items"]) == 5

    def test_newest_first(self, client: FlaskClient, auth_headers: dict[str, str]):
        self._seed(client, auth_headers, 3)
        items = client.get("/api/v1/transactions", headers=auth_headers).get_json()["items"]
        dates = [item["date"] for item in items]
        assert dates == sorted(dates, reverse=True)

    def test_filter_by_type(self, client: FlaskClient, auth_headers: dict[str, str]):
        self._seed(client, auth_headers, 6)
        items = client.get(
            "/api/v1/transactions", query_string={"type": "income"}, headers=auth_headers
        ).get_json()["items"]
        assert items and all(item["type"] == "income" for item in items)

    def test_filter_by_category(self, client: FlaskClient, auth_headers: dict[str, str]):
        self._seed(client, auth_headers, 6)
        category_id = _first_category_id(client, auth_headers)
        items = client.get(
            "/api/v1/transactions",
            query_string={"category_id": category_id},
            headers=auth_headers,
        ).get_json()["items"]
        assert items and all(item["category"]["id"] == category_id for item in items)

    def test_filter_by_date_range(self, client: FlaskClient, auth_headers: dict[str, str]):
        self._seed(client, auth_headers, 10)
        items = client.get(
            "/api/v1/transactions",
            query_string={
                "date_from": "2026-12-03T00:00:00Z",
                "date_to": "2026-12-05T23:59:59Z",
            },
            headers=auth_headers,
        ).get_json()["items"]
        assert len(items) == 3

    def test_bad_page_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get(
            "/api/v1/transactions", query_string={"page": 0}, headers=auth_headers
        )
        assert response.status_code == 422

    def test_bad_date_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get(
            "/api/v1/transactions",
            query_string={"date_from": "not-a-date"},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_lists_are_user_scoped(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        self._seed(client, auth_headers, 3)
        body = client.get("/api/v1/transactions", headers=second_user_headers).get_json()
        assert body["total"] == 0
        assert body["items"] == []


class TestUpdateTransaction:
    def test_update_amount_and_note(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = _create_transaction(client, auth_headers).get_json()
        response = client.patch(
            f"/api/v1/transactions/{created['id']}",
            json={"amount": "200.750", "note": "Rectifié"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["amount"] == "200.750"
        assert body["note"] == "Rectifié"
        assert body["version"] == 2

    def test_change_type_requires_matching_category(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        category_id = _first_category_id(client, auth_headers)  # expense category
        created = _create_transaction(client, auth_headers, category_id=category_id).get_json()
        response = client.patch(
            f"/api/v1/transactions/{created['id']}",
            json={"type": "income"},
            headers=auth_headers,
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "category_kind_mismatch"

    def test_uncategorize_with_null(self, client: FlaskClient, auth_headers: dict[str, str]):
        category_id = _first_category_id(client, auth_headers)
        created = _create_transaction(client, auth_headers, category_id=category_id).get_json()
        response = client.patch(
            f"/api/v1/transactions/{created['id']}",
            json={"category_id": None},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["category"] is None

    def test_update_other_users_transaction_404(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        created = _create_transaction(client, auth_headers).get_json()
        response = client.patch(
            f"/api/v1/transactions/{created['id']}",
            json={"amount": "1.000"},
            headers=second_user_headers,
        )
        assert response.status_code == 404

    def test_update_unknown_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.patch(
            "/api/v1/transactions/64b000000000000000000000",
            json={"amount": "1.000"},
            headers=auth_headers,
        )
        assert response.status_code == 404

    def test_update_requires_a_field(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = _create_transaction(client, auth_headers).get_json()
        response = client.patch(
            f"/api/v1/transactions/{created['id']}", json={}, headers=auth_headers
        )
        assert response.status_code == 422


class TestDeleteTransaction:
    def test_delete_then_get_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = _create_transaction(client, auth_headers).get_json()
        response = client.delete(f"/api/v1/transactions/{created['id']}", headers=auth_headers)
        assert response.status_code == 204
        assert (
            client.get(f"/api/v1/transactions/{created['id']}", headers=auth_headers).status_code
            == 404
        )

    def test_delete_other_users_transaction_404(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        created = _create_transaction(client, auth_headers).get_json()
        response = client.delete(
            f"/api/v1/transactions/{created['id']}", headers=second_user_headers
        )
        assert response.status_code == 404


class TestAuditTrail:
    def test_crud_actions_are_audited(
        self, app: Flask, client: FlaskClient, auth_headers: dict[str, str]
    ):
        created = _create_transaction(client, auth_headers).get_json()
        client.patch(
            f"/api/v1/transactions/{created['id']}",
            json={"note": "ajusté"},
            headers=auth_headers,
        )
        client.delete(f"/api/v1/transactions/{created['id']}", headers=auth_headers)

        actions = {
            entry["action"]
            for entry in app.extensions["mongo"]["db"]["audit_logs"].find(
                {"action": {"$regex": "^transaction\\."}}
            )
        }
        assert {"transaction.create", "transaction.update", "transaction.delete"} <= actions
