"""Asset endpoints (immobilisations, all under /api/v1/assets, JWT, Sprint 7).

Assets are created, listed (with the current depreciation summary), fetched
(with the full schedule) and deleted. There is no update: an asset's
depreciation history must stay consistent with its definition.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.api.dependencies import get_assets_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.http import parse_json_body
from app.schemas.accounting import AssetCreate

bp = Blueprint("assets", __name__, url_prefix="/assets")


def _object_id_or_422(raw_id: str) -> ObjectId:
    if not ObjectId.is_valid(raw_id):
        raise ApiError(422, ErrorCode.INVALID_ID, "The id is malformed.")
    return ObjectId(raw_id)


@bp.post("")
@jwt_required()
def create_asset():
    """Register a fixed asset
    ---
    tags: [Assets]
    security: [{bearerAuth: []}]
    consumes: [application/json]
    responses:
      201:
        description: The asset with its computed depreciation summary.
        schema: {$ref: '#/definitions/AssetPublic'}
      400: {description: bad_json}
      401: {description: unauthorized}
      409: {description: asset_name_taken}
      422: {description: validation_error / asset_value_invalid}
    """
    payload = parse_json_body(AssetCreate)
    result = get_assets_service().create(
        user_id=ObjectId(get_jwt_identity()), payload=payload, request=request
    )
    return jsonify(result), 201


@bp.get("")
@jwt_required()
def list_assets():
    """List the user's assets with depreciation summaries
    ---
    tags: [Assets]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Assets, newest purchase first.
      401: {description: unauthorized}
    """
    result = get_assets_service().list(user_id=ObjectId(get_jwt_identity()))
    return jsonify(result), 200


@bp.get("/<asset_id>")
@jwt_required()
def get_asset(asset_id: str):
    """Fetch one asset with its full depreciation schedule
    ---
    tags: [Assets]
    security: [{bearerAuth: []}]
    parameters:
      - {in: path, name: asset_id, type: string, required: true}
    responses:
      200:
        description: The asset with the year-by-year schedule.
      401: {description: unauthorized}
      404: {description: asset_not_found}
      422: {description: invalid_id}
    """
    result = get_assets_service().get(
        user_id=ObjectId(get_jwt_identity()), asset_id=_object_id_or_422(asset_id)
    )
    return jsonify(result), 200


@bp.delete("/<asset_id>")
@jwt_required()
def delete_asset(asset_id: str):
    """Delete an asset
    ---
    tags: [Assets]
    security: [{bearerAuth: []}]
    parameters:
      - {in: path, name: asset_id, type: string, required: true}
    responses:
      204: {description: Asset deleted.}
      401: {description: unauthorized}
      404: {description: asset_not_found}
      422: {description: invalid_id}
    """
    get_assets_service().delete(
        user_id=ObjectId(get_jwt_identity()),
        asset_id=_object_id_or_422(asset_id),
        request=request,
    )
    return "", 204
