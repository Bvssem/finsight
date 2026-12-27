"""Notification endpoints (mounted under /api/v1/notifications, JWT required).

The inbox is user-scoped. Alerts are produced server-side when a budget
crossing is detected (see the transactions/budgets routes); these routes
only read and mark items, plus manage the per-user preferences.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from pydantic import ValidationError

from app.api.dependencies import get_notifications_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.http import parse_json_body
from app.schemas.notifications import NotificationListQuery, NotificationSettingsUpdate

bp = Blueprint("notifications", __name__, url_prefix="/notifications")


def _object_id_or_422(raw_id: str) -> ObjectId:
    """Parse a path parameter as an ObjectId (uniform 422 on bad format)."""
    if not ObjectId.is_valid(raw_id):
        raise ApiError(422, ErrorCode.INVALID_ID, "The id is malformed.")
    return ObjectId(raw_id)


@bp.get("")
@jwt_required()
def list_notifications():
    """List the notification inbox (newest first)
    ---
    tags: [Notifications]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: unread_only, type: boolean, required: false, example: true}
      - {in: query, name: limit, type: integer, required: false, example: 20}
    responses:
      200:
        description: Notifications plus the unread counter for the bell badge.
        schema:
          type: object
          properties:
            items:
              type: array
              items: {$ref: '#/definitions/NotificationPublic'}
            unread_count: {type: integer}
      401: {description: unauthorized}
    """
    try:
        query = NotificationListQuery.model_validate(request.args.to_dict())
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

    result = get_notifications_service().list(user_id=ObjectId(get_jwt_identity()), query=query)
    return jsonify(result), 200


@bp.post("/<notification_id>/read")
@jwt_required()
def mark_read(notification_id: str):
    """Mark one notification as read (idempotent)
    ---
    tags: [Notifications]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: The notification (already-read items return 200 too).
        schema: {$ref: '#/definitions/NotificationPublic'}
      401: {description: unauthorized}
      404: {description: not_found (foreign or unknown id)}
      422: {description: invalid_id}
    """
    result = get_notifications_service().mark_read(
        user_id=ObjectId(get_jwt_identity()),
        notification_id=_object_id_or_422(notification_id),
    )
    return jsonify(result), 200


@bp.post("/read-all")
@jwt_required()
def mark_all_read():
    """Mark every unread notification as read
    ---
    tags: [Notifications]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: How many items were flipped to read.
        schema:
          type: object
          properties:
            marked_read: {type: integer}
      401: {description: unauthorized}
    """
    return (
        jsonify(get_notifications_service().mark_all_read(user_id=ObjectId(get_jwt_identity()))),
        200,
    )


@bp.get("/settings")
@jwt_required()
def get_settings():
    """Fetch the notification preferences
    ---
    tags: [Notifications]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Preferences (defaults when never customized).
        schema:
          type: object
          properties:
            budget_alerts: {type: boolean, example: true}
            weekly_report: {type: boolean, example: false}
            anomaly_alerts: {type: boolean, example: true}
      401: {description: unauthorized}
    """
    return (
        jsonify(get_notifications_service().get_settings(user_id=ObjectId(get_jwt_identity()))),
        200,
    )


@bp.put("/settings")
@jwt_required()
def update_settings():
    """Update the notification preferences
    ---
    tags: [Notifications]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            properties:
              budget_alerts: {type: boolean, example: false}
              weekly_report: {type: boolean, example: true}
              anomaly_alerts: {type: boolean, example: false}
    responses:
      200:
        description: The final preferences.
        schema:
          type: object
          properties:
            budget_alerts: {type: boolean}
            weekly_report: {type: boolean}
            anomaly_alerts: {type: boolean}
      401: {description: unauthorized}
      422: {description: validation_error}
    """
    body = parse_json_body(NotificationSettingsUpdate)
    result = get_notifications_service().update_settings(
        user_id=ObjectId(get_jwt_identity()), data=body
    )
    return jsonify(result), 200
