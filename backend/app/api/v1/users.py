"""User self-service endpoints (mounted under /api/v1/users, JWT required).

The email and the role are immutable from this module (role changes belong
to the future admin console; the email identifies audit history).
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.api.dependencies import get_users_service
from app.core.http import parse_json_body
from app.schemas.users import AccountDeletion, PasswordChange, UserUpdate

bp = Blueprint("users", __name__, url_prefix="/users")


@bp.patch("/me")
@jwt_required()
def update_me():
    """Update the authenticated user's profile (full name)
    ---
    tags: [Users]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [full_name]
            properties:
              full_name: {type: string, example: "Claire Dupont-Martin"}
    responses:
      200:
        description: Updated profile.
        schema: {$ref: '#/definitions/UserPublic'}
      401: {description: unauthorized}
      422: {description: validation_error}
    """
    body = parse_json_body(UserUpdate)
    result = get_users_service().update_profile(
        user_id=ObjectId(get_jwt_identity()), data=body, request=request
    )
    return jsonify(result), 200


@bp.patch("/me/password")
@jwt_required()
def change_my_password():
    """Change the password (revokes every other session, returns fresh tokens)
    ---
    tags: [Users]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [current_password, new_password]
            properties:
              current_password: {type: string, example: "MonMotDePasse123"}
              new_password: {type: string, example: "NouveauMotDePasse456"}
    responses:
      200:
        description: >
          Password changed. All refresh tokens were revoked and a new pair is
          returned for the current session — the client MUST replace its
          stored tokens with these.
        schema: {$ref: '#/definitions/AuthResponse'}
      401: {description: unauthorized}
      403: {description: current_password_invalid}
      422: {description: weak_password / validation_error (same_password)}
    """
    body = parse_json_body(PasswordChange)
    result = get_users_service().change_password(
        user_id=ObjectId(get_jwt_identity()), data=body, request=request
    )
    return jsonify(result), 200


@bp.get("/me/export")
@jwt_required()
def export_my_data():
    """Export every document owned by the authenticated user (JSON)
    ---
    tags: [Users]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: >
          Complete data export: profile plus the entities, accounts,
          categories, transactions, budgets, imports, bank_links,
          journal_entries, ledger_accounts, assets, notifications,
          notification_settings and documents sections, each with a
          `counts` summary. Ids are strings, dates ISO-8601, amounts
          strings with 3 decimals. GridFS documents export their metadata
          only (binary contents stay downloadable individually).
      401: {description: unauthorized}
    """
    result = get_users_service().export_data(user_id=ObjectId(get_jwt_identity()), request=request)
    return jsonify(result), 200


@bp.post("/me/delete")
@jwt_required()
def delete_my_account():
    """Permanently delete the account and all its data
    ---
    tags: [Users]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [current_password]
            properties:
              current_password: {type: string, example: "MonMotDePasse123"}
    responses:
      200:
        description: >
          The account and every owned document were deleted (per-collection
          counts in `counts`). Sessions are destroyed; the audit trail
          keeps the deletion event (user id only, no email). The email
          becomes available for a new registration.
      401: {description: unauthorized}
      403: {description: current_password_invalid}
      422: {description: validation_error}
    """
    body = parse_json_body(AccountDeletion)
    result = get_users_service().delete_account(
        user_id=ObjectId(get_jwt_identity()), data=body, request=request
    )
    return jsonify(result), 200
