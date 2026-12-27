"""Expense report endpoints / notes de frais (Phase 7).

All owner endpoints live under ``/api/v1/expense-reports`` (JWT required,
user-scoped queries — IDOR is answered with 404). Approve and reject are
admin-only (DB-verified role) and can never target the admin's own report.

Status machine: ``draft -> submitted`` (owner submits), ``submitted ->
approved | rejected`` (admin decides), ``rejected -> draft`` (the owner's
edit reopens the report). Edit/delete only in draft; the total is computed
server-side (Decimal128, 3 TND decimals).
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, Response, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from pydantic import ValidationError

from app.api.dependencies import get_expense_reports_service
from app.constants import ErrorCode
from app.core.errors import ApiError
from app.core.guards import admin_required
from app.core.http import parse_json_body
from app.schemas.expense_reports import (
    ExpenseReportCreate,
    ExpenseReportListQuery,
    ExpenseReportReject,
    ExpenseReportUpdate,
)

bp = Blueprint("expense_reports", __name__, url_prefix="/expense-reports")


def _object_id_or_422(raw_id: str) -> ObjectId:
    """Parse a path parameter as an ObjectId (uniform 422 on bad format)."""
    if not ObjectId.is_valid(raw_id):
        raise ApiError(422, ErrorCode.INVALID_ID, "The id is malformed.")
    return ObjectId(raw_id)


def _list_query_or_422() -> ExpenseReportListQuery:
    try:
        return ExpenseReportListQuery.model_validate(request.args.to_dict())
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


@bp.get("")
@jwt_required()
def list_expense_reports():
    """List the user's expense reports (paginated, optional status filter)
    ---
    tags: [Expense reports]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: page, type: integer, minimum: 1, default: 1}
      - {in: query, name: page_size, type: integer, minimum: 1, maximum: 100,
         default: 20}
      - {in: query, name: status, type: string, required: false,
         enum: [draft, submitted, approved, rejected]}
    responses:
      200:
        description: >
          Paginated notes de frais, newest first. Items carry the
          server-computed total (TND string, 3 decimals).
        schema:
          type: object
          properties:
            items:
              type: array
              items: {$ref: '#/definitions/ExpenseReportPublic'}
            page: {type: integer}
            page_size: {type: integer}
            total: {type: integer}
            total_pages: {type: integer}
      401: {description: unauthorized}
      422: {description: validation_error}
    """
    query = _list_query_or_422()
    result = get_expense_reports_service().list_reports(
        user_id=ObjectId(get_jwt_identity()), query=query
    )
    return jsonify(result), 200


@bp.post("")
@jwt_required()
def create_expense_report():
    """Create a draft note de frais
    ---
    tags: [Expense reports]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [title, transaction_ids]
            properties:
              title: {type: string, example: "Déplacements Tunis — décembre"}
              period:
                {type: [string, "null"], example: "2026-12",
                 description: "optional YYYY-MM label"}
              transaction_ids:
                type: array
                minItems: 1
                maxItems: 100
                items: {type: string}
                example: ["64b64f2f9e3f1a2b3c4d5e6f"]
    responses:
      201:
        description: Draft created (total computed server-side, transactions embedded).
        schema: {$ref: '#/definitions/ExpenseReportPublic'}
      401: {description: unauthorized}
      409: {description: expense_report_transaction_in_use}
      422: {description: validation_error / expense_report_transaction_invalid}
    """
    body = parse_json_body(ExpenseReportCreate)
    result = get_expense_reports_service().create(
        user_id=ObjectId(get_jwt_identity()), data=body, request=request
    )
    return jsonify(result), 201


@bp.get("/<report_id>")
@jwt_required()
def get_expense_report(report_id: str):
    """Fetch one report with its embedded transactions
    ---
    tags: [Expense reports]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Report detail (embedded transaction lines).
        schema: {$ref: '#/definitions/ExpenseReportPublic'}
      401: {description: unauthorized}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    result = get_expense_reports_service().get(
        user_id=ObjectId(get_jwt_identity()), report_id=_object_id_or_422(report_id)
    )
    return jsonify(result), 200


@bp.patch("/<report_id>")
@jwt_required()
def update_expense_report(report_id: str):
    """Edit a draft (editing a rejected report reopens it as a draft)
    ---
    tags: [Expense reports]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            properties:
              title: {type: string}
              period: {type: [string, "null"], description: "null clears the label"}
              transaction_ids: {type: array, minItems: 1, items: {type: string}}
    responses:
      200:
        description: Updated report (reopened as draft when it was rejected).
        schema: {$ref: '#/definitions/ExpenseReportPublic'}
      401: {description: unauthorized}
      404: {description: not_found}
      409: {description: expense_report_not_draft / expense_report_transaction_in_use}
      422: {description: invalid_id / validation_error / expense_report_transaction_invalid}
    """
    body = parse_json_body(ExpenseReportUpdate)
    result = get_expense_reports_service().update(
        user_id=ObjectId(get_jwt_identity()),
        report_id=_object_id_or_422(report_id),
        data=body,
        request=request,
    )
    return jsonify(result), 200


