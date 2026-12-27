"""Scope classification endpoints (mounted under /api/v1/ml/scope, JWT required).

Task 9 adds the optional transaction ``scope`` (personal / professional) and
a per-user classifier for it (TF-IDF + LogisticRegression, scikit-learn):

* ``GET  /ml/scope/suggest`` — read-only suggestion for the note being typed
  (user model -> cold-start seed dataset -> keyword rules);
* ``POST /ml/scope/retrain`` — audited retrain from the user's newest labels,
  stores the next versioned model metadata with its held-out metrics;
* ``GET  /ml/scope/metrics`` — the active version and its metrics report.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from pydantic import ValidationError

from app.api.dependencies import get_scope_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.schemas.scope import ScopeSuggestQuery

bp = Blueprint("ml_scope", __name__, url_prefix="/ml/scope")


@bp.get("/suggest")
@jwt_required()
def suggest():
    """Suggest the scope (personal/professional) of a transaction note
    ---
    tags: [ML]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: note, type: string, required: true,
         description: "The note being typed (3-500 characters)."}
    responses:
      200:
        description: >
          One scope suggestion from the user's own data. `source` is
          `user_model` (>= 10 labelled transactions, >= 5 per scope),
          `cold_start` (shipped seed dataset + the user's labels) or `rules`
          (keyword fallback after a low-confidence model answer). `scope`
          is null when nothing was confident enough.
        schema:
          type: object
          properties:
            source: {type: string,
                     enum: [user_model, cold_start, rules]}
            scope: {type: string, enum: [personal, professional], nullable: true}
            confidence: {type: number, nullable: true}
            labelled: {type: integer}
            minimum_samples: {type: integer, example: 10}
            minimum_per_class: {type: integer, example: 5}
      401: {description: unauthorized}
      422: {description: validation_error}
    """
    try:
        query = ScopeSuggestQuery.model_validate({"note": request.args.get("note", "")})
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

    result = get_scope_service().suggest(user_id=ObjectId(get_jwt_identity()), query=query)
    return jsonify(result), 200


@bp.post("/retrain")
@jwt_required()
def retrain():
    """Retrain the user's scope model and store the next version
    ---
    tags: [ML]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: >
          Versioned model metadata with the metrics of a seeded 80/20
          stratified split of the actual training set: precision, recall and
          F1 per class, the confusion matrix (rows = true, columns =
          predicted, order [personal, professional]) and accuracy. `source`
          is `user` (>= 10 labelled transactions, >= 5 per scope) or
          `cold_start` (below the minimum: the shipped seed dataset carries
          the model). Audited as `ml.scope_retrain`.
        schema:
          type: object
          properties:
            version: {type: integer, example: 1}
            source: {type: string, enum: [user, cold_start]}
            labelled: {type: integer}
            class_counts:
              type: object
              properties:
                personal: {type: integer}
                professional: {type: integer}
            minimum_samples: {type: integer, example: 10}
            minimum_per_class: {type: integer, example: 5}
            metrics:
              type: object
              properties:
                accuracy: {type: number}
                per_class:
                  type: object
                  properties:
                    personal:
                      type: object
                      properties:
                        precision: {type: number}
                        recall: {type: number}
                        f1: {type: number}
                        support: {type: integer}
                    professional:
                      type: object
                      properties:
                        precision: {type: number}
                        recall: {type: number}
                        f1: {type: number}
                        support: {type: integer}
                confusion_matrix:
                  type: array
                  items: {type: array, items: {type: integer}}
                train_size: {type: integer}
                test_size: {type: integer}
                split:
                  type: object
                  properties:
                    test_size: {type: number, example: 0.2}
                    stratified: {type: boolean}
                    random_state: {type: integer, example: 42}
            test_size: {type: number, example: 0.2}
            created_at: {type: string}
      401: {description: unauthorized}
    """
    result = get_scope_service().retrain(user_id=ObjectId(get_jwt_identity()), request=request)
    return jsonify(result), 200


@bp.get("/metrics")
@jwt_required()
def metrics():
    """The active scope model version and its held-out metrics
    ---
    tags: [ML]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: >
          The latest retrained version with the same metrics shape as
          POST /ml/scope/retrain, or `trained: false` (still HTTP 200) when
          the user never retrained — suggestions then run through the
          cold-start cascade.
        schema:
          type: object
          properties:
            trained: {type: boolean}
            version: {type: integer, nullable: true}
            source: {type: string, nullable: true}
            labelled: {type: integer}
      401: {description: unauthorized}
    """
    result = get_scope_service().metrics(user_id=ObjectId(get_jwt_identity()))
    return jsonify(result), 200
