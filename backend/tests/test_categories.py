"""Categories API tests: CRUD, seeding, validation, IDOR protection."""

from __future__ import annotations

from flask import Flask
from flask.testing import FlaskClient

CATEGORY = {"name": "Courses", "kind": "expense", "color": "#1E90FF"}


def _create_category(client: FlaskClient, headers: dict[str, str], **overrides):
    payload = {**CATEGORY, **overrides}
    return client.post("/api/v1/categories", json=payload, headers=headers)


class TestDefaultSeeding:
    def test_registration_seeds_eight_default_categories(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        response = client.get("/api/v1/categories", headers=auth_headers)
        assert response.status_code == 200
        items = response.get_json()["items"]
        names = {item["name"] for item in items}
        assert names == {
            "Alimentation",
            "Logement",
            "Transport",
            "Loisirs",
            "Santé",
            "Autres",
            "Salaire",
            "Autres revenus",
        }
        kinds = {item["kind"] for item in items}
        assert kinds == {"income", "expense"}

    def test_list_filter_by_kind(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get(
            "/api/v1/categories", query_string={"kind": "income"}, headers=auth_headers
        )
        assert response.status_code == 200
        items = response.get_json()["items"]
        assert len(items) == 2
        assert all(item["kind"] == "income" for item in items)

    def test_list_rejects_bad_kind(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get(
            "/api/v1/categories", query_string={"kind": "saving"}, headers=auth_headers
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "validation_error"

    def test_list_requires_authentication(self, client: FlaskClient):
        assert client.get("/api/v1/categories").status_code == 401


class TestCreateCategory:
    def test_create_returns_201_with_defaults(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        response = _create_category(client, auth_headers, color=None)
        assert response.status_code == 201
        body = response.get_json()
        assert body["name"] == "Courses"
        assert body["kind"] == "expense"
        assert body["color"] == "#2563EB"  # default color for expense
        assert body["version"] == 1

    def test_create_with_explicit_color_is_uppercased(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        response = _create_category(client, auth_headers, color="#1e90ff")
        assert response.status_code == 201
        assert response.get_json()["color"] == "#1E90FF"

    def test_duplicate_name_same_kind_conflicts(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        assert _create_category(client, auth_headers).status_code == 201
        response = _create_category(client, auth_headers)
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "category_name_taken"

    def test_same_name_other_kind_is_allowed(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        assert _create_category(client, auth_headers).status_code == 201
        response = _create_category(client, auth_headers, kind="income")
        assert response.status_code == 201

    def test_blank_name_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _create_category(client, auth_headers, name="   ")
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "validation_error"

    def test_bad_color_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _create_category(client, auth_headers, color="blue")
        assert response.status_code == 422

    def test_bad_kind_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _create_category(client, auth_headers, kind="saving")
        assert response.status_code == 422


class TestUpdateCategory:
    def test_rename_and_recolor(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = _create_category(client, auth_headers).get_json()
        response = client.patch(
            f"/api/v1/categories/{created['id']}",
            json={"name": "Courses du dimanche", "color": "#FF5733"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["name"] == "Courses du dimanche"
        assert body["color"] == "#FF5733"
        assert body["version"] == 2

    def test_update_unknown_category_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.patch(
            "/api/v1/categories/64b000000000000000000000",
            json={"name": "Inexistant"},
            headers=auth_headers,
        )
        assert response.status_code == 404

    def test_update_malformed_id_422(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.patch(
            "/api/v1/categories/not-an-id", json={"name": "X"}, headers=auth_headers
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "invalid_id"

    def test_update_requires_a_field(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = _create_category(client, auth_headers).get_json()
        response = client.patch(
            f"/api/v1/categories/{created['id']}", json={}, headers=auth_headers
        )
        assert response.status_code == 422


class TestDeleteCategory:
    def test_delete_unused_category(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = _create_category(client, auth_headers).get_json()
        response = client.delete(f"/api/v1/categories/{created['id']}", headers=auth_headers)
        assert response.status_code == 204
        listing = client.get("/api/v1/categories", headers=auth_headers).get_json()
        assert created["id"] not in {item["id"] for item in listing["items"]}

    def test_delete_in_use_category_conflicts(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        created = _create_category(client, auth_headers).get_json()
        transaction = client.post(
            "/api/v1/transactions",
            json={
                "type": "expense",
                "amount": "10.000",
                "category_id": created["id"],
                "date": "2026-12-01T00:00:00Z",
            },
            headers=auth_headers,
        )
        assert transaction.status_code == 201
        response = client.delete(f"/api/v1/categories/{created['id']}", headers=auth_headers)
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "category_in_use"

    def test_delete_unknown_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.delete(
            "/api/v1/categories/64b000000000000000000000", headers=auth_headers
        )
        assert response.status_code == 404


class TestIdorProtection:
    def test_other_users_category_is_invisible(
        self, client: FlaskClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
    ):
        created = _create_category(client, auth_headers).get_json()

        listing = client.get("/api/v1/categories", headers=second_user_headers).get_json()
        assert created["id"] not in {item["id"] for item in listing["items"]}

        patch = client.patch(
            f"/api/v1/categories/{created['id']}",
            json={"name": "Volé"},
            headers=second_user_headers,
        )
        assert patch.status_code == 404

        delete = client.delete(f"/api/v1/categories/{created['id']}", headers=second_user_headers)
        assert delete.status_code == 404

    def test_each_user_has_own_default_categories(
        self, client: FlaskClient, second_user_headers: dict[str, str]
    ):
        """Two accounts share default names but never the documents."""
        listing = client.get("/api/v1/categories", headers=second_user_headers).get_json()
        assert len(listing["items"]) == 8


class TestAuditTrail:
    def test_create_is_audited(self, app: Flask, client: FlaskClient, auth_headers: dict[str, str]):
        _create_category(client, auth_headers)
        actions = [
            entry["action"]
            for entry in app.extensions["mongo"]["db"]["audit_logs"].find(
                {"action": {"$regex": "^category\\."}}
            )
        ]
        assert "category.create" in actions