@bp.delete("/<report_id>")
@jwt_required()
def delete_expense_report(report_id: str):
    """Delete a draft report (releases its transactions)
    ---
    tags: [Expense reports]
    security: [{bearerAuth: []}]
    responses:
      204: {description: Report deleted.}
      401: {description: unauthorized}
      404: {description: not_found}
      409: {description: expense_report_not_draft}
      422: {description: invalid_id}
    """
    get_expense_reports_service().delete(
        user_id=ObjectId(get_jwt_identity()),
        report_id=_object_id_or_422(report_id),
        request=request,
    )
    return "", 204


@bp.post("/<report_id>/submit")
@jwt_required()
def submit_expense_report(report_id: str):
    """Submit the report for decision (draft -> submitted)
    ---
    tags: [Expense reports]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Submitted report (total recomputed at submission).
        schema: {$ref: '#/definitions/ExpenseReportPublic'}
      401: {description: unauthorized}
      404: {description: not_found}
      409: {description: expense_report_invalid_transition}
      422: {description: invalid_id / expense_report_transaction_invalid}
    """
    result = get_expense_reports_service().submit(
        user_id=ObjectId(get_jwt_identity()),
        report_id=_object_id_or_422(report_id),
        request=request,
    )
    return jsonify(result), 200


def _optional_reject_body() -> str | None:
    """The reject body is optional; a provided one is still validated."""
    data = request.get_json(silent=True)
    if data is None:
        return None
    if not isinstance(data, dict):
        raise ApiError(400, ErrorCode.BAD_JSON, "Request body must be a JSON object.")
    return ExpenseReportReject.model_validate(data).reason


@bp.post("/<report_id>/approve")
@admin_required
def approve_expense_report(report_id: str):
    """Approve a submitted report (admin, never its owner)
    ---
    tags: [Expense reports]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Approved report.
        schema: {$ref: '#/definitions/ExpenseReportPublic'}
      401: {description: unauthorized}
      403: {description: forbidden / expense_report_self_decision}
      404: {description: not_found}
      409: {description: expense_report_invalid_transition}
      422: {description: invalid_id}
    """
    result = get_expense_reports_service().approve(
        admin_id=ObjectId(get_jwt_identity()),
        report_id=_object_id_or_422(report_id),
        request=request,
    )
    return jsonify(result), 200


@bp.post("/<report_id>/reject")
@admin_required
def reject_expense_report(report_id: str):
    """Reject a submitted report (admin, never its owner; claims released)
    ---
    tags: [Expense reports]
    security: [{bearerAuth: []}]
    requestBody:
      required: false
      content:
        application/json:
          schema:
            type: object
            properties:
              reason: {type: string, maxLength: 300, example: "Justificatif manquant"}
    responses:
      200:
        description: Rejected report (its transactions are freed for reuse).
        schema: {$ref: '#/definitions/ExpenseReportPublic'}
      401: {description: unauthorized}
      403: {description: forbidden / expense_report_self_decision}
      404: {description: not_found}
      409: {description: expense_report_invalid_transition}
      422: {description: invalid_id}
    """
    body = _optional_reject_body()
    result = get_expense_reports_service().reject(
        admin_id=ObjectId(get_jwt_identity()),
        report_id=_object_id_or_422(report_id),
        reason=body,
        request=request,
    )
    return jsonify(result), 200


@bp.get("/<report_id>/pdf")
@jwt_required()
def expense_report_pdf(report_id: str):
    """The note de frais as a printable French PDF (reportlab)
    ---
    tags: [Expense reports]
    security: [{bearerAuth: []}]
    produces: [application/pdf]
    responses:
      200:
        description: The PDF bytes (attachment; see Content-Disposition).
      401: {description: unauthorized}
      404: {description: not_found}
      422: {description: invalid_id}
    """
    pdf = get_expense_reports_service().pdf(
        user_id=ObjectId(get_jwt_identity()),
        report_id=_object_id_or_422(report_id),
        request=request,
    )
    response = Response(pdf, mimetype="application/pdf")
    response.headers["Content-Disposition"] = (
        f'attachment; filename="note-de-frais-{report_id}.pdf"'
    )
    response.headers["Cache-Control"] = "private, no-store"
    return response
