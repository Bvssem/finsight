"""Account endpoints (all mounted under /api/v1/accounts, JWT required).

Accounts are money holders (cash / bank / card / savings) with an optional
entity link. Responses embed the live balance: opening balance plus every
linked income minus every linked expense (exact TND millimes).
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from pydantic import ValidationError

from app.api.dependencies import get_account_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.http import parse_json_body
from app.schemas.accounts import AccountCreate, AccountListQuery, AccountUpdate

bp = Blueprint("accounts", __name__, url_prefix="/accounts")


def _object_id_or_422(raw_id: str) -> ObjectId:
    """Parse a path parameter as an ObjectId (uniform 422 on bad format)."""
    if not ObjectId.is_valid(raw_id):
        raise ApiError(422, ErrorCode.INVALID_ID, "The id is malformed.")
    return ObjectId(raw_id)


@bp.get("")
@jwt_required()
def list_accounts():
    """List the user's accounts with their live balances
    ---
    tags: [Accounts]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: include_archived, type: boolean, required: false,
         description: "Also return archived accounts (default false)."}
    responses:
      200:
        description: >
          Active accounts first (by name), then archived ones when
          requested. `balance` = opening_balance + income - expense.
        schema:
          type: object
          properties:
            items:
              type: array
              items: {$ref: '#/definitions/AccountPublic'}
      401: {description: unauthorized}
    """
    try:
        query = AccountListQuery.model_validate(request.args.to_dict())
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

    result = get_account_service().list(user_id=ObjectId(get_jwt_identity()), query=query)
    return jsonify(result), 200


@bp.post("")
@jwt_required()
def create_account():
    """Create an account
    ---
    tags: [Accounts]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [name, type]
            properties:
              name: {type: string, example: "Compte courant"}
              type: {type: string, enum: [cash, bank, card, savings], example: bank}
              entity_id:
                {type: [string, "null"], example: "64b64f2f9e3f1a2b3c4d5e6f",
                 description: "Optional entity (personal/professional)."}
              opening_balance:
                {type: string, example: "150.000",
                 description: "Signed, 3 decimals, default 0.000 (overdrafts allowed)."}
    responses:
      201:
        description: Account created (balance = opening_balance).
        schema: {$ref: '#/definitions/AccountPublic'}
      409: {description: account_name_taken}
      422: {description: validation_error / entity_not_found}
    """
    body = parse_json_body(AccountCreate)
    result = get_account_service().create(
        user_id=ObjectId(get_jwt_identity()), data=body, request=request
    )
    return jsonify(result), 201


@bp.get("/<account_id>")
@jwt_required()
def get_account(account_id: str):
    """Fetch one account with its live balance
    ---
    tags: [Accounts]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Account details.
        schema: {$ref: '#/definitions/AccountPublic'}
      401: {description: unauthorized}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    result = get_account_service().get(
        user_id=ObjectId(get_jwt_identity()), account_id=_object_id_or_422(account_id)
    )
    return jsonify(result), 200


@bp.patch("/<account_id>")
@jwt_required()
def update_account(account_id: str):
    """Update an account (name, type, entity, opening balance, archived flag)
    ---
    tags: [Accounts]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            properties:
              name: {type: string, example: "Compte courant BNA"}
              type: {type: string, enum: [cash, bank, card, savings]}
              entity_id:
                {type: [string, "null"], description: "null detaches the entity."}
              opening_balance: {type: string, example: "200.000"}
              archived: {type: boolean, description: "Archived accounts reject new links."}
    responses:
      200:
        description: Updated account.
        schema: {$ref: '#/definitions/AccountPublic'}
      404: {description: not_found}
      409: {description: account_name_taken}
      422: {description: invalid_id / validation_error / entity_not_found}
    """
    body = parse_json_body(AccountUpdate)
    result = get_account_service().update(
        user_id=ObjectId(get_jwt_identity()),
        account_id=_object_id_or_422(account_id),
        data=body,
        request=request,
    )
    return jsonify(result), 200


@bp.delete("/<account_id>")
@jwt_required()
def delete_account(account_id: str):
    """Delete an account (409 while transactions reference it)
    ---
    tags: [Accounts]
    security: [{bearerAuth: []}]
    responses:
      204: {description: Account deleted.}
      401: {description: unauthorized}
      404: {description: not_found}
      409: {description: account_in_use}
      422: {description: invalid_id}
    """
    get_account_service().delete(
        user_id=ObjectId(get_jwt_identity()),
        account_id=_object_id_or_422(account_id),
        request=request,
    )
    return "", 204
