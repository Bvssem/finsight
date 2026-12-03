"""Bank endpoints (all mounted under /api/v1/bank, JWT required).

Sprint 5 ships the provider registry and the deterministic ``sandbox``
provider. A synchronization creates one rollbackable import record — the
same machinery as CSV/Excel imports.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.api.dependencies import get_bank_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.http import parse_json_body
from app.schemas.bank import BankLinkCreate

bp = Blueprint("bank", __name__, url_prefix="/bank")


def _object_id_or_422(raw_id: str) -> ObjectId:
    """Parse a path parameter as an ObjectId (uniform 422 on bad format)."""
    if not ObjectId.is_valid(raw_id):
        raise ApiError(422, ErrorCode.INVALID_ID, "The id is malformed.")
    return ObjectId(raw_id)


@bp.get("/providers")
@jwt_required()
def list_providers():
    """List the available bank providers
    ---
    tags: [Bank]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Provider catalog (Sprint 5: the sandbox only).
        schema:
          type: object
          properties:
            items:
              type: array
              items:
                type: object
                properties:
                  id: {type: string, example: sandbox}
                  name: {type: string, example: "Banque Sandbox (démo)"}
                  sandbox: {type: boolean}
      401: {description: unauthorized}
    """
    return jsonify({"items": get_bank_service().list_providers()}), 200


@bp.get("/links")
@jwt_required()
def list_links():
    """List the user's bank connections
    ---
    tags: [Bank]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Links with their embedded account.
        schema:
          type: object
          properties:
            items: {type: array, items: {$ref: '#/definitions/BankLinkPublic'}}
      401: {description: unauthorized}
    """
    result = get_bank_service().list_links(user_id=ObjectId(get_jwt_identity()))
    return jsonify(result), 200


@bp.post("/links")
@jwt_required()
def create_link():
    """Link one account to a provider
    ---
    tags: [Bank]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [provider, account_id]
            properties:
              provider: {type: string, example: sandbox}
              account_id: {type: string, example: "64b64f2f9e3f1a2b3c4d5e6f"}
    responses:
      201:
        description: Link created.
        schema: {$ref: '#/definitions/BankLinkPublic'}
      401: {description: unauthorized}
      404: {description: account_not_found}
      409: {description: bank_link_exists / account_archived}
      422: {description: bank_provider_unknown / validation_error}
    """
    body = parse_json_body(BankLinkCreate)
    result = get_bank_service().link(
        user_id=ObjectId(get_jwt_identity()),
        provider_id=body.provider,
        account_id=ObjectId(body.account_id),
        request=request,
    )
    return jsonify(result), 201


@bp.delete("/links/<link_id>")
@jwt_required()
def delete_link(link_id: str):
    """Unlink a bank connection (transactions already imported are kept)
    ---
    tags: [Bank]
    security: [{bearerAuth: []}]
    responses:
      204: {description: Link deleted.}
      401: {description: unauthorized}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    get_bank_service().unlink(
        user_id=ObjectId(get_jwt_identity()),
        link_id=_object_id_or_422(link_id),
        request=request,
    )
    return "", 204


@bp.post("/links/<link_id>/sync")
@jwt_required()
def sync_link(link_id: str):
    """Synchronize a bank connection (sandbox: deterministic movements)
    ---
    tags: [Bank]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: >
          Sync result. New movements were imported through a rollbackable
          import record; already-known movements (same external id) were
          skipped. When everything was a duplicate, `import_record` is null.
        schema: {$ref: '#/definitions/BankSyncResult'}
      401: {description: unauthorized}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    result = get_bank_service().sync(
        user_id=ObjectId(get_jwt_identity()),
        link_id=_object_id_or_422(link_id),
        request=request,
    )
    return jsonify(result), 200
