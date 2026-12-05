"""Offline synchronization endpoints (mounted under /api/v1/sync, JWT required).

``POST /sync/push`` applies a batch of queued transaction mutations with
per-item results (applied / duplicate / noop / error); ``GET /sync/pull``
walks the user's transactions by ``updated_at`` for incremental syncs.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from pydantic import ValidationError

from app.api.dependencies import get_sync_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.http import parse_json_body
from app.schemas.sync import SyncPullQuery, SyncPushRequest

bp = Blueprint("sync", __name__, url_prefix="/sync")


@bp.post("/push")
@jwt_required()
def push():
    """Apply a batch of offline-queued transaction mutations
    ---
    tags: [Sync]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [items]
            properties:
              items:
                type: array
                minItems: 1
                maxItems: 100
                items:
                  type: object
                  required: [op, client_id]
                  properties:
                    op: {type: string, enum: [create, update, delete]}
                    client_id:
                      {type: string, example: "device1-1733251200-0001",
                       description: "Stable queue id; makes creates idempotent."}
                    transaction_id:
                      {type: string, description: "Server id (update/delete)."}
                    data:
                      {type: object, description: "TransactionCreate/Update payload."}
    responses:
      200:
        description: >
          Per-item results plus totals. `duplicate` = create already
          applied; `noop` = delete whose target is already gone; `error`
          carries the backend error envelope for that item.
        schema:
          type: object
          properties:
            applied: {type: integer}
            duplicates: {type: integer}
            noop: {type: integer}
            failed: {type: integer}
            results:
              type: array
              items:
                type: object
                properties:
                  client_id: {type: string}
                  op: {type: string}
                  status: {type: string, enum: [applied, duplicate, noop, error]}
                  transaction: {type: object}
                  error:
                    type: object
                    properties:
                      status: {type: integer}
                      code: {type: string}
                      message: {type: string}
      401: {description: unauthorized}
      422: {description: validation_error (empty/oversized batch, bad op)}
    """
    body = parse_json_body(SyncPushRequest)
    result = get_sync_service().push(
        user_id=ObjectId(get_jwt_identity()), payload=body, request=request
    )
    return jsonify(result), 200


@bp.get("/pull")
@jwt_required()
def pull():
    """Incremental page of the user's transactions
    ---
    tags: [Sync]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: since, type: string, required: false,
         description: "ISO 8601 UTC cursor: only transactions with
           updated_at > since are returned (oldest first)."}
      - {in: query, name: page, type: integer, required: false, example: 1}
      - {in: query, name: page_size, type: integer, required: false, example: 100}
    responses:
      200:
        description: >
          A page of serialized transactions plus `server_time`, the cursor
          to pass as `since` on the next call.
        schema:
          type: object
          properties:
            items: {type: array, items: {type: object}}
            page: {type: integer}
            page_size: {type: integer}
            total: {type: integer}
            server_time: {type: string, format: date-time}
      401: {description: unauthorized}
      422: {description: validation_error}
    """
    try:
        query = SyncPullQuery.model_validate(request.args.to_dict())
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

    result = get_sync_service().pull(user_id=ObjectId(get_jwt_identity()), query=query)
    return jsonify(result), 200
