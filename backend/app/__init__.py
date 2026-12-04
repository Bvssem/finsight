"""FinSight API — Flask application factory.

Layered architecture::

    routes (app/api)  ->  services (app/services)  ->  repositories (app/repositories)  ->  MongoDB

Blueprint modules are imported lazily inside ``create_app`` so that the
environment (and an optional local ``.env``) is fully loaded before any
module reads settings.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from flask import Flask

from app.config import BaseConfig, load_config


def create_app(config: str | Mapping[str, Any] | BaseConfig | None = None) -> Flask:
    """Create and configure the FinSight Flask application.

    Args:
        config: environment name ("development"/"testing"/"production"),
            a ``BaseConfig`` instance, or a mapping of overrides.
            ``None`` selects via the ``APP_ENV`` variable.

    Raises:
        RuntimeError: if required secrets (JWT_SECRET_KEY) are missing or too
            short, or if MongoDB is unreachable. The API must refuse to start
            in those cases.
    """
    # Local development convenience only: load .env when present. Production
    # and test runs must rely on real environment variables. load_dotenv()
    # never overrides variables that are already set.
    app_env = os.environ.get("APP_ENV", "development")
    if app_env == "development":
        from dotenv import load_dotenv

        load_dotenv()

    cfg = load_config(config)
    cfg.validate()

    app = Flask(__name__)
    app.config.from_object(cfg)
    _configure_logging(app)

    # Import after configuration is ready (modules may read settings at import).
    from app.core.errors import register_error_handlers
    from app.core.security import register_api_cache_policy
    from app.db.mongo import init_db
    from app.extensions import init_extensions

    init_db(app)
    init_extensions(app)

    from app.api import register_blueprints

    register_blueprints(app)
    register_error_handlers(app)
    register_api_cache_policy(app)

    app.logger.info("FinSight API started (env=%s)", app.config["APP_ENV"])
    return app


def _configure_logging(app: Flask) -> None:
    """Basic logging setup; production deployments ship their own handlers."""
    level = "DEBUG" if app.config["DEBUG"] else "INFO"
    if app.config["TESTING"]:
        level = "WARNING"
    app.logger.setLevel(level)
