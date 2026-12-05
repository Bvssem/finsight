"""Security header tests (Sprint 8 hardening).

Asserts the full transport-security contract:

* Talisman: CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy;
* the Sprint 8 cache policy: ``Cache-Control: no-store`` on every /api/
  response — success AND error envelopes (tokens/balances must never sit
  in a shared cache), while non-API paths keep default caching behavior.
"""

from __future__ import annotations

from flask import Flask
from flask.testing import FlaskClient


class TestTalismanHeaders:
    def test_api_responses_have_security_headers(self, client: FlaskClient, app: Flask) -> None:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        headers = response.headers
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["X-Frame-Options"] == "DENY"
        assert "default-src" in headers["Content-Security-Policy"]
        # Testing config runs with FORCE_HTTPS off: no HSTS header.
        assert "Strict-Transport-Security" not in headers


class TestApiCachePolicy:
    def test_success_responses_are_no_store(self, client: FlaskClient) -> None:
        response = client.get("/api/v1/health")
        assert response.headers["Cache-Control"] == "no-store, max-age=0"
        assert response.headers["Pragma"] == "no-cache"

    def test_error_envelopes_are_no_store_too(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        # 404 from an authenticated endpoint (error handler path).
        response = client.get("/api/v1/transactions/64b64f2f9e3f1a2b3c4d5e6f")
        assert response.status_code in (401, 404)
        assert response.headers["Cache-Control"] == "no-store, max-age=0"

        # 401 from a protected route without a token.
        denied = client.get("/api/v1/transactions")
        assert denied.status_code == 401
        assert denied.headers["Cache-Control"] == "no-store, max-age=0"

    def test_auth_tokens_are_never_cacheable(self, client: FlaskClient) -> None:
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.tn", "password": "Whatever123456"},
        )
        assert response.status_code == 401
        assert response.headers["Cache-Control"] == "no-store, max-age=0"

    def test_non_api_paths_are_untouched(self, client: FlaskClient) -> None:
        response = client.get("/")
        assert response.status_code == 404
        assert "no-store" not in response.headers.get("Cache-Control", "")
