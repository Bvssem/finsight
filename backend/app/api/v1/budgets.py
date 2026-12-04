"""Budget endpoints (all mounted under /api/v1/budgets, JWT required).

Budgets cap the expenses of a calendar month — per category or globally
(``category_id`` null). Responses embed live progress computed from the
transactions of the month. Creating or updating a budget under the
month's existing spend re-evaluates the alerts immediately (Sprint 8).
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from pydantic import ValidationError

from app.api.dependencies import get_budgets_service, get_notifications_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.http import parse_json_body
from app.schemas.budgets import BudgetCreate, BudgetListQuery, BudgetUpdate

bp = Blueprint("budgets", __name__, url_prefix="/budgets")


def _object_id_or_422(raw_id: str) -> ObjectId:
    """Parse a path parameter as an ObjectId (uniform 422 on bad format)."""
    if not ObjectId.is_valid(raw_id):
        raise ApiError(422, ErrorCode.INVALID_ID, "The id is malformed.")
    return ObjectId(raw_id)


def _reevaluate_budget_alerts(user_id: ObjectId) -> None:
    """Re-check thresholds; absorb failures (the budget write succeeded)."""
    try:
        get_notifications_service().evaluate_budgets(user_id)
    except Exception:
        current_app.logger.warning("Budget alert evaluation failed for user %s", user_id)


@bp.get("")
@jwt_required()
def list_budgets():
    """List the budgets of a month with their progress
    ---
    tags: [Budgets]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: month, type: string, required: false, example: "2026-12",
         description: "YYYY-MM; defaults to the current UTC month."}
    responses:
      200:
        description: >
          Budgets of the month. The "all expenses" budget comes first, then
          category budgets by name. `state` is ok / warning / exceeded.
        schema:
          type: object
          properties:
            month: {type: string, example: "2026-12"}
            items:
              type: array
              items: {$ref: '#/definitions/BudgetPublic'}
      401: {description: unauthorized}
      422: {description: validation_error (bad month)}
    """
    try:
        query = BudgetListQuery.model_validate(request.args.to_dict())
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

    result = get_budgets_service().list(user_id=ObjectId(get_jwt_identity()), query=query)
    return jsonify(result), 200


@bp.post("")
@jwt_required()
def create_budget():
    """Create a monthly budget
    ---
    tags: [Budgets]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [month, amount_limit]
            properties:
              category_id:
                type: [string, "null"]
                example: "64b64f2f9e3f1a2b3c4d5e6f"
                description: "Expense category; null caps ALL expenses of the month."
              month: {type: string, example: "2026-12"}
              amount_limit: {type: string, example: "500.000"}
              alert_threshold:
                {type: integer, minimum: 1, maximum: 100, example: 80,
                 description: "warning percentage (default 80)"}
    responses:
      201:
        description: Budget created (progress included).
        schema: {$ref: '#/definitions/BudgetPublic'}
      409: {description: budget_exists}
      422: {description: validation_error / category_not_found / category_kind_mismatch}
    """
    body = parse_json_body(BudgetCreate)
    user_id = ObjectId(get_jwt_identity())
    result = get_budgets_service().create(user_id=user_id, data=body, request=request)
    _reevaluate_budget_alerts(user_id)
    return jsonify(result), 201


@bp.get("/<budget_id>")
@jwt_required()
def get_budget(budget_id: str):
    """Fetch one budget with its progress
    ---
    tags: [Budgets]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Budget with live progress.
        schema: {$ref: '#/definitions/BudgetPublic'}
      401: {description: unauthorized}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    result = get_budgets_service().get(
        user_id=ObjectId(get_jwt_identity()), budget_id=_object_id_or_422(budget_id)
    )
    return jsonify(result), 200


@bp.patch("/<budget_id>")
@jwt_required()
def update_budget(budget_id: str):
    """Update the limit or the alert threshold (category and month are immutable)
    ---
    tags: [Budgets]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            properties:
              amount_limit: {type: string, example: "650.000"}
              alert_threshold: {type: integer, minimum: 1, maximum: 100, example: 90}
    responses:
      200:
        description: Updated budget.
        schema: {$ref: '#/definitions/BudgetPublic'}
      404: {description: not_found}
      422: {description: invalid_id / validation_error}
    """
    body = parse_json_body(BudgetUpdate)
    user_id = ObjectId(get_jwt_identity())
    result = get_budgets_service().update(
        user_id=user_id,
        budget_id=_object_id_or_422(budget_id),
        data=body,
        request=request,
    )
    _reevaluate_budget_alerts(user_id)
    return jsonify(result), 200


@bp.delete("/<budget_id>")
@jwt_required()
def delete_budget(budget_id: str):
    """Delete a budget
    ---
    tags: [Budgets]
    security: [{bearerAuth: []}]
    responses:
      204: {description: Budget deleted.}
      401: {description: unauthorized}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    get_budgets_service().delete(
        user_id=ObjectId(get_jwt_identity()),
        budget_id=_object_id_or_422(budget_id),
        request=request,
    )
    return "", 204
