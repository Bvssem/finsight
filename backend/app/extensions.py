"""Flask extension instances and initialization.

Extension objects are created once here and bound to the app in
``init_extensions`` (called by the application factory).
"""

from __future__ import annotations

from flasgger import Swagger
from flask import Flask
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_talisman import Talisman

jwt = JWTManager()
limiter = Limiter(key_func=get_remote_address)
cors = CORS()
talisman = Talisman()

# Strict Content-Security-Policy used when the Swagger UI is disabled.
_CSP_STRICT = {
    "default-src": ["'self'"],
    "img-src": ["'self'", "data:"],
    "style-src": ["'self'"],
    "script-src": ["'self'"],
    "object-src": ["'none'"],
    "frame-ancestors": ["'none'"],
    "base-uri": ["'self'"],
}

# Relaxed policy for development only, where the Swagger UI is exposed.
_CSP_WITH_DOCS = {
    **_CSP_STRICT,
    "style-src": ["'self'", "'unsafe-inline'"],
    "script-src": ["'self'", "'unsafe-inline'"],
}


def init_extensions(app: Flask) -> None:
    """Bind all extensions to the application."""
    from app.core.errors import register_jwt_callbacks

    jwt.init_app(app)
    register_jwt_callbacks(jwt)

    # Flask-Limiter reads RATELIMIT_* keys from app config.
    limiter.init_app(app)

    # CORS restricted to the configured allow-list, API routes only.
    cors.init_app(
        app,
        resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}},
        supports_credentials=False,
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    )

    # Security headers: CSP, HSTS (when HTTPS), X-Content-Type-Options,
    # X-Frame-Options, Referrer-Policy.
    talisman.init_app(
        app,
        force_https=app.config["FORCE_HTTPS"],
        force_file_save=False,
        content_security_policy=_CSP_WITH_DOCS if app.config["ENABLE_SWAGGER"] else _CSP_STRICT,
        strict_transport_security=app.config["FORCE_HTTPS"],
        referrer_policy="strict-origin-when-cross-origin",
        frame_options="DENY",
    )

    if app.config["ENABLE_SWAGGER"]:
        from app.api.docs import swagger_template

        Swagger(app, template=swagger_template(app))
