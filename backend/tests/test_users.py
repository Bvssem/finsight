"""Users endpoints tests: profile update, password change with session
rotation, revocation of other sessions, validation and audit trail."""

from __future__ import annotations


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
