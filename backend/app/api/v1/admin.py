"""Admin console endpoints (mounted under /api/v1/admin).

Every route requires an **active admin** verified against the database at
request time (see :func:`app.core.guards.admin_required`) — a demoted or
disabled admin loses access immediately, even with a live access token.
All mutations are audit-logged with the acting admin's identity.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity
from pydantic import BaseModel, Field, ValidationError

from app.api.dependencies import get_admin_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.guards import admin_required
from app.core.http import parse_json_body

bp = Blueprint("admin", __name__, url_prefix="/admin")


class RoleChange(BaseModel):
    """Payload for POST /admin/users/<id>/role."""

    role: str = Field(min_length=1, max_length=16)


class _PageParams(BaseModel):
    """Shared pagination + filter parsing for the read endpoints."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


def _object_id_or_422(raw_id: str) -> ObjectId:
    """Parse a path parameter as an ObjectId (uniform 422 on bad format)."""
    if not ObjectId.is_valid(raw_id):
        raise ApiError(422, ErrorCode.INVALID_ID, "The id is malformed.")
    return ObjectId(raw_id)


def _parse_page(default_size: int = 20) -> tuple[int, int]:
    """Validate ?page & ?page_size query parameters."""
    raw = request.args.to_dict()
    raw.setdefault("page_size", str(default_size))
    try:
        params = _PageParams.model_validate(raw)
    except ValidationError as exc:
        raise ApiError(
            422,
            ErrorCode.VALIDATION_ERROR,
            "Validation failed.",
            details=[
                {"field": ".".join(str(part) for part in error["loc"]), "message": error["msg"]}
                for error in exc.errors()
            ],
        ) from exc
    return params.page, params.page_size


@bp.get("/stats")
@admin_required
def stats():
    """Platform-wide statistics for the admin dashboard
    ---
    tags: [Admin]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: User/transaction/budget/import/journal/asset/audit counters.
        schema:
          type: object
          properties:
            users:
              type: object
              properties:
                total: {type: integer}
                active: {type: integer}
                admins: {type: integer}
                new_last_30_days: {type: integer}
            transactions: {type: integer}
            budgets: {type: integer}
            imports: {type: integer}
            journal_entries: {type: integer}
            assets: {type: integer}
            audit_entries: {type: integer}
      401: {description: unauthorized}
      403: {description: forbidden (not an active admin)}
    """
    return jsonify(get_admin_service().stats()), 200


@bp.get("/users")
@admin_required
def users():
    """List users with their transaction counts
    ---
    tags: [Admin]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: q, type: string, required: false,
         description: "Case-insensitive substring on email or full name."}
      - {in: query, name: page, type: integer, required: false, example: 1}
      - {in: query, name: page_size, type: integer, required: false, example: 20}
    responses:
      200:
        description: Users, newest registration first.
        schema:
          type: object
          properties:
            items:
              type: array
              items:
                type: object
                properties:
                  id: {type: string}
                  email: {type: string}
                  full_name: {type: string}
                  role: {type: string}
                  is_active: {type: boolean}
                  created_at: {type: string, format: date-time}
                  version: {type: integer}
                  transaction_count: {type: integer}
            page: {type: integer}
            page_size: {type: integer}
            total: {type: integer}
      401: {description: unauthorized}
      403: {description: forbidden}
    """
    page, page_size = _parse_page()
    result = get_admin_service().users(
        page=page, page_size=page_size, q=request.args.get("q") or None
    )
    return jsonify(result), 200


@bp.post("/users/<user_id>/role")
@admin_required
def set_role(user_id: str):
    """Promote or demote one user (never yourself)
    ---
    tags: [Admin]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [role]
            properties:
              role: {type: string, enum: [user, admin]}
    responses:
      200:
        description: The updated user.
        schema: {$ref: '#/definitions/UserPublic'}
      401: {description: unauthorized}
      403: {description: forbidden}
      404: {description: not_found}
      409: {description: self_modification_forbidden}
      422: {description: invalid_id / validation_error}
    """
    body = parse_json_body(RoleChange)
    result = get_admin_service().set_role(
        admin_id=ObjectId(get_jwt_identity()),
        target_user_id=_object_id_or_422(user_id),
        role=body.role,
        request=request,
    )
    return jsonify(result), 200


