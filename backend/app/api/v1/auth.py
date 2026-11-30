"""Authentication endpoints (all mounted under /api/v1/auth).

Error responses follow the uniform envelope
``{"error": {"code", "message"}}``; codes are listed per endpoint below.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.api.dependencies import get_auth_service
from app.constants import AUTH_RATE_LIMITS
from app.core.http import parse_json_body
from app.core.tokens import bearer_token_from_request
from app.extensions import limiter
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserPublic

bp = Blueprint("auth", __name__, url_prefix="/auth")


@bp.post("/register")
@limiter.limit(AUTH_RATE_LIMITS["register"])
def register():
    """Create a new user account
    ---
    tags: [Auth]
    summary: Register a new user (role is always "user"; admin accounts are seeded)
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [email, password, full_name]
            properties:
              email: {type: string, example: claire@example.tn}
              password:
                type: string
                example: MonMotDePasse123
                description: ">= 12 chars, not common, no email inside (NIST SP 800-63B)"
              full_name: {type: string, example: Claire Dupont}
    responses:
      201:
        description: Account created; token pair + profile returned.
        schema:
          type: object
          properties:
            access_token: {type: string}
            refresh_token: {type: string}
            token_type: {type: string, example: Bearer}
            expires_in: {type: integer, example: 900}
            user: {$ref: '#/definitions/UserPublic'}
      422: {description: "Validation error (bad email, password too short) or weak_password"}
      409: {description: email_taken}
      429: {description: rate_limited}
    """
    body = parse_json_body(RegisterRequest)
    result = get_auth_service().register(
        email=body.email, password=body.password, full_name=body.full_name, request=request
    )
    return jsonify(AuthResponse(**result).model_dump(mode="json")), 201


@bp.post("/login")
@limiter.limit(AUTH_RATE_LIMITS["login"])
def login():
    """Authenticate and receive a token pair
    ---
    tags: [Auth]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [email, password]
            properties:
              email: {type: string, example: claire@example.tn}
              password: {type: string, example: MonMotDePasse123}
    responses:
      200:
        description: Authenticated; token pair + profile returned.
        schema:
          type: object
          properties:
            access_token: {type: string}
            refresh_token: {type: string}
            token_type: {type: string, example: Bearer}
            expires_in: {type: integer, example: 900}
            user: {$ref: '#/definitions/UserPublic'}
      401: {description: invalid_credentials}
      403: {description: account_disabled (only with a correct password)}
      429: {description: account_locked (progressive lockout) or rate_limited}
    """
    body = parse_json_body(LoginRequest)
    result = get_auth_service().login(email=body.email, password=body.password, request=request)
    return jsonify(AuthResponse(**result).model_dump(mode="json")), 200


@bp.post("/refresh")
@limiter.limit(AUTH_RATE_LIMITS["refresh"])
@jwt_required(refresh=True)
def refresh():
    """Rotate a refresh token (single use)
    ---
    tags: [Auth]
    security: [{bearerAuth: []}]
    description: >-
      Send the REFRESH token as the Bearer credential. Rotation is mandatory:
      the presented token is revoked and a new pair is issued. Replaying a
      revoked refresh token revokes every active session of the user.
    responses:
      200:
        description: New token pair + profile.
      401:
        description: invalid_token / token_expired (reuse triggers global revocation)
      429: {description: rate_limited}
    """
    raw_token = bearer_token_from_request()
    result = get_auth_service().refresh(refresh_token=raw_token, request=request)
    return jsonify(AuthResponse(**result).model_dump(mode="json")), 200


@bp.post("/logout")
@jwt_required(refresh=True)
def logout():
    """Revoke the presented refresh token
    ---
    tags: [Auth]
    security: [{bearerAuth: []}]
    description: Send the REFRESH token as the Bearer credential.
    responses:
      200: {description: Token revoked (access tokens expire naturally within 15 minutes).}
      401: {description: invalid_token}
    """
    get_auth_service().logout(request=request)
    return jsonify({"status": "ok"}), 200


@bp.post("/logout-all")
@jwt_required()
def logout_all():
    """Revoke every refresh token of the current user
    ---
    tags: [Auth]
    security: [{bearerAuth: []}]
    description: Authenticated with an ACCESS token; revokes all sessions.
    responses:
      200:
        description: All sessions revoked.
        schema:
          type: object
          properties:
            status: {type: string, example: ok}
            revoked_count: {type: integer}
      401: {description: unauthorized}
    """
    revoked_count = get_auth_service().logout_all(request=request)
    return jsonify({"status": "ok", "revoked_count": revoked_count}), 200


@bp.get("/me")
@jwt_required()
def me():
    """Current user profile
    ---
    tags: [Auth]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Public profile of the authenticated user.
        schema: {$ref: '#/definitions/UserPublic'}
      401: {description: unauthorized / token_expired}
    """
    user = get_auth_service().get_profile(user_id=ObjectId(get_jwt_identity()))
    return jsonify(UserPublic(**user).model_dump(mode="json")), 200
