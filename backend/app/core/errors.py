"""Uniform API error handling.

Every error response uses the envelope::

    {"error": {"code": "<machine_code>", "message": "<human_message>"}}

with optional ``details`` for validation errors. Stack traces and internal
details are never exposed to clients; unexpected exceptions are logged
server-side and returned as a generic 500.
"""

from __future__ import annotations

import contextlib
import logging
from typing import Any

from flask import Flask, Response, jsonify
from pydantic import ValidationError
from pymongo.errors import DuplicateKeyError
from werkzeug.exceptions import HTTPException

from app.constants import ErrorCode

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """Domain error carrying an HTTP status and a machine-readable code."""

    def __init__(self, status_code: int, code: str, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def error_response(
    status_code: int, code: str, message: str, details: Any = None
) -> tuple[Response, int]:
    """Build the uniform error envelope."""
    payload: dict[str, Any] = {"error": {"code": code, "message": message}}
    if details:
        payload["error"]["details"] = details
    return jsonify(payload), status_code


_HTTP_CODE_MAP: dict[int, tuple[str, str]] = {
    400: (ErrorCode.BAD_REQUEST, "Bad request."),
    401: (ErrorCode.UNAUTHORIZED, "Authentication required."),
    403: (ErrorCode.FORBIDDEN, "You do not have access to this resource."),
    404: (ErrorCode.NOT_FOUND, "Resource not found."),
    405: (ErrorCode.METHOD_NOT_ALLOWED, "Method not allowed."),
    409: (ErrorCode.CONFLICT, "Conflict with existing data."),
    413: (ErrorCode.PAYLOAD_TOO_LARGE, "Request payload too large."),
    415: (ErrorCode.UNSUPPORTED_MEDIA_TYPE, "Unsupported media type."),
    422: (ErrorCode.VALIDATION_ERROR, "Validation failed."),
    429: (ErrorCode.RATE_LIMITED, "Too many requests. Please slow down."),
}


def register_error_handlers(app: Flask) -> None:
    """Attach all error handlers to the application."""

    @app.errorhandler(ApiError)
    def handle_api_error(err: ApiError) -> tuple[Response, int]:
        return error_response(err.status_code, err.code, err.message, err.details)

    @app.errorhandler(ValidationError)
    def handle_validation_error(err: ValidationError) -> tuple[Response, int]:
        details = [
            {"field": ".".join(str(part) for part in error["loc"]), "message": error["msg"]}
            for error in err.errors()
        ]
        return error_response(422, ErrorCode.VALIDATION_ERROR, "Validation failed.", details)

    @app.errorhandler(DuplicateKeyError)
    def handle_duplicate_key(_: DuplicateKeyError) -> tuple[Response, int]:
        logger.warning("Duplicate key conflict", exc_info=True)
        return error_response(409, ErrorCode.CONFLICT, "Conflict with existing data.")

    @app.errorhandler(HTTPException)
    def handle_http_exception(err: HTTPException) -> tuple[Response, int]:
        code, message = _HTTP_CODE_MAP.get(
            err.code or 500, (ErrorCode.INTERNAL_ERROR, "An unexpected error occurred.")
        )
        response, status = error_response(err.code or 500, code, message)
        # Preserve rate-limit headers (Retry-After) when present. Werkzeug
        # exceptions do not expose .headers directly, so read them defensively.
        if err.code == 429:
            with contextlib.suppress(Exception):
                retry_after = err.get_response().headers.get("Retry-After")
                if retry_after:
                    response.headers["Retry-After"] = retry_after
        return response, status

    @app.errorhandler(Exception)
    def handle_unexpected(err: Exception) -> tuple[Response, int]:
        app.logger.exception("Unhandled exception: %s", err)
        return error_response(500, ErrorCode.INTERNAL_ERROR, "An internal error occurred.")


def register_jwt_callbacks(jwt: Any) -> None:
    """Convert flask-jwt-extended failures to the uniform error envelope."""

    @jwt.expired_token_loader
    def expired_token_loader(jwt_header: dict, jwt_payload: dict) -> tuple[Response, int]:
        return error_response(401, ErrorCode.TOKEN_EXPIRED, "The token has expired.")

    @jwt.invalid_token_loader
    def invalid_token_loader(reason: str) -> tuple[Response, int]:
        return error_response(401, ErrorCode.INVALID_TOKEN, "Invalid authentication token.")

    @jwt.unauthorized_loader
    def unauthorized_loader(reason: str) -> tuple[Response, int]:
        return error_response(401, ErrorCode.UNAUTHORIZED, "Authentication required.")

    @jwt.revoked_token_loader
    def revoked_token_loader(jwt_header: dict, jwt_payload: dict) -> tuple[Response, int]:
        return error_response(401, ErrorCode.INVALID_TOKEN, "The token has been revoked.")

    @jwt.needs_fresh_token_loader
    def needs_fresh_token_loader(jwt_header: dict, jwt_payload: dict) -> tuple[Response, int]:
        return error_response(401, ErrorCode.FRESH_TOKEN_REQUIRED, "A fresh token is required.")
