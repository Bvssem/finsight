"""Journal entry endpoints (all under /api/v1/journal-entries, JWT, Sprint 7).

The ledger is append-only: entries can be created and read, never modified
or deleted — accounting corrections are reversing entries (extournes,
Phase 6: POST /<id>/reverse). Every query is user-scoped.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.api.dependencies import get_accounting_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.http import parse_json_body
from app.schemas.accounting import (
    JournalCreate,
    JournalListQuery,
    ReversalCreate,
)

bp = Blueprint("journal", __name__, url_prefix="/journal-entries")


def _object_id_or_422(raw_id: str) -> ObjectId:
    if not ObjectId.is_valid(raw_id):
        raise ApiError(422, ErrorCode.INVALID_ID, "The id is malformed.")
    return ObjectId(raw_id)


@bp.post("")
@jwt_required()
def create_journal_entry():
    """Append one balanced double-entry to the journal
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    consumes: [application/json]
    parameters:
      - {in: body, name: entry, required: true, schema: {$ref: '#/definitions/JournalCreate'}}
    responses:
      201:
        description: The stored entry (accounts embedded per line).
        schema: {$ref: '#/definitions/JournalEntryPublic'}
      400: {description: bad_json}
      401: {description: unauthorized}
      404: {description: ledger_account_not_found (unknown or foreign account)}
      422:
        description: >
          validation_error / journal_lines (2-8 lines) / journal_line_one_side
          (exactly one positive side) / journal_unbalanced / vat_rate_invalid /
          vat_amount_required
    """
    payload = parse_json_body(JournalCreate)
    result = get_accounting_service().create_entry(
        user_id=ObjectId(get_jwt_identity()), payload=payload, request=request
    )
    return jsonify(result), 201


@bp.get("")
@jwt_required()
def list_journal_entries():
    """List the user's journal entries, newest first
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: date_from, type: string, required: false, example: "2026-01-01"}
      - {in: query, name: date_to, type: string, required: false, example: "2026-12-31"}
      - {in: query, name: page, type: integer, required: false, example: 1}
      - {in: query, name: page_size, type: integer, required: false, example: 20}
    responses:
      200:
        description: Paginated entries with accounts embedded per line.
      401: {description: unauthorized}
      422: {description: validation_error (bad dates / pagination)}
    """
    query = JournalListQuery.model_validate(request.args.to_dict())
    service = get_accounting_service()
    user_id = ObjectId(get_jwt_identity())
    entity_id = service.resolve_entity(user_id, query.entity_id) if query.entity_id else None
    result = service.list_entries(
        user_id=user_id,
        date_from=query.date_from,
        date_to=query.date_to,
        entity_id=entity_id,
        page=query.page,
        page_size=query.page_size,
    )
    return jsonify(result), 200


@bp.get("/<entry_id>")
@jwt_required()
def get_journal_entry(entry_id: str):
    """Fetch one journal entry
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: path, name: entry_id, type: string, required: true}
    responses:
      200:
        description: The entry with accounts embedded per line.
        schema: {$ref: '#/definitions/JournalEntryPublic'}
      401: {description: unauthorized}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    result = get_accounting_service().get_entry(
        user_id=ObjectId(get_jwt_identity()), entry_id=_object_id_or_422(entry_id)
    )
    return jsonify(result), 200


@bp.post("/<entry_id>/reverse")
@jwt_required()
def reverse_journal_entry(entry_id: str):
    """Reverse (extourne) one journal entry with a mirrored entry
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    consumes: [application/json]
    parameters:
      - {in: path, name: entry_id, type: string, required: true}
      - in: body
        name: options
        required: false
        schema:
          type: object
          properties:
            date: {type: string, example: "2026-12-11T00:00:00Z",
                   description: "Defaults to today."}
            reference: {type: string, maxLength: 40}
            note: {type: string, maxLength: 500}
    responses:
      201:
        description: >
          The created reversal (mirrored lines, same entity, linked via
          reversal_of / reversed_by).
      401: {description: unauthorized}
      404: {description: not_found}
      409: {description: journal_already_reversed / journal_is_reversal}
      422: {description: invalid_id / validation_error}
    """
    payload: ReversalCreate | None = None
    if request.is_json:
        payload = parse_json_body(ReversalCreate)
    result = get_accounting_service().reverse_entry(
        user_id=ObjectId(get_jwt_identity()),
        entry_id=_object_id_or_422(entry_id),
        payload=payload,
        request=request,
    )
    return jsonify(result), 201
