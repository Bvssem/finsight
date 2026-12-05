"""Branch locator endpoints (mounted under /api/v1/branches, JWT required).

Serves the sandbox demo catalog (branches + ATMs of the demo bank
provider). Distance is haversine from the requested position; results are
nearest-first and capped to ``BRANCH_MAX_RESULTS``.
"""

from __future__ import annotations

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from pydantic import ValidationError

from app.api.dependencies import get_branches_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.schemas.branches import BranchQuery

bp = Blueprint("branches", __name__, url_prefix="/branches")


@bp.get("")
@jwt_required()
def list_nearby():
    """Branches and ATMs near a position (demo catalog)
    ---
    tags: [Branches]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: lat, type: number, required: true, example: 36.8065}
      - {in: query, name: lng, type: number, required: true, example: 10.1815}
      - {in: query, name: radius_km, type: number, required: false, example: 25,
         description: "Search radius in km (0 < r <= 100; default 25)."}
      - {in: query, name: type, type: string, required: false, enum: [branch, atm]}
      - {in: query, name: provider, type: string, required: false, example: sandbox}
    responses:
      200:
        description: >
          Entries within the radius, nearest first (distance_km rounded to
          2 decimals). Sandbox demo data — approximate city-center
          coordinates of the demo bank provider.
        schema:
          type: object
          properties:
            origin:
              type: object
              properties:
                lat: {type: number}
                lng: {type: number}
                radius_km: {type: number}
            total: {type: integer}
            items:
              type: array
              items: {$ref: '#/definitions/BranchPublic'}
      401: {description: unauthorized}
      422: {description: validation_error (bad lat/lng/radius/type)}
    """
    try:
        query = BranchQuery.model_validate(request.args.to_dict())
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

    return jsonify(get_branches_service().list_nearby(query)), 200


@bp.get("/providers")
@jwt_required()
def providers():
    """Distinct providers of the catalog (filter chips)
    ---
    tags: [Branches]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: One entry per provider with its covered cities.
        schema:
          type: object
          properties:
            items:
              type: array
              items:
                type: object
                properties:
                  provider: {type: string, example: sandbox}
                  cities: {type: array, items: {type: string}}
      401: {description: unauthorized}
    """
    return jsonify(get_branches_service().providers()), 200
