"""Category endpoints (all mounted under /api/v1/categories, JWT required)."""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.api.dependencies import get_category_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.http import parse_json_body
from app.schemas.categories import CategoryCreate, CategoryUpdate

bp = Blueprint("categories", __name__, url_prefix="/categories")


def _object_id_or_422(raw_id: str) -> ObjectId:
    """Parse a path parameter as an ObjectId (uniform 422 on bad format)."""
    if not ObjectId.is_valid(raw_id):
        raise ApiError(422, ErrorCode.INVALID_ID, "The id is malformed.")
    return ObjectId(raw_id)


@bp.get("")
@jwt_required()
def list_categories():
    """List the categories of the current user
    ---
    tags: [Categories]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: kind, type: string, enum: [income, expense], required: false}
    responses:
      200:
        description: Categories sorted by kind then name.
        schema:
          type: object
          properties:
            items:
              type: array
              items: {$ref: '#/definitions/CategoryPublic'}
      401: {description: unauthorized}
    """
    kind = request.args.get("kind")
    if kind is not None and kind not in ("income", "expense"):
        raise ApiError(
            422,
            ErrorCode.VALIDATION_ERROR,
            "Validation failed.",
            details=[{"field": "kind", "message": "must be 'income' or 'expense'"}],
        )
    user_id = ObjectId(get_jwt_identity())
    items = get_category_service().list(user_id=user_id, kind=kind)
    return jsonify({"items": items}), 200


@bp.post("")
@jwt_required()
def create_category():
    """Create a category
    ---
    tags: [Categories]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [name, kind]
            properties:
              name: {type: string, example: Courses}
              kind: {type: string, enum: [income, expense], example: expense}
              color: {type: string, example: "#1E90FF", description: "optional hex color"}
    responses:
      201:
        description: Category created.
        schema: {$ref: '#/definitions/CategoryPublic'}
      409: {description: category_name_taken}
      422: {description: validation_error}
    """
    body = parse_json_body(CategoryCreate)
    result = get_category_service().create(
        user_id=ObjectId(get_jwt_identity()), data=body, request=request
    )
    return jsonify(result), 201


@bp.patch("/<category_id>")
@jwt_required()
def update_category(category_id: str):
    """Rename a category or change its color
    ---
    tags: [Categories]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            properties:
              name: {type: string, example: Courses du dimanche}
              color: {type: string, example: "#FF5733"}
    responses:
      200:
        description: Updated category.
        schema: {$ref: '#/definitions/CategoryPublic'}
      404: {description: not_found}
      409: {description: category_name_taken}
      422: {description: invalid_id / validation_error}
    """
    body = parse_json_body(CategoryUpdate)
    result = get_category_service().update(
        user_id=ObjectId(get_jwt_identity()),
        category_id=_object_id_or_422(category_id),
        data=body,
        request=request,
    )
    return jsonify(result), 200


@bp.delete("/<category_id>")
@jwt_required()
def delete_category(category_id: str):
    """Delete a category (blocked while transactions use it)
    ---
    tags: [Categories]
    security: [{bearerAuth: []}]
    responses:
      204: {description: Category deleted.}
      404: {description: not_found}
      409: {description: category_in_use}
      422: {description: invalid_id}
    """
    get_category_service().delete(
        user_id=ObjectId(get_jwt_identity()),
        category_id=_object_id_or_422(category_id),
        request=request,
    )
    return "", 204
