"""ML endpoints (mounted under /api/v1/ml, JWT required).

``/suggest`` (Sprint 8) is read-only and cheap: the mobile form debounces
a suggestion request on every keystroke of the note field. Phase 4 adds
``/auto-label`` (mutating, audited), ``/anomalies`` and ``/recommendations``
(read-only insights computed from the user's own history).
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from pydantic import ValidationError

from app.api.dependencies import get_insights_service, get_ml_service
from app.constants import ML_ANOMALY_WINDOW_DAYS, ErrorCode
from app.core.errors import ApiError
from app.schemas.ml import AutoLabelQuery, MlSuggestQuery

bp = Blueprint("ml", __name__, url_prefix="/ml")


@bp.get("/suggest")
@jwt_required()
def suggest():
    """Suggest categories for a transaction note (per-user Naive Bayes)
    ---
    tags: [ML]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: note, type: string, required: true,
         description: "The note being typed (3-500 characters)."}
      - {in: query, name: type, type: string, required: false, enum: [income, expense],
         description: "Restrict the model to one transaction type."}
      - {in: query, name: limit, type: integer, required: false,
         description: "Max suggestions (1-3, default 3)."}
    responses:
      200:
        description: >
          Ranked suggestions with softmax confidences. `trained: false`
          means the user's history is too small (UI hides the chip);
          `items` may still be empty after training when no category
          survived hydration.
        schema:
          type: object
          properties:
            trained: {type: boolean}
            samples: {type: integer}
            items:
              type: array
              items:
                type: object
                properties:
                  category_id: {type: string}
                  name: {type: string, example: Alimentation}
                  color: {type: string, example: "#F59E0B"}
                  kind: {type: string}
                  confidence: {type: number}
      401: {description: unauthorized}
      422: {description: validation_error}
    """
    try:
        payload: dict[str, object] = {
            "note": request.args.get("note", ""),
            "type": request.args.get("type") or None,
        }
        if (limit_arg := request.args.get("limit")) is not None:
            payload["limit"] = limit_arg
        query = MlSuggestQuery.model_validate(payload)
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

    result = get_ml_service().suggest(user_id=ObjectId(get_jwt_identity()), query=query)
    return jsonify(result), 200


@bp.post("/auto-label")
@jwt_required()
def auto_label():
    """Categorize the user's unlabeled transactions with their own model
    ---
    tags: [ML]
    security: [{bearerAuth: []}]
    consumes: [application/json]
    parameters:
      - {in: body, name: body, required: false, schema: {type: object,
         properties: {dry_run: {type: boolean, default: false}}}}
    responses:
      200:
        description: >
          One model per transaction type; an assignment happens only when
          the top prediction reaches the confidence threshold (0.6) and
          the category is still owned and alive. `dry_run: true` previews
          without writing (and without auditing). `skipped` counts
          candidates that stayed unlabeled (low confidence / untrained
          type / category gone).
        schema:
          type: object
          properties:
            trained: {type: boolean}
            candidates: {type: integer}
            labeled: {type: integer}
            skipped: {type: integer}
            average_confidence: {type: number}
            items:
              type: array
              items:
                type: object
                properties:
                  transaction_id: {type: string}
                  note: {type: string}
                  type: {type: string}
                  date: {type: string}
                  category_id: {type: string}
                  category_name: {type: string}
                  confidence: {type: number}
      400: {description: bad_json}
      401: {description: unauthorized}
      422: {description: validation_error}
    """
    if request.get_data(cache=True):
        try:
            body = AutoLabelQuery.model_validate(request.get_json(silent=True) or {})
        except ValidationError as exc:
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                "Validation failed.",
                details=[
                    {
                        "field": ".".join(str(part) for part in error["loc"]),
                        "message": error["msg"],
                    }
                    for error in exc.errors()
                ],
            ) from exc
    else:
        body = AutoLabelQuery()

    result = get_ml_service().auto_label(
        user_id=ObjectId(get_jwt_identity()), request=request, dry_run=body.dry_run
    )
    return jsonify(result), 200


@bp.get("/anomalies")
@jwt_required()
def anomalies():
    """Flag the user's recent expenses that are outliers for their category
    ---
    tags: [ML]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: days, type: integer, required: false,
         description: "Scan window in days (7-365, default 180)."}
    responses:
      200:
        description: >
          Robust-statistics anomalies (median/MAD modified z-score >= 3.5
          against the same category's prior expenses inside the window).
          A category needs 8+ prior expenses before its later ones are
          scored. `scanned` is how many expenses the window contained.
        schema:
          type: object
          properties:
            window_days: {type: integer}
            scanned: {type: integer}
            items:
              type: array
              items:
                type: object
                properties:
                  transaction_id: {type: string}
                  category_id: {type: string}
                  category_name: {type: string}
                  note: {type: string}
                  date: {type: string}
                  amount: {type: string, example: "412.500"}
                  median: {type: string, example: "38.000"}
                  sample_size: {type: integer}
                  z_score: {type: number}
                  severity: {type: string, enum: ["medium", "high"]}
      401: {description: unauthorized}
      422: {description: validation_error}
    """
    days = _parse_days(request.args.get("days"))
    result = get_insights_service().anomalies(user_id=ObjectId(get_jwt_identity()), days=days)
    return jsonify(result), 200


@bp.get("/recommendations")
@jwt_required()
def recommendations():
    """Deterministic budget recommendations from the user's own history
    ---
    tags: [ML]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: >
          Four rule kinds, ordered risk-first: `budget_overrun_risk`
          (projection vs budget), `recurring_expense` (~monthly notes with a
          stable amount), `budget_suggestion` (median monthly spend for
          unbudgeted categories), `savings_hint` (20 % of the top category).
          Not learned preferences — plain computations, at most 5 items.
        schema:
          type: object
          properties:
            items:
              type: array
              items:
                type: object
                properties:
                  kind: {type: string,
                         enum: [budget_overrun_risk, recurring_expense,
                                budget_suggestion, savings_hint]}
                  category_id: {type: string}
                  category_name: {type: string}
                  note: {type: string}
                  budget: {type: string}
                  spent: {type: string}
                  projection: {type: string}
                  amount: {type: string}
                  monthly_total: {type: string}
                  occurrences: {type: integer}
                  months_present: {type: integer}
      401: {description: unauthorized}
    """
    result = get_insights_service().recommendations(user_id=ObjectId(get_jwt_identity()))
    return jsonify(result), 200


def _parse_days(raw: str | None) -> int:
    """Validate the optional ``days`` query parameter (default 180)."""
    if raw is None:
        return ML_ANOMALY_WINDOW_DAYS
    try:
        days = int(raw)
    except ValueError as exc:
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "days must be an integer.") from exc
    if not 7 <= days <= 365:
        raise ApiError(
            422,
            ErrorCode.VALIDATION_ERROR,
            "days must be between 7 and 365.",
        )
    return days
