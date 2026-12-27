"""Transaction endpoints (all mounted under /api/v1/transactions, JWT required).

Amounts are TND with exactly 3 decimal places, exchanged as strings
(e.g. ``"125.500"``) and stored as Decimal128. Successful mutations
trigger a budget re-evaluation (notification center, Sprint 8) and, for a
newly created expense, a median/MAD anomaly check (Task 8); the
transaction itself is already committed, so an evaluation hiccup is logged
and never fails the request.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from pydantic import ValidationError

from app.api.dependencies import get_notifications_service, get_transaction_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.http import parse_json_body
from app.schemas.transactions import TransactionCreate, TransactionListQuery, TransactionUpdate

bp = Blueprint("transactions", __name__, url_prefix="/transactions")


def _object_id_or_422(raw_id: str) -> ObjectId:
    """Parse a path parameter as an ObjectId (uniform 422 on bad format)."""
    if not ObjectId.is_valid(raw_id):
        raise ApiError(422, ErrorCode.INVALID_ID, "The id is malformed.")
    return ObjectId(raw_id)


def _reevaluate_budget_alerts(user_id: ObjectId) -> None:
    """Re-check budget thresholds; absorb failures (the write succeeded)."""
    try:
        get_notifications_service().evaluate_budgets(user_id)
    except Exception:
        current_app.logger.warning("Budget alert evaluation failed for user %s", user_id)


def _evaluate_anomaly_alert(user_id: ObjectId, transaction_id: ObjectId) -> None:
    """Score one new expense with the median/MAD detector; absorb failures.

    Called only on the creation path and only for expenses (the detector is
    expense-only by design). A flagged expense becomes a deduplicated
    ``anomaly_alert`` notification, unless the user turned those off.
    """
    try:
        get_notifications_service().evaluate_anomaly(user_id=user_id, transaction_id=transaction_id)
    except Exception:
        current_app.logger.warning(
            "Anomaly alert evaluation failed for user %s transaction %s",
            user_id,
            transaction_id,
        )


@bp.get("")
@jwt_required()
def list_transactions():
    """List transactions (paginated, filterable)
    ---
    tags: [Transactions]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: page, type: integer, minimum: 1, default: 1}
      - {in: query, name: page_size, type: integer, minimum: 1, maximum: 100, default: 20}
      - {in: query, name: type, type: string, enum: [income, expense], required: false}
      - {in: query, name: category_id, type: string, required: false}
      - {in: query, name: date_from, type: string, format: date-time, required: false}
      - {in: query, name: date_to, type: string, format: date-time, required: false}
      - {in: query, name: scope, type: string, required: false, enum: [personal, professional],
         description: "Filter by transaction scope (task 9)."}

      - {in: query, name: has_location, type: boolean, required: false,
         description: "true: only transactions carrying coordinates (map
           screen); false: only unlocated ones; omitted: all."}

      - {in: query, name: q, type: string, required: false,
         description: "Substring search over the note, case- and accent-insensitive
                       (e.g. q=CAFE matches 'Café'), combined with the other filters."}
    responses:
      200:
        description: Newest first; each item embeds its category summary.
        schema:
          type: object
          properties:
            items:
              type: array
              items: {$ref: '#/definitions/TransactionPublic'}
            page: {type: integer}
            page_size: {type: integer}
            total: {type: integer}
            total_pages: {type: integer}
      401: {description: unauthorized}
      422: {description: validation_error (query)}
    """
    try:
        query = TransactionListQuery.model_validate(request.args.to_dict())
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
    result = get_transaction_service().list(user_id=ObjectId(get_jwt_identity()), query=query)
    return jsonify(result), 200


@bp.post("")
@jwt_required()
def create_transaction():
    """Record a transaction
    ---
    tags: [Transactions]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [type, amount, date]
            properties:
              type: {type: string, enum: [income, expense], example: expense}
              amount:
                type: string
                example: "125.500"
                description: "TND, at most 3 decimal places, 0 < amount <= 999999999.999"
              category_id: {type: string, description: optional, example: 65f1...}
              note: {type: string, maxLength: 500, description: optional}
              date: {type: string, format: date-time, example: "2026-12-01T00:00:00Z"}
              scope:
                type: string
                enum: [personal, professional]
                description: "Optional usage scope (task 9)."

              latitude: {type: number, format: double, required: false,
                description: "Optional WGS84 decimal degrees (-90..90); must
                  come with longitude."}
              longitude: {type: number, format: double, required: false,
                description: "Optional WGS84 decimal degrees (-180..180); must
                  come with latitude."}
    responses:
      201:
        description: Transaction created.
        schema: {$ref: '#/definitions/TransactionPublic'}
      422:
        description: validation_error / category_not_found / category_kind_mismatch
      401: {description: unauthorized}
    """
    body = parse_json_body(TransactionCreate)
    user_id = ObjectId(get_jwt_identity())
    result = get_transaction_service().create(user_id=user_id, data=body, request=request)
    _reevaluate_budget_alerts(user_id)
    if body.type == "expense":
        _evaluate_anomaly_alert(user_id, ObjectId(result["id"]))
    return jsonify(result), 201


@bp.get("/<transaction_id>")
@jwt_required()
def get_transaction(transaction_id: str):
    """Fetch one transaction
    ---
    tags: [Transactions]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Transaction details.
        schema: {$ref: '#/definitions/TransactionPublic'}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    result = get_transaction_service().get(
        user_id=ObjectId(get_jwt_identity()),
        transaction_id=_object_id_or_422(transaction_id),
    )
    return jsonify(result), 200


@bp.patch("/<transaction_id>")
@jwt_required()
def update_transaction(transaction_id: str):
    """Update a transaction (partial)
    ---
    tags: [Transactions]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            description: Any subset of the creation fields; at least one required.
                latitude/longitude follow the creation rules and are both
                cleared when both are sent as null.
    responses:
      200:
        description: Updated transaction.
        schema: {$ref: '#/definitions/TransactionPublic'}
      404: {description: not_found}
      422: {description: invalid_id / validation_error / category_not_found}
      401: {description: unauthorized}
    """
    body = parse_json_body(TransactionUpdate)
    user_id = ObjectId(get_jwt_identity())
    result = get_transaction_service().update(
        user_id=user_id,
        transaction_id=_object_id_or_422(transaction_id),
        data=body,
        request=request,
    )
    _reevaluate_budget_alerts(user_id)
    return jsonify(result), 200


@bp.delete("/<transaction_id>")
@jwt_required()
def delete_transaction(transaction_id: str):
    """Delete a transaction
    ---
    tags: [Transactions]
    security: [{bearerAuth: []}]
    responses:
      204: {description: Transaction deleted.}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    user_id = ObjectId(get_jwt_identity())
    get_transaction_service().delete(
        user_id=user_id,
        transaction_id=_object_id_or_422(transaction_id),
        request=request,
    )
    _reevaluate_budget_alerts(user_id)
    return "", 204
