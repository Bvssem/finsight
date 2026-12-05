"""Receipt OCR endpoints (all under /api/v1/receipts, JWT).

Scanning runs Tesseract on an archived JPEG/PNG document, parses
merchant/date/amount/VAT (with confidence scores) from the text and returns
suggested transaction matches (same exact amount, date within the configured
tolerance). Attaching links a receipt to one of the user's transactions;
drafts freeze a scan into reviewable fields that confirm into a transaction.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.api.dependencies import get_receipt_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.http import parse_json_body
from app.schemas.receipts import AttachRequest, DraftConfirmRequest

bp = Blueprint("receipts", __name__, url_prefix="/receipts")


def _object_id_or_422(raw_id: str) -> ObjectId:
    """Parse a path parameter as an ObjectId (uniform 422 on bad format)."""
    if not ObjectId.is_valid(raw_id):
        raise ApiError(422, ErrorCode.INVALID_ID, "The id is malformed.")
    return ObjectId(raw_id)


@bp.post("/<document_id>/scan")
@jwt_required()
def scan_receipt(document_id: str):
    """OCR a receipt document and suggest matching transactions
    ---
    tags: [Receipts]
    security: [{bearerAuth: []}]
    parameters:
      - {in: path, name: document_id, type: string, required: true}
    responses:
      200:
        description: >
          The stored scan: parsed fields (each may be null), the raw OCR text
          (truncated) and up to 5 suggested transactions, closest date first.
        schema: {$ref: '#/definitions/ReceiptScanPublic'}
      401: {description: unauthorized}
      404: {description: not_found (unknown document)}
      415: {description: ocr_unsupported_type (PDF or undecodable image)}
      422: {description: invalid_id}
      503: {description: ocr_unavailable (Tesseract missing on the server)}
    """
    result = get_receipt_service().scan(
        user_id=ObjectId(get_jwt_identity()),
        document_id=_object_id_or_422(document_id),
        request=request,
    )
    return jsonify(result), 200


@bp.get("/<document_id>/scan")
@jwt_required()
def get_scan(document_id: str):
    """Fetch the latest stored scan of a receipt document
    ---
    tags: [Receipts]
    security: [{bearerAuth: []}]
    parameters:
      - {in: path, name: document_id, type: string, required: true}
    responses:
      200:
        description: The most recent scan (match suggestions recomputed live).
        schema: {$ref: '#/definitions/ReceiptScanPublic'}
      401: {description: unauthorized}
      404: {description: not_found (unknown document or never scanned)}
      422: {description: invalid_id}
    """
    result = get_receipt_service().last_scan(
        user_id=ObjectId(get_jwt_identity()),
        document_id=_object_id_or_422(document_id),
    )
    return jsonify(result), 200


@bp.post("/<document_id>/attach")
@jwt_required()
def attach_receipt(document_id: str):
    """Link a receipt document to one of the user's transactions
    ---
    tags: [Receipts]
    security: [{bearerAuth: []}]
    consumes: [application/json]
    parameters:
      - {in: path, name: document_id, type: string, required: true}
    responses:
      200:
        description: The updated document metadata (transaction_id set).
        schema: {$ref: '#/definitions/DocumentPublic'}
      400: {description: bad_json}
      401: {description: unauthorized}
      404: {description: not_found (unknown document or transaction)}
      422: {description: invalid_id / validation_error}
    """
    body = parse_json_body(AttachRequest)
    result = get_receipt_service().attach(
        user_id=ObjectId(get_jwt_identity()),
        document_id=_object_id_or_422(document_id),
        transaction_id=ObjectId(body.transaction_id),
        request=request,
    )
    return jsonify(result), 200


@bp.post("/<document_id>/draft")
@jwt_required()
def create_draft(document_id: str):
    """Freeze the latest scan into a pending draft on the receipt
    ---
    tags: [Receipts]
    security: [{bearerAuth: []}]
    parameters:
      - {in: path, name: document_id, type: string, required: true}
    responses:
      200:
        description: >
          The updated document metadata: ``draft`` is pending with the frozen
          amount/date/note parsed from the scan. A draft is NOT a transaction —
          statistics and budgets never see it until confirmation.
        schema: {$ref: '#/definitions/DocumentPublic'}
      401: {description: unauthorized}
      404: {description: not_found (unknown document)}
      409: {description: receipt_draft_no_scan / receipt_draft_no_amount /
        receipt_draft_exists / document_already_linked}
      422: {description: invalid_id}
    """
    result = get_receipt_service().create_draft(
        user_id=ObjectId(get_jwt_identity()),
        document_id=_object_id_or_422(document_id),
        request=request,
    )
    return jsonify(result), 200


@bp.post("/<document_id>/draft/confirm")
@jwt_required()
def confirm_draft(document_id: str):
    """Create the expense transaction from the pending draft and link it
    ---
    tags: [Receipts]
    security: [{bearerAuth: []}]
    consumes: [application/json]
    parameters:
      - {in: path, name: document_id, type: string, required: true}
    responses:
      200:
        description: >
          ``{transaction, document}`` — the created transaction (validated by
          the regular creation path: category kind, account ownership, TND
          amount) and the updated document (draft confirmed, receipt linked).
          All body fields are optional overrides of the frozen draft values.
      400: {description: bad_json}
      401: {description: unauthorized}
      404: {description: not_found (unknown document)}
      409: {description: receipt_draft_not_found / document_already_linked}
      422: {description: invalid_id / validation_error (incl. missing date)}
    """
    # The body is entirely optional (all fields override frozen draft
    # values); an empty request body confirms the draft as-is.
    if request.get_data(cache=True):
        body = parse_json_body(DraftConfirmRequest)
    else:
        body = DraftConfirmRequest()
    result = get_receipt_service().confirm_draft(
        user_id=ObjectId(get_jwt_identity()),
        document_id=_object_id_or_422(document_id),
        data=body,
        request=request,
    )
    return jsonify(result), 200


@bp.post("/<document_id>/draft/discard")
@jwt_required()
def discard_draft(document_id: str):
    """Drop the pending draft (the stored scan result is kept)
    ---
    tags: [Receipts]
    security: [{bearerAuth: []}]
    parameters:
      - {in: path, name: document_id, type: string, required: true}
    responses:
      200:
        description: The updated document metadata (draft removed).
        schema: {$ref: '#/definitions/DocumentPublic'}
      401: {description: unauthorized}
      404: {description: not_found (unknown document)}
      409: {description: receipt_draft_not_found}
      422: {description: invalid_id}
    """
    result = get_receipt_service().discard_draft(
        user_id=ObjectId(get_jwt_identity()),
        document_id=_object_id_or_422(document_id),
        request=request,
    )
    return jsonify(result), 200
