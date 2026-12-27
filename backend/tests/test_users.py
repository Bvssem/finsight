"""Users endpoints tests: profile update, password change with session
rotation, revocation of other sessions, validation and audit trail."""

from __future__ import annotations

from typing import Any

from flask import Flask


class TestProfileUpdate:
    def test_requires_authentication(self, client):
        response = client.patch("/api/v1/users/me", json={"full_name": "X"})
        assert response.status_code == 401

    def test_renames_the_user(self, client, auth_headers):
        response = client.patch(
            "/api/v1/users/me",
            json={"full_name": "Claire Dupont-Martin"},
            headers=auth_headers,
        )
        assert response.status_code == 200, response.get_json()
        body = response.get_json()
        assert body["full_name"] == "Claire Dupont-Martin"
        assert body["email"] == "claire@example.tn"
        assert body["version"] == 2

    def test_rename_reflected_on_auth_me(self, client, auth_headers):
        client.patch("/api/v1/users/me", json={"full_name": "Nouveau Nom"}, headers=auth_headers)
        me = client.get("/api/v1/auth/me", headers=auth_headers)
        assert me.get_json()["full_name"] == "Nouveau Nom"

    def test_noop_rename_keeps_version(self, client, auth_headers, registered):
        response = client.patch(
            "/api/v1/users/me",
            json={"full_name": registered["user"]["full_name"]},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["version"] == 1

    def test_rejects_blank_name(self, client, auth_headers):
        response = client.patch("/api/v1/users/me", json={"full_name": "   "}, headers=auth_headers)
        assert response.status_code == 422

    def test_rejects_missing_body(self, client, auth_headers):
        response = client.patch("/api/v1/users/me", json={}, headers=auth_headers)
        assert response.status_code == 422

    def test_profile_update_is_audited(self, app, client, auth_headers):
        client.patch("/api/v1/users/me", json={"full_name": "Audité"}, headers=auth_headers)
        with app.app_context():
            actions = [
                entry["action"]
                for entry in app.extensions["mongo"]["db"]["audit_logs"].find(
                    {"action": "user.update"}
                )
            ]
        assert actions


class TestPasswordChange:
    def test_changes_password_and_returns_fresh_tokens(self, client, auth_headers):
        response = client.patch(
            "/api/v1/users/me/password",
            json={
                "current_password": "MonMotDePasse123",
                "new_password": "NouveauMotDePasse456",
            },
            headers=auth_headers,
        )
        assert response.status_code == 200, response.get_json()
        body = response.get_json()
        assert body["user"]["full_name"] == "Claire Dupont"
        assert body["access_token"] and body["refresh_token"]
        assert body["token_type"] == "Bearer"

        # The new pair actually works…
        me = client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}
        )
        assert me.status_code == 200
        # …and the new password authenticates.
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "claire@example.tn", "password": "NouveauMotDePasse456"},
        )
        assert login.status_code == 200

    def test_wrong_current_password_is_rejected(self, client, auth_headers):
        response = client.patch(
            "/api/v1/users/me/password",
            json={"current_password": "MauvaisMotDePasse", "new_password": "AutreMotDePasse789"},
            headers=auth_headers,
        )
        assert response.status_code == 403
        assert response.get_json()["error"]["code"] == "current_password_invalid"
        # The old password still works.
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "claire@example.tn", "password": "MonMotDePasse123"},
        )
        assert login.status_code == 200

    def test_weak_new_password_is_rejected(self, client, auth_headers):
        response = client.patch(
            "/api/v1/users/me/password",
            json={"current_password": "MonMotDePasse123", "new_password": "password1234"},
            headers=auth_headers,
        )
        assert response.status_code == 422
        body = response.get_json()["error"]
        assert body["code"] == "weak_password"
        assert body["details"]["reason"] == "too_common"

    def test_same_password_is_rejected(self, client, auth_headers):
        response = client.patch(
            "/api/v1/users/me/password",
            json={
                "current_password": "MonMotDePasse123",
                "new_password": "MonMotDePasse123",
            },
            headers=auth_headers,
        )
        assert response.status_code == 422
        body = response.get_json()["error"]
        assert body["code"] == "validation_error"
        assert body["details"]["reason"] == "same_password"

    def test_old_refresh_token_is_revoked_after_change(self, client, auth_headers, registered):
        old_refresh = registered["refresh_token"]
        changed = client.patch(
            "/api/v1/users/me/password",
            json={
                "current_password": "MonMotDePasse123",
                "new_password": "NouveauMotDePasse456",
            },
            headers=auth_headers,
        )
        assert changed.status_code == 200

        # Replaying the revoked refresh token is treated as theft: 401.
        replay = client.post(
            "/api/v1/auth/refresh",
            headers={"Authorization": f"Bearer {old_refresh}"},
        )
        assert replay.status_code == 401

    def test_other_sessions_are_revoked(self, client, registered, auth_headers):
        # A second, independent login (another device).
        second_login = client.post(
            "/api/v1/auth/login",
            json={"email": "claire@example.tn", "password": "MonMotDePasse123"},
        )
        assert second_login.status_code == 200
        second_refresh = second_login.get_json()["refresh_token"]

        response = client.patch(
            "/api/v1/users/me/password",
            json={
                "current_password": "MonMotDePasse123",
                "new_password": "NouveauMotDePasse456",
            },
            headers=auth_headers,
        )
        assert response.status_code == 200

        other = client.post(
            "/api/v1/auth/refresh",
            headers={"Authorization": f"Bearer {second_refresh}"},
        )
        assert other.status_code == 401

    def test_new_session_refreshes_normally(self, client, auth_headers):
        changed = client.patch(
            "/api/v1/users/me/password",
            json={
                "current_password": "MonMotDePasse123",
                "new_password": "NouveauMotDePasse456",
            },
            headers=auth_headers,
        )
        new_refresh = changed.get_json()["refresh_token"]
        refreshed = client.post(
            "/api/v1/auth/refresh",
            headers={"Authorization": f"Bearer {new_refresh}"},
        )
        assert refreshed.status_code == 200

    def test_password_change_is_audited(self, app, client, auth_headers):
        client.patch(
            "/api/v1/users/me/password",
            json={
                "current_password": "MonMotDePasse123",
                "new_password": "NouveauMotDePasse456",
            },
            headers=auth_headers,
        )
        with app.app_context():
            entries = list(
                app.extensions["mongo"]["db"]["audit_logs"].find({"action": "user.password_change"})
            )
        assert len(entries) == 1
        # Audit entries never contain credentials.
        assert "password" not in str(entries[0]["details"]).lower() or not entries[0]["details"]

    def test_requires_authentication(self, client):
        response = client.patch(
            "/api/v1/users/me/password",
            json={"current_password": "a", "new_password": "b"},
        )
        assert response.status_code == 401


