"""Entity endpoints (all mounted under /api/v1/entities, JWT required).

Entities split personal from professional finances; accounts may reference
one. Every operation is scoped to the authenticated user (IDOR-safe).
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.api.dependencies import get_entity_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.http import parse_json_body
from app.schemas.entities import EntityCreate, EntityUpdate

bp = Blueprint("entities", __name__, url_prefix="/entities")


def _object_id_or_422(raw_id: str) -> ObjectId:
    """Parse a path parameter as an ObjectId (uniform 422 on bad format)."""
    if not ObjectId.is_valid(raw_id):
        raise ApiError(422, ErrorCode.INVALID_ID, "The id is malformed.")
    return ObjectId(raw_id)


@bp.get("")
@jwt_required()
def list_entities():
    """List the user's entities (personal and professional)
    ---
    tags: [Entities]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Entities sorted by name.
        schema:
          type: object
          properties:
            items:
              type: array
              items: {$ref: '#/definitions/EntityPublic'}
      401: {description: unauthorized}
    """
    result = get_entity_service().list(user_id=ObjectId(get_jwt_identity()))
    return jsonify(result), 200


@bp.post("")
@jwt_required()
def create_entity():
    """Create an entity
    ---
    tags: [Entities]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [name, kind]
            properties:
              name: {type: string, example: "Freelance"}
              kind: {type: string, enum: [personal, professional], example: professional}
    responses:
      201:
        description: Entity created.
        schema: {$ref: '#/definitions/EntityPublic'}
      409: {description: entity_name_taken}
      422: {description: validation_error}
    """
    body = parse_json_body(EntityCreate)
    result = get_entity_service().create(
        user_id=ObjectId(get_jwt_identity()), data=body, request=request
    )
    return jsonify(result), 201


@bp.get("/<entity_id>")
@jwt_required()
def get_entity(entity_id: str):
    """Fetch one entity
    ---
    tags: [Entities]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Entity details.
        schema: {$ref: '#/definitions/EntityPublic'}
      401: {description: unauthorized}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    result = get_entity_service().get(
        user_id=ObjectId(get_jwt_identity()), entity_id=_object_id_or_422(entity_id)
    )
    return jsonify(result), 200


@bp.patch("/<entity_id>")
@jwt_required()
def update_entity(entity_id: str):
    """Update an entity (name and/or kind)
    ---
    tags: [Entities]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            properties:
              name: {type: string, example: "Auto-entrepreneur"}
              kind: {type: string, enum: [personal, professional]}
    responses:
      200:
        description: Updated entity.
        schema: {$ref: '#/definitions/EntityPublic'}
      404: {description: not_found}
      409: {description: entity_name_taken}
      422: {description: invalid_id / validation_error}
    """
    body = parse_json_body(EntityUpdate)
    result = get_entity_service().update(
        user_id=ObjectId(get_jwt_identity()),
        entity_id=_object_id_or_422(entity_id),
        data=body,
        request=request,
    )
    return jsonify(result), 200


@bp.delete("/<entity_id>")
@jwt_required()
def delete_entity(entity_id: str):
    """Delete an entity (409 while accounts reference it)
    ---
    tags: [Entities]
    security: [{bearerAuth: []}]
    responses:
      204: {description: Entity deleted.}
      401: {description: unauthorized}
      404: {description: not_found}
      409: {description: entity_in_use}
      422: {description: invalid_id}
    """
    get_entity_service().delete(
        user_id=ObjectId(get_jwt_identity()),
        entity_id=_object_id_or_422(entity_id),
        request=request,
    )
    return "", 204
