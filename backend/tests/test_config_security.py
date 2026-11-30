"""Configuration and security-header hardening tests."""

from __future__ import annotations

import pytest

from app import create_app
from app.config import TestingConfig


class TestSecretValidation:
    """The API must refuse to start with a missing or weak JWT secret."""

    def test_refuses_to_start_without_secret(self) -> None:
        cfg = TestingConfig()
        cfg.JWT_SECRET_KEY = ""
        with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
            create_app(cfg)

    def test_refuses_to_start_with_short_secret(self) -> None:
        cfg = TestingConfig()
        cfg.JWT_SECRET_KEY = "x" * 31
        with pytest.raises(RuntimeError, match="at least 32"):
            create_app(cfg)

    def test_starts_with_strong_secret(self, app) -> None:
        assert app.config["JWT_ACCESS_TOKEN_EXPIRES"].total_seconds() == 15 * 60
        assert app.config["JWT_REFRESH_TOKEN_EXPIRES"].total_seconds() == 7 * 24 * 3600


class TestSecurityHeaders:
    def test_security_headers_present(self, client) -> None:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.headers.get("X-Content-Type-Options") == "nosniff"
        assert response.headers.get("X-Frame-Options") == "DENY"
        assert "strict-origin-when-cross-origin" in response.headers.get("Referrer-Policy", "")
        assert "default-src 'self'" in response.headers.get("Content-Security-Policy", "")

    def test_cors_allowed_origin(self, client) -> None:
        response = client.get("/api/v1/health", headers={"Origin": "http://localhost:8081"})
        assert response.headers.get("Access-Control-Allow-Origin") == "http://localhost:8081"

    def test_cors_unknown_origin_gets_no_allow_header(self, client) -> None:
        response = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
        assert response.headers.get("Access-Control-Allow-Origin") is None

    def test_health_endpoint(self, client) -> None:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.get_json() == {"status": "ok"}