# --------------------------------------------------------------------- Phase 2

USER_SCOPED_COLLECTIONS = (
    "users",
    "accounts",
    "entities",
    "categories",
    "transactions",
    "budgets",
    "imports",
    "bank_links",
    "journal_entries",
    "vat_settings",  # Phase 6: configurable VAT rates are user-scoped
    "ledger_accounts",
    "assets",
    "notifications",
    "notification_settings",
    "expense_reports",  # Phase 7: notes de frais are user-scoped
    "scope_models",  # task 9: scope classifier metadata is user-scoped
    "refresh_tokens",
)


def _count_for(app: Flask, collection: str, user_id: Any) -> int:
    """Rows of one user-scoped collection for the deleted user's id."""
    with app.app_context():
        db = app.extensions["mongo"]["db"]
        if collection == "users":
            return db[collection].count_documents({"_id": user_id})
        return db[collection].count_documents({"user_id": user_id})


def _seed_transaction(client, headers: dict[str, str]) -> str:
    listing = client.get("/api/v1/categories", query_string={"kind": "expense"}, headers=headers)
    category_id = listing.get_json()["items"][0]["id"]
    response = client.post(
        "/api/v1/transactions",
        json={
            "type": "expense",
            "amount": "45.505",
            "date": "2026-12-03T00:00:00Z",
            "category_id": category_id,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["id"]


class TestDataExport:
    def test_requires_authentication(self, client):
        assert client.get("/api/v1/users/me/export").status_code == 401

    def test_contains_profile_counts_and_seeded_sections(self, client, auth_headers, registered):
        response = client.get("/api/v1/users/me/export", headers=auth_headers)
        assert response.status_code == 200, response.get_json()
        body = response.get_json()

        assert body["user"]["email"] == "claire@example.tn"
        assert body["user"]["_id"] == registered["user"]["id"]
        assert body["exported_at"]
        # Registration seeds the default categories and the chart of accounts.
        assert body["counts"]["categories"] > 0
        assert body["counts"]["ledger_accounts"] > 0
        assert body["counts"]["entities"] == 0
        assert body["counts"]["transactions"] == 0
        assert len(body["categories"]) == body["counts"]["categories"]
        # Ids are strings, not ObjectId blobs.
        assert isinstance(body["categories"][0]["_id"], str)

    def test_includes_transactions_with_exact_tnd_amounts(self, client, auth_headers):
        _seed_transaction(client, auth_headers)
        body = client.get("/api/v1/users/me/export", headers=auth_headers).get_json()
        assert body["counts"]["transactions"] == 1
        transaction = body["transactions"][0]
        # Decimal128 -> string with exactly 3 decimals (millimes).
        assert transaction["amount"] == "45.505"
        assert transaction["currency"] == "TND"

    def test_never_contains_another_users_data(
        self, client, auth_headers, registered, second_user_headers
    ):
        _seed_transaction(client, second_user_headers)
        body = client.get("/api/v1/users/me/export", headers=auth_headers).get_json()
        assert body["counts"]["transactions"] == 0
        # Every exported row belongs to the requesting user, never to anyone else.
        own_id = registered["user"]["id"]
        for section in ("categories", "transactions", "ledger_accounts"):
            assert all(row["user_id"] == own_id for row in body[section])

    def test_is_audited_and_reads_nothing(self, app, client, auth_headers):
        _seed_transaction(client, auth_headers)
        assert client.get("/api/v1/users/me/export", headers=auth_headers).status_code == 200
        assert client.get("/api/v1/users/me/export", headers=auth_headers).status_code == 200

        with app.app_context():
            entries = list(
                app.extensions["mongo"]["db"]["audit_logs"].find({"action": "data.export"})
            )
        assert len(entries) == 2

        listing = client.get("/api/v1/transactions", headers=auth_headers).get_json()
        assert listing["total"] == 1  # export must not mutate anything


class TestAccountDeletion:
    def test_requires_authentication(self, client):
        response = client.post(
            "/api/v1/users/me/delete", json={"current_password": "MonMotDePasse123"}
        )
        assert response.status_code == 401

    def test_missing_body_is_422(self, client, auth_headers):
        response = client.post("/api/v1/users/me/delete", json={}, headers=auth_headers)
        assert response.status_code == 422

    def test_wrong_password_is_rejected_and_deletes_nothing(
        self, app, client, auth_headers, registered
    ):
        from bson import ObjectId

        user_id = ObjectId(registered["user"]["id"])
        _seed_transaction(client, auth_headers)
        response = client.post(
            "/api/v1/users/me/delete",
            json={"current_password": "FauxMotDePasse999"},
            headers=auth_headers,
        )
        assert response.status_code == 403
        assert response.get_json()["error"]["code"] == "current_password_invalid"
        assert _count_for(app, "users", user_id) == 1
        assert _count_for(app, "transactions", user_id) == 1

    def test_deletes_every_user_scoped_collection(self, app, client, auth_headers, registered):
        import io

        from bson import ObjectId

        user_id = ObjectId(registered["user"]["id"])
        _seed_transaction(client, auth_headers)
        form = {"file": (io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64), "recu.png")}
        upload = client.post(
            "/api/v1/documents",
            data=form,
            headers=auth_headers,
            content_type="multipart/form-data",
        )
        assert upload.status_code == 201, upload.get_json()

        response = client.post(
            "/api/v1/users/me/delete",
            json={"current_password": "MonMotDePasse123"},
            headers=auth_headers,
        )
        assert response.status_code == 200, response.get_json()
        body = response.get_json()
        assert body["deleted"] is True
        assert body["user_id"] == registered["user"]["id"]
        assert body["counts"]["transactions"] == 1
        assert body["counts"]["documents"] == 1
        assert body["counts"]["users"] == 1

        for collection in USER_SCOPED_COLLECTIONS:
            assert _count_for(app, collection, user_id) == 0, collection

        # GridFS chunks are gone too (not just the fs.files metadata).
        with app.app_context():
            db = app.extensions["mongo"]["db"]
            assert db["fs.chunks"].count_documents({}) == 0

    def test_audit_trail_retains_the_deletion_entry(self, app, client, auth_headers, registered):
        from bson import ObjectId

        client.post(
            "/api/v1/users/me/delete",
            json={"current_password": "MonMotDePasse123"},
            headers=auth_headers,
        )
        with app.app_context():
            entries = list(
                app.extensions["mongo"]["db"]["audit_logs"].find(
                    {"action": "data.deletion", "user_id": ObjectId(registered["user"]["id"])}
                )
            )
        assert len(entries) == 1
        details = entries[0]["details"]
        assert details["deleted_users"] == 1
        # The sanitizer keeps "deleted_sessions" (never a *token* key) and
        # no email is retained in the audit trail.
        assert "deleted_sessions" in details
        assert "email" not in str(details)

    def test_sessions_die_and_email_becomes_reusable(
        self, client, auth_headers, refresh_headers, user_payload
    ):
        assert (
            client.post(
                "/api/v1/users/me/delete",
                json={"current_password": "MonMotDePasse123"},
                headers=auth_headers,
            ).status_code
            == 200
        )
        # Access token no longer resolves to a user.
        assert client.get("/api/v1/auth/me", headers=auth_headers).status_code == 401
        # The refresh token was physically deleted.
        assert client.post("/api/v1/auth/refresh", headers=refresh_headers).status_code == 401
        # The email is free again.
        again = client.post("/api/v1/auth/register", json=user_payload)
        assert again.status_code == 201, again.get_json()

    def test_other_users_data_is_untouched(
        self, app, client, auth_headers, registered, second_user_headers
    ):
        from bson import ObjectId

        _seed_transaction(client, second_user_headers)
        deleted_id = ObjectId(registered["user"]["id"])

        response = client.post(
            "/api/v1/users/me/delete",
            json={"current_password": "MonMotDePasse123"},
            headers=auth_headers,
        )
        assert response.status_code == 200

        # The other account keeps its profile, its transaction and its tokens.
        assert client.get("/api/v1/auth/me", headers=second_user_headers).status_code == 200
        listing = client.get("/api/v1/transactions", headers=second_user_headers).get_json()
        assert listing["total"] == 1
        with app.app_context():
            db = app.extensions["mongo"]["db"]
            assert db["transactions"].count_documents({"user_id": deleted_id}) == 0
            assert db["transactions"].count_documents({}) == 1