@bp.post("/users/<user_id>/disable")
@admin_required
def disable_user(user_id: str):
    """Disable an account and revoke all its sessions (never yourself)
    ---
    tags: [Admin]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: The updated user (is_active=false).
        schema: {$ref: '#/definitions/UserPublic'}
      401: {description: unauthorized}
      403: {description: forbidden}
      404: {description: not_found}
      409: {description: self_modification_forbidden}
      422: {description: invalid_id}
    """
    result = get_admin_service().set_active(
        admin_id=ObjectId(get_jwt_identity()),
        target_user_id=_object_id_or_422(user_id),
        is_active=False,
        request=request,
    )
    return jsonify(result), 200


@bp.post("/users/<user_id>/enable")
@admin_required
def enable_user(user_id: str):
    """Re-enable a disabled account
    ---
    tags: [Admin]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: The updated user (is_active=true).
        schema: {$ref: '#/definitions/UserPublic'}
      401: {description: unauthorized}
      403: {description: forbidden}
      404: {description: not_found}
      409: {description: self_modification_forbidden}
      422: {description: invalid_id}
    """
    result = get_admin_service().set_active(
        admin_id=ObjectId(get_jwt_identity()),
        target_user_id=_object_id_or_422(user_id),
        is_active=True,
        request=request,
    )
    return jsonify(result), 200


@bp.delete("/users/<user_id>")
@admin_required
def delete_user(user_id: str):
    """Permanently delete a user and all their data (never yourself)
    ---
    tags: [Admin]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: >
          The user and every owned document were deleted; `counts` lists the
          per-collection removals (sessions = refresh tokens). The audit
          trail keeps an `admin.user_deleted` entry.
        schema:
          type: object
          properties:
            deleted: {type: boolean, example: true}
            user_id: {type: string}
            counts:
              type: object
              additionalProperties: {type: integer}
      401: {description: unauthorized}
      403: {description: forbidden}
      404: {description: not_found}
      409: {description: self_modification_forbidden}
      422: {description: invalid_id}
    """
    result = get_admin_service().delete_user(
        admin_id=ObjectId(get_jwt_identity()),
        target_user_id=_object_id_or_422(user_id),
        request=request,
    )
    return jsonify(result), 200


@bp.get("/audit")
@admin_required
def audit_logs():
    """Read-only paginated audit trail (newest first)
    ---
    tags: [Admin]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: action, type: string, required: false,
         example: auth.login.success}
      - {in: query, name: user_id, type: string, required: false}
      - {in: query, name: page, type: integer, required: false, example: 1}
      - {in: query, name: page_size, type: integer, required: false, example: 20}
    responses:
      200:
        description: Audit entries (action, user, ip, timestamp, details).
        schema:
          type: object
          properties:
            items:
              type: array
              items:
                type: object
                properties:
                  id: {type: string}
                  action: {type: string}
                  user_id: {type: string}
                  ip: {type: string}
                  ts: {type: string, format: date-time}
                  details: {type: object}
            page: {type: integer}
            page_size: {type: integer}
            total: {type: integer}
      401: {description: unauthorized}
      403: {description: forbidden}
      422: {description: invalid_id (bad user_id) / validation_error}
    """
    page, page_size = _parse_page()
    action = request.args.get("action") or None
    raw_user_id = request.args.get("user_id") or None
    user_id = _object_id_or_422(raw_user_id) if raw_user_id else None
    result = get_admin_service().audit_logs(
        page=page, page_size=page_size, action=action, user_id=user_id
    )
    return jsonify(result), 200
