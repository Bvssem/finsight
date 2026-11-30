"""OpenAPI/Swagger template served by flasgger (development only)."""

from __future__ import annotations

from typing import Any

from flask import Flask


def swagger_template(app: Flask) -> dict[str, Any]:
    """Base Swagger template; endpoint docs come from route docstrings."""
    return {
        "swagger": "2.0",
        "info": {
            "title": "FinSight API",
            "description": (
                "Personal & professional financial analysis and accounting "
                "platform. All authenticated endpoints expect "
                "'Authorization: Bearer <token>'. Error responses use the "
                'envelope {"error": {"code", "message"}}.'
            ),
            "version": "1.0.0",
        },
        "basePath": "/",
        "securityDefinitions": {
            "bearerAuth": {
                "type": "apiKey",
                "name": "Authorization",
                "in": "header",
                "description": "JWT token with the 'Bearer ' prefix.",
            }
        },
        "consumes": ["application/json"],
        "produces": ["application/json"],
        "definitions": {
            "UserPublic": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "email": {"type": "string"},
                    "full_name": {"type": "string"},
                    "role": {"type": "string", "example": "user"},
                    "is_active": {"type": "boolean"},
                    "created_at": {"type": "string", "format": "date-time"},
                    "version": {"type": "integer"},
                },
            },
            "Error": {
                "type": "object",
                "properties": {
                    "error": {
                        "type": "object",
                        "properties": {
                            "code": {"type": "string"},
                            "message": {"type": "string"},
                        },
                    }
                },
            },
        },
    }
