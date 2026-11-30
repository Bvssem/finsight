"""Rate limiting tests (Flask-Limiter on auth endpoints)."""

from __future__ import annotations

import uuid

from app import create_app
from app.config import TestingConfig


class TestRateLimiting:
    def test_register_rate_limited(self) -> None:
        """The 4th registration in an hour from one IP returns 429."""
        cfg = TestingConfig()
        cfg.RATELIMIT_ENABLED = True  # enabled only for this test
        app = create_app(cfg)
        client = app.test_client()

        statuses = []
        for _ in range(4):
            response = client.post(
                "/api/v1/auth/register",
                json={
                    "email": f"user-{uuid.uuid4().hex[:10]}@example.tn",
                    "password": "MonMotDePasse123",
                    "full_name": "Utilisateur Test",
                },
            )
            statuses.append(response.status_code)

        assert statuses[:3] == [201, 201, 201]
        assert statuses[3] == 429

        # The 429 uses the uniform envelope and advertises Retry-After.
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"user-{uuid.uuid4().hex[:10]}@example.tn",
                "password": "MonMotDePasse123",
                "full_name": "Utilisateur Test",
            },
        )
        assert response.status_code == 429
        assert response.get_json()["error"]["code"] == "rate_limited"
        assert "Retry-After" in response.headers
