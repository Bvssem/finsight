"""API transport-security hooks (Sprint 8).

Talisman already sets CSP / HSTS / X-Frame-Options / X-Content-Type-Options
(see :mod:`app.extensions`). What it does not do is stop intermediary caches
from storing **authenticated API responses** — tokens, balances and audit
data must never live in a shared cache. This module pins::

    Cache-Control: no-store, max-age=0
    Pragma: no-cache

on every ``/api/`` response that does not already carry a deliberate
``Cache-Control`` policy (the export endpoints ship their own
``private, no-store``). ``after_request`` runs for handled errors too, so
error envelopes are covered as well.
"""

from __future__ import annotations

from flask import Flask, Response, request

_CACHE_CONTROL_VALUE = "no-store, max-age=0"


def register_api_cache_policy(app: Flask) -> None:
    """Forbid caching of API responses (incl. error envelopes)."""

    @app.after_request
    def _forbid_api_caching(response: Response) -> Response:
        if request.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", _CACHE_CONTROL_VALUE)
            response.headers["Pragma"] = "no-cache"
        return response
