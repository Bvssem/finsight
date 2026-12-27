"""Document endpoints (GridFS archive, all under /api/v1/documents, JWT).

POST accepts a multipart file (``file`` field) or a JSON body with base64
(mobile ``expo-image-picker``). Only JPEG, PNG and PDF pass the magic-byte
check; the client-declared MIME type is ignored.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, Response, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.api.dependencies import get_documents_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.http import parse_json_body
from app.schemas.documents import (
    DocumentListQuery,
    DocumentTagAdd,
    DocumentUpdate,
    DocumentUploadJson,
)

bp = Blueprint("documents", __name__, url_prefix="/documents")


def _object_id_or_422(raw_id: str) -> ObjectId:
    """Parse a path parameter as an ObjectId (uniform 422 on bad format)."""
    if not ObjectId.is_valid(raw_id):
        raise ApiError(422, ErrorCode.INVALID_ID, "The id is malformed.")
    return ObjectId(raw_id)


def _transaction_id_or_none() -> ObjectId | None:
    """Optional ``transaction_id`` form field, validated uniformly."""
    raw = request.form.get("transaction_id") or ""
    if raw in ("", "null"):
        return None
    if not ObjectId.is_valid(raw):
        raise ApiError(422, ErrorCode.INVALID_ID, "The transaction_id is malformed.")
    return ObjectId(raw)


@bp.post("")
@jwt_required()
def upload_document():
    """Upload a document (receipt) to the GridFS archive
    ---
    tags: [Documents]
    security: [{bearerAuth: []}]
    consumes: [multipart/form-data, application/json]
    parameters:
      - {in: formData, name: file, type: file, required: false,
         description: "JPEG, PNG or PDF (multipart)."}
      - {in: formData, name: transaction_id, type: string, required: false,
         description: "Attach the document to one of your transactions."}
    responses:
      201:
        description: Document stored (metadata returned).
        schema: {$ref: '#/definitions/DocumentPublic'}
      400: {description: bad_request (missing file part / bad base64)}
      404: {description: not_found (unknown transaction)}
      413: {description: document_too_large}
      415: {description: document_invalid_type}
    """
    if request.content_type and request.content_type.startswith("multipart/"):
        uploaded = request.files.get("file")
        if uploaded is None:
            raise ApiError(400, ErrorCode.BAD_REQUEST, "A 'file' part is required.")
        result = get_documents_service().upload(
            user_id=ObjectId(get_jwt_identity()),
            filename=uploaded.filename or "document",
            data=uploaded.read(),
            transaction_id=_transaction_id_or_none(),
            request=request,
        )
        return jsonify(result), 201

    body = parse_json_body(DocumentUploadJson)
    result = get_documents_service().upload_base64(
        user_id=ObjectId(get_jwt_identity()),
        filename=body.filename,
        content_base64=body.content_base64,
        transaction_id=ObjectId(body.transaction_id) if body.transaction_id else None,
        request=request,
    )
    return jsonify(result), 201


@bp.get("")
@jwt_required()
def list_documents():
    """List the user's documents (paginated, filterable)
    ---
    tags: [Documents]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: transaction_id, type: string, required: false}
      - {in: query, name: q, type: string, required: false,
         description: "Substring search over the filename AND the tags,
                       case- and accent-insensitive."}
      - {in: query, name: tags, type: string, required: false,
         description: "Comma-separated tag filter; a document must carry
                       ALL of them (matched case/accent-insensitively)."}
      - {in: query, name: retention, type: boolean, required: false,
         description: "true → only retention-flagged documents; false →
                       only unflagged ones."}
      - {in: query, name: page, type: integer, minimum: 1, default: 1}
      - {in: query, name: page_size, type: integer, minimum: 1, maximum: 100, default: 20}
    responses:
      200:
        description: Document metadata, newest first.
        schema:
          type: object
          properties:
            items: {type: array, items: {$ref: '#/definitions/DocumentPublic'}}
            page: {type: integer}
            page_size: {type: integer}
            total: {type: integer}
            total_pages: {type: integer}
      401: {description: unauthorized}
      422: {description: invalid_id / validation_error (query)}
    """
    query = DocumentListQuery.model_validate(request.args.to_dict())
    result = get_documents_service().list(user_id=ObjectId(get_jwt_identity()), query=query)
    return jsonify(result), 200


@bp.get("/<document_id>")
@jwt_required()
def get_document(document_id: str):
    """Fetch one document's metadata
    ---
    tags: [Documents]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Document metadata.
        schema: {$ref: '#/definitions/DocumentPublic'}
      401: {description: unauthorized}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    result = get_documents_service().get(
        user_id=ObjectId(get_jwt_identity()), document_id=_object_id_or_422(document_id)
    )
    return jsonify(result), 200


@bp.get("/<document_id>/content")
@jwt_required()
def download_document(document_id: str):
    """Download the binary content of one document
    ---
    tags: [Documents]
    security: [{bearerAuth: []}]
    produces: [image/jpeg, image/png, application/pdf]
    responses:
      200:
        description: The file bytes (inline; see Content-Disposition).
      401: {description: unauthorized}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    content, metadata = get_documents_service().open_content(
        user_id=ObjectId(get_jwt_identity()), document_id=_object_id_or_422(document_id)
    )
    response = Response(content, mimetype=metadata["content_type"])
    response.headers["Content-Disposition"] = (
        f"inline; filename=\"{metadata['filename'].replace('\"', '')}\""
    )
    response.headers["Cache-Control"] = "private, max-age=0, no-store"
    return response


@bp.post("/<document_id>/tags")
@jwt_required()
def add_document_tag(document_id: str):
    """Add one tag to a document
    ---
    tags: [Documents]
    security: [{bearerAuth: []}]
    parameters:
      - {in: path, name: document_id, type: string, required: true}
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [tag]
            properties:
              tag: {type: string, example: facture, maxLength: 40}
    responses:
      200:
        description: Updated document (adding an existing tag is a no-op).
        schema: {$ref: '#/definitions/DocumentPublic'}
      401: {description: unauthorized}
      404: {description: not_found (unknown or foreign document)}
      422: {description: validation_error / document_tag_limit}
    """
    body = parse_json_body(DocumentTagAdd)
    result = get_documents_service().add_tag(
        user_id=ObjectId(get_jwt_identity()),
        document_id=_object_id_or_422(document_id),
        tag=body.tag,
        request=request,
    )
    return jsonify(result), 200


@bp.delete("/<document_id>/tags/<path:tag>")
@jwt_required()
def remove_document_tag(document_id: str, tag: str):
    """Remove one tag from a document
    ---
    tags: [Documents]
    security: [{bearerAuth: []}]
    parameters:
      - {in: path, name: document_id, type: string, required: true}
      - {in: path, name: tag, type: string, required: true,
         description: "The tag to remove (matched case- and accent-insensitively;
                       URL-encode special characters)."}
    responses:
      200:
        description: Updated document.
        schema: {$ref: '#/definitions/DocumentPublic'}
      401: {description: unauthorized}
      404: {description: not_found (document) / document_tag_not_found (tag)}
      422: {description: invalid_id}
    """
    result = get_documents_service().remove_tag(
        user_id=ObjectId(get_jwt_identity()),
        document_id=_object_id_or_422(document_id),
        tag=tag,
        request=request,
    )
    return jsonify(result), 200


@bp.patch("/<document_id>")
@jwt_required()
def update_document(document_id: str):
    """Update document metadata (retention flag)
    ---
    tags: [Documents]
    security: [{bearerAuth: []}]
    parameters:
      - {in: path, name: document_id, type: string, required: true}
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [retention]
            properties:
              retention: {type: boolean, example: true}
    responses:
      200:
        description: Updated document (setting the current value is a no-op).
        schema: {$ref: '#/definitions/DocumentPublic'}
      401: {description: unauthorized}
      404: {description: not_found}
      422: {description: invalid_id / validation_error}
    """
    body = parse_json_body(DocumentUpdate)
    if body.retention is None:
        # {"retention": null} would silently mean false — refuse it.
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "retention must be a boolean.")
    result = get_documents_service().update_retention(
        user_id=ObjectId(get_jwt_identity()),
        document_id=_object_id_or_422(document_id),
        retention=body.retention,
        request=request,
    )
    return jsonify(result), 200


@bp.delete("/<document_id>")
@jwt_required()
def delete_document(document_id: str):
    """Delete a document from the archive
    ---
    tags: [Documents]
    security: [{bearerAuth: []}]
    responses:
      204: {description: Document deleted.}
      401: {description: unauthorized}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    get_documents_service().delete(
        user_id=ObjectId(get_jwt_identity()),
        document_id=_object_id_or_422(document_id),
        request=request,
    )
    return "", 204
