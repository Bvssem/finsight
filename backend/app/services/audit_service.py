"""Audit logging service.

Audit entries never contain credentials or tokens: keys carrying sensitive
markers are filtered defensively before persistence (defense in depth —
callers already must not pass secrets).
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from flask import Request, current_app

from app.constants import AuditAction
from app.core.http import client_ip, client_user_agent
from app.core.tokens import utcnow
from app.repositories.audit_logs import AuditLogsRepository

_SENSITIVE_MARKERS = ("password", "token", "secret", "authorization", "cookie")


class AuditService:
    """Writes security-relevant events to the ``audit_logs`` collection."""

    def __init__(self, repository: AuditLogsRepository) -> None:
        self._repository = repository

    def log(
        self,
        action: AuditAction,
        *,
        user_id: ObjectId | None = None,
        request: Request | None = None,
        **details: Any,
    ) -> None:
        """Record an audit event.

        Auditing must never break the request path: write failures are logged
        server-side and swallowed.
        """
        entry = {
            "action": action.value,
            "user_id": user_id,
            "ip": client_ip(request) if request is not None else None,
            "user_agent": client_user_agent(request) if request is not None else None,
            "ts": utcnow(),
            "details": self._sanitize(details),
        }
        try:
            self._repository.insert(entry)
        except Exception:
            current_app.logger.warning("Failed to write audit log entry", exc_info=True)

    def _sanitize(self, details: dict[str, Any]) -> dict[str, Any]:
        return {
            key: value
            for key, value in details.items()
            if not any(marker in key.lower() for marker in _SENSITIVE_MARKERS)
        }
