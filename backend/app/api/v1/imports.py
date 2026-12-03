"""Import endpoints (all mounted under /api/v1/imports, JWT required).

POST accepts either a multipart file (``file`` field, .csv/.xlsx) or a JSON
body with CSV text (mobile paste path). Every import is recorded; completed
imports can be rolled back, which deletes the transactions they created.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from pydantic import ValidationError

from app.api.dependencies import get_import_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.http import parse_json_body
from app.schemas.imports import ImportCreateJson, ImportListQuery

bp = Blueprint("imports", __name__, url_prefix="/imports")


def _object_id_or_422(raw_id: str) -> ObjectId:
    """Parse a path parameter as an ObjectId (uniform 422 on bad format)."""
    if not ObjectId.is_valid(raw_id):
        raise ApiError(422, ErrorCode.INVALID_ID, "The id is malformed.")
    return ObjectId(raw_id)


def _account_id_or_none() -> ObjectId | None:
    """Optional ``account_id`` form/query field, validated uniformly."""
    raw = request.form.get("account_id") or request.args.get("account_id") or ""
    if raw in ("", "null"):
        return None
    if not ObjectId.is_valid(raw):
        raise ApiError(422, ErrorCode.INVALID_ID, "The account_id is malformed.")
    return ObjectId(raw)


@bp.post("")
@jwt_required()
def create_import():
    """Import transactions from a CSV or Excel file
    ---
    tags: [Imports]
    security: [{bearerAuth: []}]
    consumes: [multipart/form-data, application/json]
    parameters:
      - {in: formData, name: file, type: file, required: false,
         description: "CSV or .xlsx file. Columns: date, type, amount, category, note."}
      - {in: formData, name: account_id, type: string, required: false,
         description: "Attach the imported transactions to this account."}
    responses:
      201:
        description: >
          Import completed. All rows were valid and the transactions were
          created; `counts` summarizes them. The import can be rolled back.
        schema: {$ref: '#/definitions/ImportPublic'}
      413: {description: import_file_too_large}
      415: {description: import_invalid_file (bad format / missing columns)}
      422:
        description: >
          validation errors; import_row_errors carries the first row
          errors (nothing was imported).
    """
    if request.content_type and request.content_type.startswith("multipart/"):
        uploaded = request.files.get("file")
        if uploaded is None:
            raise ApiError(400, ErrorCode.BAD_REQUEST, "A 'file' part is required.")
        result = get_import_service().create_from_upload(
            user_id=ObjectId(get_jwt_identity()),
            filename=uploaded.filename or "import.csv",
            data=uploaded.read(),
            account_id=_account_id_or_none(),
            request=request,
        )
        return jsonify(result), 201

    body = parse_json_body(ImportCreateJson)
    result = get_import_service().create_from_json(
        user_id=ObjectId(get_jwt_identity()),
        filename=body.filename,
        content=body.content,
        account_id=ObjectId(body.account_id) if body.account_id else None,
        request=request,
    )
    return jsonify(result), 201


@bp.get("")
@jwt_required()
def list_imports():
    """List the import history (completed, failed and rolled back)
    ---
    tags: [Imports]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: page, type: integer, required: false, example: 1}
      - {in: query, name: page_size, type: integer, required: false, example: 20}
    responses:
      200:
        description: Paginated import history, newest first.
        schema:
          type: object
          properties:
            items: {type: array, items: {$ref: '#/definitions/ImportPublic'}}
            page: {type: integer}
            page_size: {type: integer}
            total: {type: integer}
      401: {description: unauthorized}
    """
    try:
        query = ImportListQuery.model_validate(request.args.to_dict())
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

    result = get_import_service().list(
        user_id=ObjectId(get_jwt_identity()), page=query.page, page_size=query.page_size
    )
    return jsonify(result), 200


@bp.get("/<import_id>")
@jwt_required()
def get_import(import_id: str):
    """Fetch one import (row errors included when it failed)
    ---
    tags: [Imports]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Import details.
        schema: {$ref: '#/definitions/ImportPublic'}
      401: {description: unauthorized}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    result = get_import_service().get(
        user_id=ObjectId(get_jwt_identity()), import_id=_object_id_or_422(import_id)
    )
    return jsonify(result), 200


@bp.post("/<import_id>/rollback")
@jwt_required()
def rollback_import(import_id: str):
    """Delete every transaction created by a completed import
    ---
    tags: [Imports]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Import rolled back (status becomes "rolled_back").
        schema: {$ref: '#/definitions/ImportPublic'}
      401: {description: unauthorized}
      404: {description: not_found}
      409: {description: import_already_rolled_back / import_not_rollable}
      422: {description: invalid_id}
    """
    result = get_import_service().rollback(
        user_id=ObjectId(get_jwt_identity()),
        import_id=_object_id_or_422(import_id),
        request=request,
    )
    return jsonify(result), 200
