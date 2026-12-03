"""Account endpoints tests: CRUD, exact balances, IDOR, integrity and the
transaction ↔ account link (embedded summaries, filters, archived rules)."""

from __future__ import annotations

import pytest


@pytest.fixture()
def account_payload() -> dict[str, object]:
    return {"name": "Compte courant", "type": "bank", "opening_balance": "150.000"}


def create_entity(client, headers, name: str = "Personnel", kind: str = "personal") -> str:
    response = client.post("/api/v1/entities", json={"name": name, "kind": kind}, headers=headers)
    assert response.status_code == 201, response.get_json()
    return response.get_json()["id"]


def create_transaction(client, headers, **overrides) -> dict:
    payload: dict[str, object] = {
        "type": "expense",
        "amount": "100.000",
        "date": "2026-12-01T00:00:00Z",
    }
    payload.update(overrides)
    response = client.post("/api/v1/transactions", json=payload, headers=headers)
    assert response.status_code == 201, response.get_json()
    return response.get_json()


class TestAccountCreate:
    def test_requires_authentication(self, client, account_payload):
        response = client.post("/api/v1/accounts", json=account_payload)
        assert response.status_code == 401

    def test_creates_an_account_with_default_balance(self, client, auth_headers):
        response = client.post(
            "/api/v1/accounts",
            json={"name": "Espèces", "type": "cash"},
            headers=auth_headers,
        )
        assert response.status_code == 201, response.get_json()
        body = response.get_json()
        assert body["opening_balance"] == "0.000"
        assert body["balance"] == "0.000"
        assert body["archived"] is False
        assert body["currency"] == "TND"
        assert body["entity"] is None

    def test_accepts_signed_opening_balances(self, client, auth_headers):
        negative = client.post(
            "/api/v1/accounts",
            json={"name": "Découvert", "type": "bank", "opening_balance": "-50.500"},
            headers=auth_headers,
        )
        assert negative.status_code == 201
        assert negative.get_json()["balance"] == "-50.500"

    def test_rejects_four_decimals(self, client, auth_headers):
        response = client.post(
            "/api/v1/accounts",
            json={"name": "Bad", "type": "cash", "opening_balance": "1.2345"},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_rejects_out_of_range_balance(self, client, auth_headers):
        response = client.post(
            "/api/v1/accounts",
            json={"name": "Huge", "type": "cash", "opening_balance": "1000000000.000"},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_rejects_unknown_type(self, client, auth_headers):
        response = client.post(
            "/api/v1/accounts", json={"name": "X", "type": "crypto"}, headers=auth_headers
        )
        assert response.status_code == 422

    def test_rejects_duplicate_name(self, client, auth_headers, account_payload):
        first = client.post("/api/v1/accounts", json=account_payload, headers=auth_headers)
        assert first.status_code == 201
        second = client.post(
            "/api/v1/accounts",
            json={**account_payload, "type": "cash"},
            headers=auth_headers,
        )
        assert second.status_code == 409
        assert second.get_json()["error"]["code"] == "account_name_taken"

    def test_links_a_owned_entity(self, client, auth_headers):
        entity_id = create_entity(client, auth_headers, name="Pro", kind="professional")
        response = client.post(
            "/api/v1/accounts",
            json={"name": "Compte pro", "type": "bank", "entity_id": entity_id},
            headers=auth_headers,
        )
        assert response.status_code == 201
        embedded = response.get_json()["entity"]
        assert embedded is not None
        assert embedded["name"] == "Pro"
        assert embedded["kind"] == "professional"

    def test_rejects_foreign_entity(self, client, auth_headers, second_user_headers):
        foreign_entity = create_entity(client, second_user_headers, name="À autrui")
        response = client.post(
            "/api/v1/accounts",
            json={"name": "Compte", "type": "cash", "entity_id": foreign_entity},
            headers=auth_headers,
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "entity_not_found"


class TestAccountBalances:
    def test_balance_sums_linked_transactions(self, client, auth_headers, account_payload):
        account = client.post(
            "/api/v1/accounts", json=account_payload, headers=auth_headers
        ).get_json()

        create_transaction(
            client,
            auth_headers,
            type="income",
            amount="2800.000",
            account_id=account["id"],
        )
        create_transaction(
            client,
            auth_headers,
            type="expense",
            amount="850.000",
            account_id=account["id"],
        )
        create_transaction(client, auth_headers, type="expense", amount="999.000")

        response = client.get(f"/api/v1/accounts/{account['id']}", headers=auth_headers)
        assert response.status_code == 200
        # 150.000 (opening) + 2800.000 - 850.000, unlinked transaction ignored.
        assert response.get_json()["balance"] == "2100.000"

    def test_list_balances_are_exact_per_account(self, client, auth_headers):
        first = client.post(
            "/api/v1/accounts", json={"name": "A", "type": "cash"}, headers=auth_headers
        ).get_json()
        second = client.post(
            "/api/v1/accounts",
            json={"name": "B", "type": "cash", "opening_balance": "10.001"},
            headers=auth_headers,
        ).get_json()

        create_transaction(client, auth_headers, amount="0.004", account_id=first["id"])
        create_transaction(
            client, auth_headers, type="income", amount="0.005", account_id=second["id"]
        )

        listing = client.get("/api/v1/accounts", headers=auth_headers).get_json()
        balances = {item["name"]: item["balance"] for item in listing["items"]}
        assert balances["A"] == "-0.004"
        assert balances["B"] == "10.006"

    def test_negative_balance_uses_minus_sign(self, client, auth_headers):
        account = client.post(
            "/api/v1/accounts",
            json={"name": "Carte", "type": "card", "opening_balance": "-25.000"},
            headers=auth_headers,
        ).get_json()
        create_transaction(client, auth_headers, amount="10.000", account_id=account["id"])
        response = client.get(f"/api/v1/accounts/{account['id']}", headers=auth_headers)
        assert response.get_json()["balance"] == "-35.000"

    def test_balance_follows_transaction_delete(self, client, auth_headers):
        account = client.post(
            "/api/v1/accounts", json={"name": "C", "type": "cash"}, headers=auth_headers
        ).get_json()
        transaction = create_transaction(
            client, auth_headers, amount="50.000", account_id=account["id"]
        )
        client.delete(f"/api/v1/transactions/{transaction['id']}", headers=auth_headers)
        response = client.get(f"/api/v1/accounts/{account['id']}", headers=auth_headers)
        assert response.get_json()["balance"] == "0.000"


class TestAccountListFilters:
    def test_archived_accounts_hidden_by_default(self, client, auth_headers):
        account = client.post(
            "/api/v1/accounts",
            json={"name": "Vieille carte", "type": "card"},
            headers=auth_headers,
        ).get_json()
        client.patch(
            f"/api/v1/accounts/{account['id']}", json={"archived": True}, headers=auth_headers
        )

        default = client.get("/api/v1/accounts", headers=auth_headers)
        assert default.get_json()["items"] == []

        included = client.get("/api/v1/accounts?include_archived=true", headers=auth_headers)
        names = [item["name"] for item in included.get_json()["items"]]
        assert names == ["Vieille carte"]
        assert included.get_json()["items"][0]["archived"] is True


class TestAccountUpdate:
    def test_updates_fields_and_bumps_version(self, client, auth_headers, account_payload):
        created = client.post(
            "/api/v1/accounts", json=account_payload, headers=auth_headers
        ).get_json()
        response = client.patch(
            f"/api/v1/accounts/{created['id']}",
            json={"name": "Compte courant BNA", "opening_balance": "200.000"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["name"] == "Compte courant BNA"
        assert body["opening_balance"] == "200.000"
        assert body["version"] == 2

    def test_detach_entity_with_null(self, client, auth_headers):
        entity_id = create_entity(client, auth_headers)
        created = client.post(
            "/api/v1/accounts",
            json={"name": "Avec entité", "type": "bank", "entity_id": entity_id},
            headers=auth_headers,
        ).get_json()
        response = client.patch(
            f"/api/v1/accounts/{created['id']}", json={"entity_id": None}, headers=auth_headers
        )
        assert response.status_code == 200
        assert response.get_json()["entity"] is None

    def test_update_foreign_account_returns_404(
        self, client, auth_headers, second_user_headers, account_payload
    ):
        created = client.post(
            "/api/v1/accounts", json=account_payload, headers=auth_headers
        ).get_json()
        response = client.patch(
            f"/api/v1/accounts/{created['id']}",
            json={"name": "Volé"},
            headers=second_user_headers,
        )
        assert response.status_code == 404

    def test_rejects_duplicate_name_on_rename(self, client, auth_headers):
        client.post("/api/v1/accounts", json={"name": "Un", "type": "cash"}, headers=auth_headers)
        target = client.post(
            "/api/v1/accounts", json={"name": "Deux", "type": "cash"}, headers=auth_headers
        ).get_json()
        response = client.patch(
            f"/api/v1/accounts/{target['id']}", json={"name": "Un"}, headers=auth_headers
        )
        assert response.status_code == 409


class TestAccountDelete:
    def test_deletes_an_unused_account(self, client, auth_headers, account_payload):
        created = client.post(
            "/api/v1/accounts", json=account_payload, headers=auth_headers
        ).get_json()
        response = client.delete(f"/api/v1/accounts/{created['id']}", headers=auth_headers)
        assert response.status_code == 204

    def test_blocks_deletion_while_transactions_reference_it(
        self, client, auth_headers, account_payload
    ):
        account = client.post(
            "/api/v1/accounts", json=account_payload, headers=auth_headers
        ).get_json()
        create_transaction(client, auth_headers, account_id=account["id"])

        response = client.delete(f"/api/v1/accounts/{account['id']}", headers=auth_headers)
        assert response.status_code == 409
        body = response.get_json()["error"]
        assert body["code"] == "account_in_use"
        assert body["details"]["transaction_count"] == 1

    def test_delete_foreign_account_returns_404(
        self, client, auth_headers, second_user_headers, account_payload
    ):
        created = client.post(
            "/api/v1/accounts", json=account_payload, headers=auth_headers
        ).get_json()
        response = client.delete(f"/api/v1/accounts/{created['id']}", headers=second_user_headers)
        assert response.status_code == 404


class TestTransactionAccountLink:
    def test_transaction_embeds_the_account(self, client, auth_headers):
        account = client.post(
            "/api/v1/accounts",
            json={"name": "Principal", "type": "bank"},
            headers=auth_headers,
        ).get_json()
        transaction = create_transaction(client, auth_headers, account_id=account["id"])
        embedded = transaction["account"]
        assert embedded is not None
        assert embedded["id"] == account["id"]
        assert embedded["name"] == "Principal"
        assert embedded["type"] == "bank"

    def test_rejects_foreign_account(self, client, auth_headers, second_user_headers):
        foreign = client.post(
            "/api/v1/accounts",
            json={"name": "À autrui", "type": "cash"},
            headers=second_user_headers,
        ).get_json()
        response = client.post(
            "/api/v1/transactions",
            json={
                "type": "expense",
                "amount": "10.000",
                "date": "2026-12-01T00:00:00Z",
                "account_id": foreign["id"],
            },
            headers=auth_headers,
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "account_not_found"

    def test_rejects_archived_account(self, client, auth_headers):
        account = client.post(
            "/api/v1/accounts", json={"name": "Fermée", "type": "card"}, headers=auth_headers
        ).get_json()
        client.patch(
            f"/api/v1/accounts/{account['id']}", json={"archived": True}, headers=auth_headers
        )
        response = client.post(
            "/api/v1/transactions",
            json={
                "type": "expense",
                "amount": "10.000",
                "date": "2026-12-01T00:00:00Z",
                "account_id": account["id"],
            },
            headers=auth_headers,
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "account_archived"

    def test_retained_account_survives_unrelated_update(self, client, auth_headers):
        account = client.post(
            "/api/v1/accounts", json={"name": "Garde", "type": "bank"}, headers=auth_headers
        ).get_json()
        transaction = create_transaction(client, auth_headers, account_id=account["id"])
        response = client.patch(
            f"/api/v1/transactions/{transaction['id']}",
            json={"note": "juste une note"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["account"]["id"] == account["id"]

    def test_detach_account_with_empty_string(self, client, auth_headers):
        account = client.post(
            "/api/v1/accounts", json={"name": "Détach", "type": "bank"}, headers=auth_headers
        ).get_json()
        transaction = create_transaction(client, auth_headers, account_id=account["id"])
        response = client.patch(
            f"/api/v1/transactions/{transaction['id']}",
            json={"account_id": ""},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["account"] is None

    def test_list_filters_by_account(self, client, auth_headers):
        first = client.post(
            "/api/v1/accounts", json={"name": "F1", "type": "cash"}, headers=auth_headers
        ).get_json()
        second = client.post(
            "/api/v1/accounts", json={"name": "F2", "type": "cash"}, headers=auth_headers
        ).get_json()
        create_transaction(client, auth_headers, amount="10.000", account_id=first["id"])
        create_transaction(client, auth_headers, amount="20.000", account_id=second["id"])
        create_transaction(client, auth_headers, amount="30.000")

        response = client.get(
            f"/api/v1/transactions?account_id={first['id']}", headers=auth_headers
        )
        assert response.status_code == 200
        items = response.get_json()["items"]
        assert len(items) == 1
        assert items[0]["account"]["name"] == "F1"
        assert response.get_json()["total"] == 1

    def test_list_rejects_malformed_account_filter(self, client, auth_headers):
        response = client.get("/api/v1/transactions?account_id=zzz", headers=auth_headers)
        assert response.status_code == 422


class TestAccountAuditTrail:
    def test_crud_is_audited(self, app, client, auth_headers, account_payload):
        created = client.post(
            "/api/v1/accounts", json=account_payload, headers=auth_headers
        ).get_json()
        client.patch(
            f"/api/v1/accounts/{created['id']}",
            json={"name": "Renommé"},
            headers=auth_headers,
        )
        client.delete(f"/api/v1/accounts/{created['id']}", headers=auth_headers)

        with app.app_context():
            actions = {
                entry["action"]
                for entry in app.extensions["mongo"]["db"]["audit_logs"].find(
                    {"action": {"$regex": "^account\\."}}
                )
            }
        assert {"account.create", "account.update", "account.delete"} <= actions
