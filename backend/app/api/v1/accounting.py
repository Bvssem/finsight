"""Accounting endpoints (all under /api/v1/accounting, JWT, Sprint 7 + Phase 6).

The chart of accounts is read-only (seeded at registration). Statements are
recomputed from the immutable journal on every request; the .xlsx / .pdf
variants export the same numbers (audited). Phase 6 adds the trial balance,
the cash-flow report with its stated forecast method, configurable VAT
rates, PDF exports and per-entity filtering (``?entity_id=``).
"""

from __future__ import annotations

from datetime import UTC, datetime

from bson import ObjectId
from flask import Blueprint, Response, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.api.dependencies import get_accounting_service
from app.core.http import parse_json_body
from app.schemas.accounting import (
    CashFlowQuery,
    GenerateEntriesPayload,
    MonthQuery,
    VatRatesPayload,
    YearQuery,
)

bp = Blueprint("accounting", __name__, url_prefix="/accounting")

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _current_year() -> int:
    return datetime.now(UTC).year


def _resolve_year() -> int:
    query = YearQuery.model_validate(request.args.to_dict())
    if query.year is not None:
        return query.year
    return _current_year()


def _resolve_entity(query: MonthQuery | YearQuery | CashFlowQuery) -> ObjectId | None:
    """Resolve ``?entity_id=`` to an owned entity (404 when foreign)."""
    if query.entity_id is None:
        return None
    user_id = ObjectId(get_jwt_identity())
    return get_accounting_service().resolve_entity(user_id, query.entity_id)


@bp.get("/accounts")
@jwt_required()
def chart_of_accounts():
    """The user's chart of accounts (seeded, immutable)
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: Chart of accounts ordered by code (class 1..7).
        schema:
          type: object
          properties:
            items:
              type: array
              items:
                type: object
                properties:
                  id: {type: string}
                  code: {type: string, example: "532"}
                  name: {type: string, example: "Banques"}
                  type: {type: string, example: asset}
      401: {description: unauthorized}
    """
    result = get_accounting_service().chart(user_id=ObjectId(get_jwt_identity()))
    return jsonify({"items": result}), 200


@bp.get("/balance-sheet")
@jwt_required()
def balance_sheet():
    """Balance sheet (bilan) as of a month end
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: month, type: string, required: false, example: "2026-12",
         description: "YYYY-MM; defaults to the current UTC month."}
    responses:
      200:
        description: >
          Actif / passif lines with the accounting identity check
          (actif == passif + capitaux + résultat, `balanced` is always true
          for a valid journal).
      401: {description: unauthorized}
      422: {description: validation_error (bad month)}
    """
    query = MonthQuery.model_validate(request.args.to_dict())
    from app.schemas.budgets import current_month

    month = query.month or current_month()
    result = get_accounting_service().balance_sheet(
        user_id=ObjectId(get_jwt_identity()), month=month, entity_id=_resolve_entity(query)
    )
    return jsonify(result), 200


