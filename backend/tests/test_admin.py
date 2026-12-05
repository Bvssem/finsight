"""Admin console tests: guard, stats, user administration, audit view.

There is deliberately no "first admin" endpoint: bootstrapping an admin is
a one-time database operation (``db.users.updateOne``), done here through
the app's own connection exactly as an operator would.
"""

from __future__ import annotations

import os

import pytest
from flask.testing import FlaskClient
from pymongo import MongoClient


def _db() -> MongoClient:
    """Direct database handle for operator-style setup/teardown.

    Test bodies run OUTSIDE the Flask application context, so ``get_db``
    cannot be used here; a plain client to the test database is exactly
    what an operator would use to bootstrap the first admin.
    """
    return MongoClient(os.environ["MONGO_URI"])[os.environ["MONGO_DB_NAME"]]


@pytest.fixture()
def admin_headers(client: FlaskClient, auth_headers: dict) -> dict[str, str]:
    """The registered user, promoted to admin directly in the database."""
    _db()["users"].update_one({"email": "claire@example.tn"}, {"$set": {"role": "admin"}})
    return auth_headers


def _category_id(client: FlaskClient, headers: dict[str, str]) -> str:
    response = client.get("/api/v1/categories", headers=headers)
    return next(str(item["id"]) for item in response.get_json()["items"])


def _second_user(client: FlaskClient) -> tuple[str, dict[str, str]]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "sofiane@example.tn",
            "password": "AutreMotDePasse456",
            "full_name": "Sofiane Ben Ali",
        },
    )
    assert response.status_code == 201
    body = response.get_json()
    return body["user"]["id"], {"Authorization": f"Bearer {body['access_token']}"}


