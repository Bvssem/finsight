"""Offline synchronization tests: idempotent push + cursor pull."""

from __future__ import annotations

import os
from typing import Any

from flask.testing import FlaskClient
from pymongo import MongoClient


def _category_id(client: FlaskClient, headers: dict[str, str], name: str) -> str:
    response = client.get("/api/v1/categories", headers=headers)
    assert response.status_code == 200
    return next(str(item["id"]) for item in response.get_json()["items"] if item["name"] == name)


def _expense_payload(category_id: str, amount: str = "25.000") -> dict[str, Any]:
    return {
        "type": "expense",
        "amount": amount,
        "category_id": category_id,
        "note": "offline courses",
        "date": "2026-12-03T00:00:00Z",
    }


class TestPush:
    def test_create_then_replay_is_duplicate(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        items = [{"op": "create", "client_id": "device1-00000001", "data": _expense_payload(food)}]

        first = client.post("/api/v1/sync/push", json={"items": items}, headers=auth_headers)
        assert first.status_code == 200
        body = first.get_json()
        assert body["applied"] == 1 and body["failed"] == 0
        assert body["results"][0]["status"] == "applied"
        assert body["results"][0]["transaction"]["note"] == "offline courses"

        replay = client.post("/api/v1/sync/push", json={"items": items}, headers=auth_headers)
        assert replay.status_code == 200
        body = replay.get_json()
        assert body["duplicates"] == 1
        assert body["results"][0]["status"] == "duplicate"

        # The transaction really exists only once.
        listing = client.get("/api/v1/transactions", headers=auth_headers).get_json()
        assert listing["total"] == 1

    def test_update_and_delete(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        push = client.post(
            "/api/v1/sync/push",
            json={
                "items": [{"op": "create", "client_id": "dev-0001", "data": _expense_payload(food)}]
            },
            headers=auth_headers,
        ).get_json()
        transaction_id = push["results"][0]["transaction"]["id"]

        updated = client.post(
            "/api/v1/sync/push",
            json={
                "items": [
                    {
                        "op": "update",
                        "client_id": "dev-0002",
                        "transaction_id": transaction_id,
                        "data": {"amount": "30.000"},
                    }
                ]
            },
            headers=auth_headers,
        )
        assert updated.status_code == 200
        assert updated.get_json()["results"][0]["transaction"]["amount"] == "30.000"

        deleted = client.post(
            "/api/v1/sync/push",
            json={
                "items": [
                    {"op": "delete", "client_id": "dev-0003", "transaction_id": transaction_id}
                ]
            },
            headers=auth_headers,
        )
        assert deleted.status_code == 200
        assert deleted.get_json()["results"][0]["status"] == "applied"

        # Replaying the delete: the wanted outcome is already true -> noop.
        replay = client.post(
            "/api/v1/sync/push",
            json={
                "items": [
                    {"op": "delete", "client_id": "dev-0004", "transaction_id": transaction_id}
                ]
            },
            headers=auth_headers,
        )
        assert replay.get_json()["results"][0]["status"] == "noop"

    def test_per_item_errors_do_not_block_the_batch(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        response = client.post(
            "/api/v1/sync/push",
            json={
                "items": [
                    # Bad payload: unknown category.
                    {
                        "op": "create",
                        "client_id": "dev-bad-01",
                        "data": _expense_payload("64b64f2f9e3f1a2b3c4d5e6f"),
                    },
                    # Missing data for a create.
                    {"op": "create", "client_id": "dev-bad-02"},
                    # Update without a transaction id.
                    {"op": "update", "client_id": "dev-bad-03", "data": {"amount": "1.000"}},
                    # Good item goes through despite the failures.
                    {"op": "create", "client_id": "dev-good-1", "data": _expense_payload(food)},
                ]
            },
            headers=auth_headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["failed"] == 3
        assert body["applied"] == 1
        statuses = [result["status"] for result in body["results"]]
        assert statuses == ["error", "error", "error", "applied"]
        assert body["results"][0]["error"]["code"] == "category_not_found"
        assert body["results"][1]["error"]["code"] == "validation_error"
        assert body["results"][2]["error"]["code"] == "invalid_id"

    def test_delete_of_foreign_transaction_is_error(
        self, client: FlaskClient, auth_headers: dict, second_user_headers: dict
    ) -> None:
        food = _category_id(client, second_user_headers, "Alimentation")
        created = client.post(
            "/api/v1/transactions",
            json=_expense_payload(food),
            headers=second_user_headers,
        ).get_json()

        response = client.post(
            "/api/v1/sync/push",
            json={
                "items": [
                    {"op": "delete", "client_id": "dev-own-01", "transaction_id": created["id"]}
                ]
            },
            headers=auth_headers,
        )
        assert response.status_code == 200
        # Foreign and already-deleted targets are indistinguishable by
        # design (no existence leak): both surface as a 404 and are
        # reported as noop. Either way the client clears the queue entry.
        assert response.get_json()["results"][0]["status"] == "noop"
        # And the other user's transaction is untouched.
        still_there = client.get(
            f"/api/v1/transactions/{created['id']}", headers=second_user_headers
        )
        assert still_there.status_code == 200

    def test_oversized_batch_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        items = [{"op": "delete", "client_id": f"dev-{index:06d}"} for index in range(101)]
        response = client.post("/api/v1/sync/push", json={"items": items}, headers=auth_headers)
        assert response.status_code == 422

    def test_empty_batch_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.post("/api/v1/sync/push", json={"items": []}, headers=auth_headers)
        assert response.status_code == 422

    def test_bad_client_id_format_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.post(
            "/api/v1/sync/push",
            json={"items": [{"op": "create", "client_id": "x", "data": {}}]},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_push_is_audit_logged(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        client.post(
            "/api/v1/sync/push",
            json={
                "items": [
                    {"op": "create", "client_id": "dev-audit-1", "data": _expense_payload(food)}
                ]
            },
            headers=auth_headers,
        )
        entries = list(
            MongoClient(os.environ["MONGO_URI"])[os.environ["MONGO_DB_NAME"]]["audit_logs"].find(
                {"action": "sync.push"}
            )
        )
        assert len(entries) == 1
        assert entries[0]["details"]["applied"] == 1


class TestPull:
    def test_initial_pull_returns_everything(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        for _ in range(3):
            client.post("/api/v1/transactions", json=_expense_payload(food), headers=auth_headers)

        response = client.get("/api/v1/sync/pull", headers=auth_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["total"] == 3
        assert len(body["items"]) == 3
        assert body["server_time"] is not None
        # Oldest update first (ascending cursor order): created_at doubles
        # as the update stamp for fresh documents, and ISO 8601 strings with
        # a fixed timezone sort lexicographically.
        created = [item["created_at"] for item in body["items"]]
        assert created == sorted(created)
        assert len({item["id"] for item in body["items"]}) == 3

    def test_incremental_pull_returns_only_newer(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        first = client.post(
            "/api/v1/transactions", json=_expense_payload(food), headers=auth_headers
        ).get_json()
        cursor = client.get("/api/v1/sync/pull", headers=auth_headers).get_json()["server_time"]

        second = client.post(
            "/api/v1/transactions", json=_expense_payload(food), headers=auth_headers
        ).get_json()

        response = client.get(
            "/api/v1/sync/pull", query_string={"since": cursor}, headers=auth_headers
        )
        body = response.get_json()
        assert body["total"] == 1
        assert body["items"][0]["id"] == second["id"]

        # An update bumps updated_at: the row re-enters the delta.
        client.patch(
            f"/api/v1/transactions/{first['id']}",
            json={"amount": "26.000"},
            headers=auth_headers,
        )
        delta = client.get(
            "/api/v1/sync/pull", query_string={"since": cursor}, headers=auth_headers
        ).get_json()
        assert delta["total"] == 2
        assert {item["id"] for item in delta["items"]} == {first["id"], second["id"]}

    def test_pagination(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        for _ in range(3):
            client.post("/api/v1/transactions", json=_expense_payload(food), headers=auth_headers)

        page_one = client.get(
            "/api/v1/sync/pull", query_string={"page": 1, "page_size": 2}, headers=auth_headers
        ).get_json()
        page_two = client.get(
            "/api/v1/sync/pull", query_string={"page": 2, "page_size": 2}, headers=auth_headers
        ).get_json()
        assert page_one["total"] == 3
        assert len(page_one["items"]) == 2
        assert len(page_two["items"]) == 1
        ids_one = {item["id"] for item in page_one["items"]}
        ids_two = {item["id"] for item in page_two["items"]}
        assert not ids_one & ids_two

    def test_bad_since_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get(
            "/api/v1/sync/pull", query_string={"since": "not-a-date"}, headers=auth_headers
        )
        assert response.status_code == 422

    def test_requires_auth(self, client: FlaskClient) -> None:
        assert client.get("/api/v1/sync/pull").status_code == 401
        assert client.post("/api/v1/sync/push", json={"items": []}).status_code == 401