@bp.get("/balance-sheet.xlsx")
@jwt_required()
def balance_sheet_xlsx():
    """The same balance sheet as an Excel workbook
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: month, type: string, required: false, example: "2026-12"}
    produces: [application/vnd.openxmlformats-officedocument.spreadsheetml.sheet]
    responses:
      200: {description: The workbook bytes (attachment; see Content-Disposition).}
      401: {description: unauthorized}
      422: {description: validation_error (bad month)}
    """
    query = MonthQuery.model_validate(request.args.to_dict())
    from app.schemas.budgets import current_month

    month = query.month or current_month()
    payload = get_accounting_service().balance_sheet_xlsx(
        user_id=ObjectId(get_jwt_identity()),
        month=month,
        request=request,
        entity_id=_resolve_entity(query),
    )
    response = Response(
        payload,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response.headers["Content-Disposition"] = f'attachment; filename="bilan-{month}.xlsx"'
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.get("/income-statement")
@jwt_required()
def income_statement():
    """Income statement (compte de résultat) for one year
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: year, type: integer, required: false, example: 2026,
         description: "YYYY; defaults to the current UTC year."}
    responses:
      200:
        description: Produits / charges per account with the net result.
      401: {description: unauthorized}
      422: {description: validation_error (bad year)}
    """
    year = _resolve_year()
    result = get_accounting_service().income_statement(
        user_id=ObjectId(get_jwt_identity()),
        year=year,
        entity_id=_resolve_entity(YearQuery.model_validate(request.args.to_dict())),
    )
    return jsonify(result), 200


@bp.get("/income-statement.xlsx")
@jwt_required()
def income_statement_xlsx():
    """The same income statement as an Excel workbook
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: year, type: integer, required: false, example: 2026}
    produces: [application/vnd.openxmlformats-officedocument.spreadsheetml.sheet]
    responses:
      200: {description: The workbook bytes (attachment; see Content-Disposition).}
      401: {description: unauthorized}
      422: {description: validation_error (bad year)}
    """
    year = _resolve_year()
    payload = get_accounting_service().income_statement_xlsx(
        user_id=ObjectId(get_jwt_identity()),
        year=year,
        request=request,
        entity_id=_resolve_entity(YearQuery.model_validate(request.args.to_dict())),
    )
    response = Response(
        payload,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response.headers["Content-Disposition"] = f'attachment; filename="resultat-{year}.xlsx"'
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.get("/vat")
@jwt_required()
def vat_summary():
    """Annual VAT summary with the quarterly declaration grid
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: year, type: integer, required: false, example: 2026}
    responses:
      200:
        description: >
          Per-rate bases and amounts (7/13/19 %) plus per-quarter
          collecte / déductible / à payer and annual totals.
      401: {description: unauthorized}
      422: {description: validation_error (bad year)}
    """
    year = _resolve_year()
    result = get_accounting_service().vat_summary(
        user_id=ObjectId(get_jwt_identity()),
        year=year,
        entity_id=_resolve_entity(YearQuery.model_validate(request.args.to_dict())),
    )
    return jsonify(result), 200


@bp.get("/vat.xlsx")
@jwt_required()
def vat_xlsx():
    """The same VAT summary as an Excel workbook
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: year, type: integer, required: false, example: 2026}
    produces: [application/vnd.openxmlformats-officedocument.spreadsheetml.sheet]
    responses:
      200: {description: The workbook bytes (attachment; see Content-Disposition).}
      401: {description: unauthorized}
      422: {description: validation_error (bad year)}
    """
    year = _resolve_year()
    payload = get_accounting_service().vat_xlsx(
        user_id=ObjectId(get_jwt_identity()),
        year=year,
        request=request,
        entity_id=_resolve_entity(YearQuery.model_validate(request.args.to_dict())),
    )
    response = Response(
        payload,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response.headers["Content-Disposition"] = f'attachment; filename="tva-{year}.xlsx"'
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.get("/trial-balance")
@jwt_required()
def trial_balance():
    """Trial balance (balance des comptes) as of a month end
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: month, type: string, required: false, example: "2026-12"}
      - {in: query, name: entity_id, type: string, required: false}
    responses:
      200:
        description: >
          Cumulative debit/credit per account up to the month end, with
          totals (equal for a balanced journal, `balanced` is true).
      401: {description: unauthorized}
      404: {description: entity_not_found}
      422: {description: validation_error}
    """
    query = MonthQuery.model_validate(request.args.to_dict())
    from app.schemas.budgets import current_month

    month = query.month or current_month()
    result = get_accounting_service().trial_balance(
        user_id=ObjectId(get_jwt_identity()), month=month, entity_id=_resolve_entity(query)
    )
    return jsonify(result), 200


@bp.get("/trial-balance.xlsx")
@jwt_required()
def trial_balance_xlsx():
    """The same trial balance as an Excel workbook
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: month, type: string, required: false, example: "2026-12"}
      - {in: query, name: entity_id, type: string, required: false}
    produces: [application/vnd.openxmlformats-officedocument.spreadsheetml.sheet]
    responses:
      200: {description: The workbook bytes (attachment; see Content-Disposition).}
      401: {description: unauthorized}
      404: {description: entity_not_found}
      422: {description: validation_error}
    """
    query = MonthQuery.model_validate(request.args.to_dict())
    from app.schemas.budgets import current_month

    month = query.month or current_month()
    payload = get_accounting_service().trial_balance_xlsx(
        user_id=ObjectId(get_jwt_identity()),
        month=month,
        request=request,
        entity_id=_resolve_entity(query),
    )
    response = Response(payload, mimetype=XLSX_MIME)
    response.headers["Content-Disposition"] = f'attachment; filename="balance-{month}.xlsx"'
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.get("/cash-flow")
@jwt_required()
def cash_flow():
    """Cash-flow report over the last N complete months + simple forecast
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: months, type: integer, required: false, example: 6,
         description: "1-12 complete months (default 6)."}
      - {in: query, name: entity_id, type: string, required: false}
    responses:
      200:
        description: >
          Monthly inflow/outflow/net on the class-5 treasury accounts, the
          opening and closing balances, and the forecast for the running
          month (arithmetic mean of the window's nets — method stated in
          the response).
      401: {description: unauthorized}
      404: {description: entity_not_found}
      422: {description: validation_error (months out of 1-12)}
    """
    query = CashFlowQuery.model_validate(request.args.to_dict())
    result = get_accounting_service().cash_flow(
        user_id=ObjectId(get_jwt_identity()),
        months=query.months,
        entity_id=_resolve_entity(query),
    )
    return jsonify(result), 200


@bp.get("/balance-sheet.pdf")
@jwt_required()
def balance_sheet_pdf():
    """The balance sheet as a printable French PDF (reportlab)
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: month, type: string, required: false, example: "2026-12"}
      - {in: query, name: entity_id, type: string, required: false}
    produces: [application/pdf]
    responses:
      200: {description: The PDF bytes (attachment; see Content-Disposition).}
      401: {description: unauthorized}
      422: {description: validation_error}
    """
    query = MonthQuery.model_validate(request.args.to_dict())
    from app.schemas.budgets import current_month

    month = query.month or current_month()
    payload = get_accounting_service().balance_sheet_pdf(
        user_id=ObjectId(get_jwt_identity()),
        month=month,
        request=request,
        entity_id=_resolve_entity(query),
    )
    response = Response(payload, mimetype="application/pdf")
    response.headers["Content-Disposition"] = f'attachment; filename="bilan-{month}.pdf"'
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.get("/income-statement.pdf")
@jwt_required()
def income_statement_pdf():
    """The income statement as a printable French PDF (reportlab)
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: year, type: integer, required: false, example: 2026}
      - {in: query, name: entity_id, type: string, required: false}
    produces: [application/pdf]
    responses:
      200: {description: The PDF bytes (attachment; see Content-Disposition).}
      401: {description: unauthorized}
      422: {description: validation_error}
    """
    year = _resolve_year()
    payload = get_accounting_service().income_statement_pdf(
        user_id=ObjectId(get_jwt_identity()),
        year=year,
        request=request,
        entity_id=_resolve_entity(YearQuery.model_validate(request.args.to_dict())),
    )
    response = Response(payload, mimetype="application/pdf")
    response.headers["Content-Disposition"] = f'attachment; filename="resultat-{year}.pdf"'
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.get("/vat.pdf")
@jwt_required()
def vat_pdf():
    """The annual VAT summary as a printable French PDF (reportlab)
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: year, type: integer, required: false, example: 2026}
      - {in: query, name: entity_id, type: string, required: false}
    produces: [application/pdf]
    responses:
      200: {description: The PDF bytes (attachment; see Content-Disposition).}
      401: {description: unauthorized}
      422: {description: validation_error}
    """
    year = _resolve_year()
    payload = get_accounting_service().vat_pdf(
        user_id=ObjectId(get_jwt_identity()),
        year=year,
        request=request,
        entity_id=_resolve_entity(YearQuery.model_validate(request.args.to_dict())),
    )
    response = Response(payload, mimetype="application/pdf")
    response.headers["Content-Disposition"] = f'attachment; filename="tva-{year}.pdf"'
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.get("/vat/rates")
@jwt_required()
def get_vat_rates():
    """The user's VAT rates (defaults to 7/13/19 when never configured)
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    responses:
      200:
        description: {"rates": [7, 13, 19]}
      401: {description: unauthorized}
    """
    result = get_accounting_service().get_vat_rates(user_id=ObjectId(get_jwt_identity()))
    return jsonify(result), 200


@bp.put("/vat/rates")
@jwt_required()
def update_vat_rates():
    """Replace the user's VAT rates (audited; applies to new entries)
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    consumes: [application/json]
    parameters:
      - in: body
        name: rates
        required: true
        schema:
          type: object
          properties:
            rates: {type: array, items: {type: integer}, example: [7, 13, 19]}
    responses:
      200: {description: The stored rates.}
      401: {description: unauthorized}
      422: {description: vat_rates_invalid (1-8 unique rates, each 1-100)}
    """
    payload = parse_json_body(VatRatesPayload)
    result = get_accounting_service().update_vat_rates(
        user_id=ObjectId(get_jwt_identity()), rates=payload.rates, request=request
    )
    return jsonify(result), 200


@bp.post("/generate-entries")
@jwt_required()
def generate_entries():
    """Create journal entries from transactions (explicit, idempotent)
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    consumes: [application/json]
    parameters:
      - in: body
        name: payload
        required: true
        schema:
          type: object
          properties:
            mapping:
              type: array
              description: User-confirmed category -> ledger account rules.
              items:
                type: object
                properties:
                  category_id: {type: string}
                  ledger_account_id: {type: string}
            account_mapping:
              type: array
              description: >
                Optional financial-account counterparts (default cash -> 531,
                bank/card/savings -> 532).
              items:
                type: object
                properties:
                  account_id: {type: string}
                  ledger_account_id: {type: string}
            date_from: {type: string, example: "2026-01-01T00:00:00Z"}
            date_to: {type: string, example: "2026-12-31T23:59:59Z"}
    responses:
      200:
        description: >
          {created, skipped_existing, skipped_unmapped, entry_ids} —
          re-running is idempotent (existing generated entries are skipped).
      401: {description: unauthorized}
      404: {description: category_not_found / ledger_account_not_found / account_not_found}
      422: {description: mapping_type_mismatch (kind != account type)}
    """
    payload = parse_json_body(GenerateEntriesPayload)
    result = get_accounting_service().generate_entries(
        user_id=ObjectId(get_jwt_identity()), payload=payload, request=request
    )
    return jsonify(result), 200
