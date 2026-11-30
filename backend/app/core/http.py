"""Request helpers: client addressing and JSON body parsing."""

from __future__ import annotations

from typing import TypeVar

from flask import Request, current_app, request
from pydantic import BaseModel

from app.constants import ErrorCode
from app.core.errors import ApiError

T = TypeVar("T", bound=BaseModel)


def client_ip(req: Request) -> str:
    """Best-effort client IP.

    ``X-Forwarded-For`` is honored only when TRUST_PROXY is enabled (i.e. the
    API runs behind the reverse proxy). By default the socket address is used
    to avoid trivially spoofed headers driving rate limits or audit logs.
    """
    if current_app.config.get("TRUST_PROXY", False):
        forwarded = req.headers.get("X-Forwarded-For", "")
        if forwarded:
            return forwarded.split(",")[0].strip()[:64]
    return (req.remote_addr or "unknown")[:64]


def client_user_agent(req: Request) -> str:
    """Truncated user agent for audit logs."""
    return (req.headers.get("User-Agent", "") or "")[:512]


def parse_json_body[T: BaseModel](model: type[T]) -> T:
    """Parse and validate the request JSON body against a Pydantic model.

    Raises:
        ApiError: 400 when the body is not valid JSON.
        pydantic.ValidationError: handled globally as a 422.
    """
    data = request.get_json(silent=True)
    if data is None:
        raise ApiError(400, ErrorCode.BAD_JSON, "Request body must be valid JSON.")
    if not isinstance(data, dict):
        raise ApiError(400, ErrorCode.BAD_JSON, "Request body must be a JSON object.")
    return model.model_validate(data)
