"""Bank API tests: providers, links, deterministic sandbox sync, IDOR, audit."""

from __future__ import annotations

from flask.testing import FlaskClient


def _create_account(
    client: FlaskClient, headers: dict[str, str], name: str = "Compte bancaire"
) -> str:
    response = client.post(
        "/api/v1/accounts",
        json={"name": name, "type": "bank", "opening_balance": "500.000"},
        headers=headers,
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["id"]


def _link(client: FlaskClient, headers: dict[str, str], account_id: str, provider: str = "sandbox"):
    return client.post(
        "/api/v1/bank/links",
        json={"provider": provider, "account_id": account_id},
        headers=headers,
    )


def _count_transactions(client: FlaskClient, headers: dict[str, str]) -> int:
    return client.get("/api/v1/transactions", headers=headers).get_json()["total"]


class TestProviders:
    def test_provider_catalog(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get("/api/v1/bank/providers", headers=auth_headers)
        assert response.status_code == 200
        items = response.get_json()["items"]
        assert items == [{"id": "sandbox", "name": "Banque Sandbox (démo)", "sandbox": True}]

    def test_requires_auth(self, client: FlaskClient):
        assert client.get("/api/v1/bank/providers").status_code == 401


class TestLinks:
    def test_link_account(self, client: FlaskClient, auth_headers: dict[str, str]):
        account_id = _create_account(client, auth_headers)
        response = _link(client, auth_headers, account_id)
        assert response.status_code == 201, response.get_json()
        body = response.get_json()
        assert body["provider"] == "sandbox"
        assert body["account"]["id"] == account_id
        assert body["last_synced_at"] is None
        assert body["version"] == 1

    def test_duplicate_link_409(self, client: FlaskClient, auth_headers: dict[str, str]):
        account_id = _create_account(client, auth_headers)
        assert _link(client, auth_headers, account_id).status_code == 201
        response = _link(client, auth_headers, account_id)
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "bank_link_exists"

    def test_unknown_provider_422(self, client: FlaskClient, auth_headers: dict[str, str]):
        account_id = _create_account(client, auth_headers)
        response = _link(client, auth_headers, account_id, provider="banque-fictive")
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "bank_provider_unknown"

    def test_unknown_account_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _link(client, auth_headers, "64b64f2f9e3f1a2b3c4d5e6f")
        assert response.status_code == 404
        assert response.get_json()["error"]["code"] == "account_not_found"

    def test_archived_account_409(self, client: FlaskClient, auth_headers: dict[str, str]):
        account_id = _create_account(client, auth_headers, name="Compte cl\u00f4t\u00e9")
        archived = client.patch(
            f"/api/v1/accounts/{account_id}", json={"archived": True}, headers=auth_headers
        )
        assert archived.status_code == 200, archived.get_json()
        response = _link(client, auth_headers, account_id)
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "account_archived"

    def test_list_and_unlink(self, client: FlaskClient, auth_headers: dict[str, str]):
        account_id = _create_account(client, auth_headers)
        link_id = _link(client, auth_headers, account_id).get_json()["id"]

        listing = client.get("/api/v1/bank/links", headers=auth_headers).get_json()
        assert listing["items"][0]["id"] == link_id

        deleted = client.delete(f"/api/v1/bank/links/{link_id}", headers=auth_headers)
        assert deleted.status_code == 204
        assert client.get("/api/v1/bank/links", headers=auth_headers).get_json()["items"] == []

        # Unlinking twice: 404, no existence leak.
        assert (
            client.delete(f"/api/v1/bank/links/{link_id}", headers=auth_headers).status_code == 404
        )

    def test_idor_link_hidden(
        self, client: FlaskClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
    ):
        account_id = _create_account(client, auth_headers)
        link_id = _link(client, auth_headers, account_id).get_json()["id"]

        assert (
            client.delete(f"/api/v1/bank/links/{link_id}", headers=second_user_headers).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/v1/bank/links/{link_id}/sync", headers=second_user_headers
            ).status_code
            == 404
        )
        # The foreign list never shows it.
        assert (
            client.get("/api/v1/bank/links", headers=second_user_headers).get_json()["items"] == []
        )


class TestSync:
    def test_sync_imports_deterministic_movements(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        account_id = _create_account(client, auth_headers)
        link = _link(client, auth_headers, account_id).get_json()

        response = client.post(f"/api/v1/bank/links/{link['id']}/sync", headers=auth_headers)
        assert response.status_code == 200, response.get_json()
        body = response.get_json()
        assert body["fetched"] > 0
        assert body["imported"] == body["fetched"]  # first sync: all new
        assert body["skipped"] == 0
        assert body["import_record"]["source"] == "bank_sandbox"
        assert body["import_record"]["status"] == "completed"
        assert body["link"]["last_synced_at"] is not None

        # Transactions were created, uncategorized, attached to the account.
        listing = client.get(
            "/api/v1/transactions",
            query_string={"account_id": account_id},
            headers=auth_headers,
        ).get_json()
        assert listing["total"] == body["imported"]
        sample = listing["items"][0]
        assert sample["category"] is None
        assert sample["account"]["id"] == account_id

        total_before = _count_transactions(client, auth_headers)

        # Second sync: the sandbox is deterministic -> everything is a
        # duplicate, nothing new is imported and no import record is created.
        second = client.post(f"/api/v1/bank/links/{link['id']}/sync", headers=auth_headers)
        assert second.status_code == 200
        second_body = second.get_json()
        assert second_body["imported"] == 0
        assert second_body["skipped"] == second_body["fetched"]
        assert second_body["import_record"] is None
        assert _count_transactions(client, auth_headers) == total_before

    def test_sync_rollback(self, client: FlaskClient, auth_headers: dict[str, str]):
        account_id = _create_account(client, auth_headers)
        link = _link(client, auth_headers, account_id).get_json()

        synced = client.post(
            f"/api/v1/bank/links/{link['id']}/sync", headers=auth_headers
        ).get_json()
        import_id = synced["import_record"]["id"]
        assert _count_transactions(client, auth_headers) == synced["imported"]

        rollback = client.post(f"/api/v1/imports/{import_id}/rollback", headers=auth_headers)
        assert rollback.status_code == 200
        assert _count_transactions(client, auth_headers) == 0

        # After a rollback, a new sync re-imports the same movements.
        again = client.post(
            f"/api/v1/bank/links/{link['id']}/sync", headers=auth_headers
        ).get_json()
        assert again["imported"] == synced["imported"]

    def test_sync_unknown_link_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.post(
            "/api/v1/bank/links/64b64f2f9e3f1a2b3c4d5e6f/sync", headers=auth_headers
        )
        assert response.status_code == 404

    def test_sync_audit_trail(self, client: FlaskClient, auth_headers: dict[str, str]):
        account_id = _create_account(client, auth_headers)
        link = _link(client, auth_headers, account_id).get_json()
        client.post(f"/api/v1/bank/links/{link['id']}/sync", headers=auth_headers)

        from pymongo import MongoClient

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        actions = [entry["action"] for entry in db.audit_logs.find()]
        assert "bank.link" in actions
        assert "bank.sync" in actions


class TestSandboxProviderUnit:
    """Unit-level checks of the deterministic provider itself."""

    def test_same_ref_same_movements(self):
        from app.services.bank_provider import SandboxBankProvider

        provider = SandboxBankProvider()
        first = provider.fetch_transactions(external_ref="ref-42", months=2)
        second = provider.fetch_transactions(external_ref="ref-42", months=2)
        assert [m.external_id for m in first] == [m.external_id for m in second]
        assert len(first) >= 5  # 2 months of salary + expenses

        other = provider.fetch_transactions(external_ref="ref-other", months=2)
        assert [m.external_id for m in other] != [m.external_id for m in first]

    def test_amounts_are_valid_tnd(self):
        from app.services.bank_provider import SandboxBankProvider

        provider = SandboxBankProvider()
        movements = provider.fetch_transactions(external_ref="ref-42", months=3)
        for movement in movements:
            assert movement.amount.as_tuple().exponent == -3  # millimes
            assert movement.amount > 0
            assert movement.direction in ("income", "expense")
