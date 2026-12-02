"""Statistics endpoints (all mounted under /api/v1/stats, JWT required).

Read-only aggregations for the mobile dashboard. Amounts are TND with
exactly 3 decimal places, exchanged as strings (e.g. ``"125.500"``).
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from pydantic import ValidationError

from app.api.dependencies import get_stats_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.schemas.stats import StatsQuery

bp = Blueprint("stats", __name__, url_prefix="/stats")


@bp.get("/summary")
@jwt_required()
def summary():
    """Dashboard summary (totals, category breakdown, monthly trend)
    ---
    tags: [Statistics]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: months, type: integer, minimum: 1, maximum: 12, default: 6,
         description: "Window size: the last N calendar months including the current one."}
    responses:
      200:
        description: >
          Aggregations over the user's transactions for the window. The
          monthly series is continuous (empty months carry zero amounts);
          buckets are sorted by descending total and carry a share ratio.
        schema:
          type: object
          properties:
            currency: {type: string, example: TND}
            months: {type: integer, example: 6}
            period:
              type: object
              properties:
                date_from: {type: string, format: date-time}
                date_to: {type: string, format: date-time, description: exclusive}
            totals:
              type: object
              properties:
                income: {type: string, example: "1200.000"}
                expense: {type: string, example: "850.250"}
                balance: {type: string, example: "349.750"}
            by_category:
              type: object
              properties:
                expense:
                  type: array
                  items:
                    type: object
                    properties:
                      category_id: {type: [string, "null"]}
                      name: {type: string, example: Alimentation}
                      color: {type: string, example: "#F59E0B"}
                      total: {type: string, example: "500.000"}
                      count: {type: integer}
                      share: {type: number, example: 0.5882}
                income: {type: array}
            monthly:
              type: array
              items:
                type: object
                properties:
                  month: {type: string, example: "2026-07"}
                  income: {type: string, example: "1200.000"}
                  expense: {type: string, example: "850.250"}
                  balance: {type: string, example: "349.750"}
      401: {description: unauthorized}
      422: {description: validation_error (months out of bounds)}
    """
    try:
        query = StatsQuery.model_validate(request.args.to_dict())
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

    result = get_stats_service().summary(user_id=ObjectId(get_jwt_identity()), months=query.months)
    return jsonify(result), 200
