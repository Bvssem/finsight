"""Versioned REST API (see app/api/v1)."""

from __future__ import annotations

from flask import Flask


def register_blueprints(app: Flask) -> None:
    """Register all API blueprints.

    Imported lazily so the environment/config is fully loaded before any
    module reads settings (e.g. AUTH_RATE_LIMITS).
    """
    from app.api.v1 import api_v1_bp

    app.register_blueprint(api_v1_bp)