class TestGuard:
    def test_anonymous_is_401(self, client: FlaskClient) -> None:
        assert client.get("/api/v1/admin/stats").status_code == 401

    def test_regular_user_is_403(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get("/api/v1/admin/stats", headers=auth_headers)
        assert response.status_code == 403
        assert response.get_json()["error"]["code"] == "forbidden"

    def test_demoted_admin_loses_access_immediately(
        self, client: FlaskClient, admin_headers: dict
    ) -> None:
        assert client.get("/api/v1/admin/stats", headers=admin_headers).status_code == 200
        _db()["users"].update_one({"email": "claire@example.tn"}, {"$set": {"role": "user"}})
        assert client.get("/api/v1/admin/stats", headers=admin_headers).status_code == 403


class TestStats:
    def test_counters(self, client: FlaskClient, admin_headers: dict, auth_headers: dict) -> None:
        _second_user(client)
        client.post(
            "/api/v1/transactions",
            json={
                "type": "expense",
                "amount": "15.000",
                "category_id": _category_id(client, auth_headers),
                "note": "stat",
                "date": "2026-12-01T00:00:00Z",
            },
            headers=auth_headers,
        )

        response = client.get("/api/v1/admin/stats", headers=admin_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["users"] == {
            "total": 2,
            "active": 2,
            "admins": 1,
            "new_last_30_days": 2,
        }
        assert body["transactions"] == 1
        assert body["audit_entries"] >= 1


class TestUsers:
    def test_list_with_counts_and_search(
        self, client: FlaskClient, admin_headers: dict, auth_headers: dict
    ) -> None:
        client.post(
            "/api/v1/transactions",
            json={
                "type": "expense",
                "amount": "15.000",
                "category_id": _category_id(client, auth_headers),
                "note": "x",
                "date": "2026-12-01T00:00:00Z",
            },
            headers=auth_headers,
        )
        _second_user(client)

        response = client.get("/api/v1/admin/users", headers=admin_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["total"] == 2
        by_email = {item["email"]: item["transaction_count"] for item in body["items"]}
        assert by_email["claire@example.tn"] == 1
        assert by_email["sofiane@example.tn"] == 0

        search = client.get(
            "/api/v1/admin/users", query_string={"q": "sofiane"}, headers=admin_headers
        ).get_json()
        assert search["total"] == 1
        assert search["items"][0]["email"] == "sofiane@example.tn"

        # Regex metacharacters are not interpreted.
        literal = client.get(
            "/api/v1/admin/users", query_string={"q": ".*"}, headers=admin_headers
        ).get_json()
        assert literal["total"] == 0

    def test_search_by_full_name(self, client: FlaskClient, admin_headers: dict) -> None:
        _second_user(client)
        search = client.get(
            "/api/v1/admin/users", query_string={"q": "Ben Ali"}, headers=admin_headers
        ).get_json()
        assert search["total"] == 1


class TestRoleManagement:
    def test_promote_and_login_as_admin(self, client: FlaskClient, admin_headers: dict) -> None:
        second_id, _ = _second_user(client)
        response = client.post(
            f"/api/v1/admin/users/{second_id}/role",
            json={"role": "admin"},
            headers=admin_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["role"] == "admin"

        login = client.post(
            "/api/v1/auth/login",
            json={"email": "sofiane@example.tn", "password": "AutreMotDePasse456"},
        )
        assert login.status_code == 200
        promoted = {"Authorization": f"Bearer {login.get_json()['access_token']}"}
        assert client.get("/api/v1/admin/stats", headers=promoted).status_code == 200

    def test_cannot_change_own_role(self, client: FlaskClient, admin_headers: dict) -> None:
        admin = _db()["users"].find_one({"role": "admin"})
        assert admin is not None
        admin_id = str(admin["_id"])
        response = client.post(
            f"/api/v1/admin/users/{admin_id}/role",
            json={"role": "user"},
            headers=admin_headers,
        )
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "self_modification_forbidden"

    def test_unknown_role_is_422(self, client: FlaskClient, admin_headers: dict) -> None:
        second_id, _ = _second_user(client)
        response = client.post(
            f"/api/v1/admin/users/{second_id}/role",
            json={"role": "superadmin"},
            headers=admin_headers,
        )
        assert response.status_code == 422

    def test_unknown_user_is_404(self, client: FlaskClient, admin_headers: dict) -> None:
        response = client.post(
            "/api/v1/admin/users/64b64f2f9e3f1a2b3c4d5e6f/role",
            json={"role": "admin"},
            headers=admin_headers,
        )
        assert response.status_code == 404

    def test_regular_user_cannot_promote(self, client: FlaskClient, auth_headers: dict) -> None:
        second_id, _ = _second_user(client)
        response = client.post(
            f"/api/v1/admin/users/{second_id}/role",
            json={"role": "admin"},
            headers=auth_headers,
        )
        assert response.status_code == 403


class TestEnableDisable:
    def test_disable_revokes_sessions_and_blocks_login(
        self, client: FlaskClient, admin_headers: dict
    ) -> None:
        second_id, _second_headers = _second_user(client)
        # The second user holds a valid refresh token from registration.
        response = client.post(f"/api/v1/admin/users/{second_id}/disable", headers=admin_headers)
        assert response.status_code == 200
        assert response.get_json()["is_active"] is False

        login = client.post(
            "/api/v1/auth/login",
            json={"email": "sofiane@example.tn", "password": "AutreMotDePasse456"},
        )
        assert login.status_code == 403
        assert login.get_json()["error"]["code"] == "account_disabled"

        # Re-enable: login works again.
        enable = client.post(f"/api/v1/admin/users/{second_id}/enable", headers=admin_headers)
        assert enable.status_code == 200
        assert enable.get_json()["is_active"] is True
        again = client.post(
            "/api/v1/auth/login",
            json={"email": "sofiane@example.tn", "password": "AutreMotDePasse456"},
        )
        assert again.status_code == 200

    def test_cannot_disable_self(self, client: FlaskClient, admin_headers: dict) -> None:
        admin = _db()["users"].find_one({"role": "admin"})
        assert admin is not None
        admin_id = str(admin["_id"])
        response = client.post(f"/api/v1/admin/users/{admin_id}/disable", headers=admin_headers)
        assert response.status_code == 409

    def test_invalid_id_is_422(self, client: FlaskClient, admin_headers: dict) -> None:
        response = client.post("/api/v1/admin/users/zzz/disable", headers=admin_headers)
        assert response.status_code == 422


class TestAuditView:
    def test_list_and_filters(self, client: FlaskClient, admin_headers: dict) -> None:
        _second_user(client)  # produces auth.register entries

        response = client.get("/api/v1/admin/audit", headers=admin_headers)
        assert response.status_code == 200
        body = response.get_json()
        # Two registrations happened; nothing else audited yet.
        assert body["total"] == 2
        assert all(entry["action"] for entry in body["items"])

        filtered = client.get(
            "/api/v1/admin/audit", query_string={"action": "auth.register"}, headers=admin_headers
        ).get_json()
        assert filtered["total"] == 2
        assert {entry["action"] for entry in filtered["items"]} == {"auth.register"}

    def test_user_filter(self, client: FlaskClient, admin_headers: dict) -> None:
        second_id, _ = _second_user(client)
        filtered = client.get(
            "/api/v1/admin/audit",
            query_string={"user_id": second_id},
            headers=admin_headers,
        ).get_json()
        assert filtered["total"] == 1
        assert filtered["items"][0]["user_id"] == second_id

    def test_bad_user_filter_is_422(self, client: FlaskClient, admin_headers: dict) -> None:
        response = client.get(
            "/api/v1/admin/audit", query_string={"user_id": "nope"}, headers=admin_headers
        )
        assert response.status_code == 422

    def test_admin_actions_are_audited(self, client: FlaskClient, admin_headers: dict) -> None:
        second_id, _ = _second_user(client)
        client.post(
            f"/api/v1/admin/users/{second_id}/role",
            json={"role": "admin"},
            headers=admin_headers,
        )
        entries = list(_db()["audit_logs"].find({"action": "admin.role_change"}))
        assert len(entries) == 1
        assert entries[0]["details"]["new_role"] == "admin"


# --------------------------------------------------------------------- Phase 2


class TestDeleteUser:
    def test_anonymous_is_401(self, client: FlaskClient) -> None:
        assert client.delete("/api/v1/admin/users/507f1f77bcf86cd799439011").status_code == 401

    def test_regular_user_is_403(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.delete(
            "/api/v1/admin/users/507f1f77bcf86cd799439011", headers=auth_headers
        )
        assert response.status_code == 403

    def test_cannot_delete_self(self, client: FlaskClient, admin_headers: dict) -> None:
        me = client.get("/api/v1/auth/me", headers=admin_headers).get_json()
        response = client.delete(f"/api/v1/admin/users/{me['id']}", headers=admin_headers)
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "self_modification_forbidden"
        assert client.get("/api/v1/auth/me", headers=admin_headers).status_code == 200

    def test_unknown_user_is_404(self, client: FlaskClient, admin_headers: dict) -> None:
        response = client.delete(
            "/api/v1/admin/users/507f1f77bcf86cd799439011", headers=admin_headers
        )
        assert response.status_code == 404

    def test_invalid_id_is_422(self, client: FlaskClient, admin_headers: dict) -> None:
        response = client.delete("/api/v1/admin/users/not-an-object-id", headers=admin_headers)
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "invalid_id"

    def test_deletes_user_data_and_revokes_sessions(
        self, client: FlaskClient, admin_headers: dict
    ) -> None:
        target_id, target_headers = _second_user(client)
        # The target owns a transaction and a refresh token.
        created = client.post(
            "/api/v1/transactions",
            json={"type": "expense", "amount": "10.500", "date": "2026-12-04T00:00:00Z"},
            headers=target_headers,
        )
        assert created.status_code == 201

        response = client.delete(f"/api/v1/admin/users/{target_id}", headers=admin_headers)
        assert response.status_code == 200, response.get_json()
        body = response.get_json()
        assert body["deleted"] is True
        assert body["user_id"] == target_id
        assert body["counts"]["transactions"] == 1
        assert body["counts"]["users"] == 1

        # The target's access token no longer resolves to an account.
        assert client.get("/api/v1/auth/me", headers=target_headers).status_code == 401
        # The account and its data are gone.
        with_admin = client.get("/api/v1/admin/users", headers=admin_headers).get_json()
        assert all(item["id"] != target_id for item in with_admin["items"])

    def test_deletion_is_audited_with_target_and_counts(
        self, client: FlaskClient, admin_headers: dict
    ) -> None:
        target_id, _ = _second_user(client)
        client.delete(f"/api/v1/admin/users/{target_id}", headers=admin_headers)
        entries = list(_db()["audit_logs"].find({"action": "admin.user_deleted"}))
        assert len(entries) == 1
        details = entries[0]["details"]
        assert details["target_user_id"] == target_id
        assert details["deleted_users"] == 1
        assert "deleted_sessions" in details
