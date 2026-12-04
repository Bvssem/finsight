"""ML smart categorization endpoint (mounted under /api/v1/ml, JWT required).

Read-only: calling it never mutates anything, so the mobile form can
debounce a suggestion request on every keystroke of the note field.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from pydantic import ValidationError

from app.api.dependencies import get_ml_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.schemas.ml import MlSuggestQuery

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
