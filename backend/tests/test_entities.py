"""Entity endpoints tests: CRUD, uniqueness, IDOR, integrity, audit trail."""

from __future__ import annotations

import pytest


@pytest.fixture()
def entity_payload() -> dict[str, str]:
    return {"name": "Freelance", "kind": "professional"}


def audit_actions(app, prefix: str) -> set[str]:
    with app.app_context():
        return {
            entry["action"]
            for entry in app.extensions["mongo"]["db"]["audit_logs"].find(
                {"action": {"$regex": f"^{prefix}\\."}}
            )
        }


class TestEntityCreate:
    def test_requires_authentication(self, client):
        response = client.post("/api/v1/entities", json={"name": "X", "kind": "personal"})
        assert response.status_code == 401
        assert response.get_json()["error"]["code"] == "unauthorized"

    def test_creates_a_professional_entity(self, client, auth_headers, entity_payload):
        response = client.post("/api/v1/entities", json=entity_payload, headers=auth_headers)
        assert response.status_code == 201, response.get_json()
        body = response.get_json()
        assert body["name"] == "Freelance"
        assert body["kind"] == "professional"
        assert body["version"] == 1
        assert "id" in body and "created_at" in body

    def test_rejects_blank_name(self, client, auth_headers):
        response = client.post(
            "/api/v1/entities", json={"name": "   ", "kind": "personal"}, headers=auth_headers
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "validation_error"

    def test_rejects_long_name(self, client, auth_headers):
        response = client.post(
            "/api/v1/entities", json={"name": "x" * 51, "kind": "personal"}, headers=auth_headers
        )
        assert response.status_code == 422

    def test_rejects_unknown_kind(self, client, auth_headers):
        response = client.post(
            "/api/v1/entities", json={"name": "Autre", "kind": "associative"}, headers=auth_headers
        )
        assert response.status_code == 422

    def test_rejects_duplicate_name(self, client, auth_headers, entity_payload):
        first = client.post("/api/v1/entities", json=entity_payload, headers=auth_headers)
        assert first.status_code == 201
        second = client.post(
            "/api/v1/entities",
            json={**entity_payload, "kind": "personal"},
            headers=auth_headers,
        )
        assert second.status_code == 409
        assert second.get_json()["error"]["code"] == "entity_name_taken"

    def test_same_name_allowed_for_different_users(
        self, client, auth_headers, second_user_headers, entity_payload
    ):
        first = client.post("/api/v1/entities", json=entity_payload, headers=auth_headers)
        assert first.status_code == 201
        second = client.post("/api/v1/entities", json=entity_payload, headers=second_user_headers)
        assert second.status_code == 201


class TestEntityListAndGet:
    def test_lists_entities_sorted_by_name(self, client, auth_headers):
        client.post(
            "/api/v1/entities",
            json={"name": "Zeta", "kind": "personal"},
            headers=auth_headers,
        )
        client.post(
            "/api/v1/entities",
            json={"name": "Alpha", "kind": "professional"},
            headers=auth_headers,
        )
        response = client.get("/api/v1/entities", headers=auth_headers)
        assert response.status_code == 200
        names = [item["name"] for item in response.get_json()["items"]]
        assert names == ["Alpha", "Zeta"]

    def test_list_is_user_scoped(self, client, auth_headers, second_user_headers):
        client.post(
            "/api/v1/entities",
            json={"name": "Mine", "kind": "personal"},
            headers=auth_headers,
        )
        other = client.get("/api/v1/entities", headers=second_user_headers)
        assert other.get_json()["items"] == []

    def test_gets_one_entity(self, client, auth_headers, entity_payload):
        created = client.post(
            "/api/v1/entities", json=entity_payload, headers=auth_headers
        ).get_json()
        response = client.get(f"/api/v1/entities/{created['id']}", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json()["name"] == "Freelance"

    def test_get_returns_404_for_foreign_entity(
        self, client, auth_headers, second_user_headers, entity_payload
    ):
        created = client.post(
            "/api/v1/entities", json=entity_payload, headers=auth_headers
        ).get_json()
        response = client.get(f"/api/v1/entities/{created['id']}", headers=second_user_headers)
        assert response.status_code == 404
        assert response.get_json()["error"]["code"] == "not_found"

    def test_get_returns_422_for_malformed_id(self, client, auth_headers):
        response = client.get("/api/v1/entities/not-an-id", headers=auth_headers)
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "invalid_id"


class TestEntityUpdate:
    def test_renames_and_changes_kind(self, client, auth_headers, entity_payload):
        created = client.post(
            "/api/v1/entities", json=entity_payload, headers=auth_headers
        ).get_json()
        response = client.patch(
            f"/api/v1/entities/{created['id']}",
            json={"name": "Auto-entrepreneur", "kind": "personal"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["name"] == "Auto-entrepreneur"
        assert body["kind"] == "personal"
        assert body["version"] == 2

    def test_noop_update_keeps_version(self, client, auth_headers, entity_payload):
        created = client.post(
            "/api/v1/entities", json=entity_payload, headers=auth_headers
        ).get_json()
        response = client.patch(
            f"/api/v1/entities/{created['id']}",
            json={"name": entity_payload["name"]},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["version"] == 1

    def test_rejects_empty_body(self, client, auth_headers, entity_payload):
        created = client.post(
            "/api/v1/entities", json=entity_payload, headers=auth_headers
        ).get_json()
        response = client.patch(f"/api/v1/entities/{created['id']}", json={}, headers=auth_headers)
        assert response.status_code == 422

    def test_rejects_duplicate_name_on_rename(self, client, auth_headers):
        client.post(
            "/api/v1/entities", json={"name": "A", "kind": "personal"}, headers=auth_headers
        )
        target = client.post(
            "/api/v1/entities", json={"name": "B", "kind": "personal"}, headers=auth_headers
        ).get_json()
        response = client.patch(
            f"/api/v1/entities/{target['id']}", json={"name": "A"}, headers=auth_headers
        )
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "entity_name_taken"

    def test_update_foreign_entity_returns_404(
        self, client, auth_headers, second_user_headers, entity_payload
    ):
        created = client.post(
            "/api/v1/entities", json=entity_payload, headers=auth_headers
        ).get_json()
        response = client.patch(
            f"/api/v1/entities/{created['id']}",
            json={"name": "Vole"},
            headers=second_user_headers,
        )
        assert response.status_code == 404


class TestEntityDelete:
    def test_deletes_a_free_entity(self, client, auth_headers, entity_payload):
        created = client.post(
            "/api/v1/entities", json=entity_payload, headers=auth_headers
        ).get_json()
        deleted = client.delete(f"/api/v1/entities/{created['id']}", headers=auth_headers)
        assert deleted.status_code == 204
        gone = client.get(f"/api/v1/entities/{created['id']}", headers=auth_headers)
        assert gone.status_code == 404

    def test_blocks_deletion_while_accounts_reference_it(
        self, client, auth_headers, entity_payload
    ):
        entity = client.post(
            "/api/v1/entities", json=entity_payload, headers=auth_headers
        ).get_json()
        account = client.post(
            "/api/v1/accounts",
            json={"name": "Compte pro", "type": "bank", "entity_id": entity["id"]},
            headers=auth_headers,
        )
        assert account.status_code == 201

        response = client.delete(f"/api/v1/entities/{entity['id']}", headers=auth_headers)
        assert response.status_code == 409
        body = response.get_json()["error"]
        assert body["code"] == "entity_in_use"
        assert body["details"]["account_count"] == 1

    def test_delete_foreign_entity_returns_404(
        self, client, auth_headers, second_user_headers, entity_payload
    ):
        created = client.post(
            "/api/v1/entities", json=entity_payload, headers=auth_headers
        ).get_json()
        response = client.delete(f"/api/v1/entities/{created['id']}", headers=second_user_headers)
        assert response.status_code == 404


class TestEntityAuditTrail:
    def test_crud_is_audited(self, app, client, auth_headers, entity_payload):
        created = client.post(
            "/api/v1/entities", json=entity_payload, headers=auth_headers
        ).get_json()
        client.patch(
            f"/api/v1/entities/{created['id']}", json={"name": "Renamed"}, headers=auth_headers
        )
        client.delete(f"/api/v1/entities/{created['id']}", headers=auth_headers)

        actions = audit_actions(app, "entity")
        assert {"entity.create", "entity.update", "entity.delete"} <= actions
