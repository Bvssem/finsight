"""Accounting endpoints (all under /api/v1/accounting, JWT, Sprint 7).

The chart of accounts is read-only (seeded at registration). Statements
(balance sheet, income statement, VAT, trial balance, cash flow) are
recomputed from the immutable journal on every request; the .xlsx and .pdf
variants export the same numbers as Excel workbooks and printable PDFs
(both audited). Phase 6 adds the user's configurable VAT rates; Phase 7
adds the cash-flow report (net flows of the treasury accounts over the
last 6 complete months plus a mean-based forecast for the current month).
"""

from __future__ import annotations

from datetime import UTC, datetime

from bson import ObjectId
from flask import Blueprint, Response, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.api.dependencies import get_accounting_service
from app.core.http import parse_json_body
from app.schemas.accounting import MonthQuery, VatRatesPayload, YearQuery

bp = Blueprint("accounting", __name__, url_prefix="/accounting")


def _current_year() -> int:
    return datetime.now(UTC).year


def _resolve_year() -> int:
    query = YearQuery.model_validate(request.args.to_dict())
    if query.year is not None:
        return query.year
    return _current_year()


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
        user_id=ObjectId(get_jwt_identity()), month=month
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
        user_id=ObjectId(get_jwt_identity()), month=month, request=request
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
        user_id=ObjectId(get_jwt_identity()), year=year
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
        user_id=ObjectId(get_jwt_identity()), year=year, request=request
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
          Per-rate bases and amounts (the user's configurable rates;
          default 7/13/19 %) plus per-quarter collecte / déductible /
          à payer and annual totals.
      401: {description: unauthorized}
      422: {description: validation_error (bad year)}
    """
    year = _resolve_year()
    result = get_accounting_service().vat_summary(user_id=ObjectId(get_jwt_identity()), year=year)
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
        user_id=ObjectId(get_jwt_identity()), year=year, request=request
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
    """Balance générale as of a month end (every chart account)
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: month, type: string, required: false, example: "2026-12",
         description: "YYYY-MM; defaults to the current UTC month."}
    responses:
      200:
        description: >
            All chart accounts in code order (zero rows included) with debit
            and credit sums; ``balanced`` is the debit == credit check.
      401: {description: unauthorized}
      422: {description: validation_error (bad month)}
    """
    query = MonthQuery.model_validate(request.args.to_dict())
    from app.schemas.budgets import current_month

    month = query.month or current_month()
    result = get_accounting_service().trial_balance(
        user_id=ObjectId(get_jwt_identity()), month=month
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
    produces: [application/vnd.openxmlformats-officedocument.spreadsheetml.sheet]
    responses:
      200: {description: The workbook bytes (attachment; see Content-Disposition).}
      401: {description: unauthorized}
      422: {description: validation_error (bad month)}
    """
    query = MonthQuery.model_validate(request.args.to_dict())
    from app.schemas.budgets import current_month

    month = query.month or current_month()
    payload = get_accounting_service().trial_balance_xlsx(
        user_id=ObjectId(get_jwt_identity()), month=month, request=request
    )
    response = Response(
        payload,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response.headers["Content-Disposition"] = f'attachment; filename="balance-{month}.xlsx"'
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.get("/cash-flow")
@jwt_required()
def cash_flow():
    """Cash-flow report (trésorerie) over the last 6 complete months
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: month, type: string, required: false, example: "2026-12",
         description: >
           YYYY-MM reference month (the forecast target); defaults to the
           current UTC month. The window is the six complete months before it.}
    responses:
      200:
        description: >
            Monthly net flows of the cash/bank (class 5) accounts with
            opening/closing balances, plus the forecast for the reference
            month (arithmetic mean of the six net flows — the method is
            returned in ``forecast.method`` and labelled in French).
      401: {description: unauthorized}
      422: {description: validation_error (bad month)}
    """
    query = MonthQuery.model_validate(request.args.to_dict())
    from app.schemas.budgets import current_month

    month = query.month or current_month()
    result = get_accounting_service().cash_flow(user_id=ObjectId(get_jwt_identity()), month=month)
    return jsonify(result), 200


@bp.get("/cash-flow.xlsx")
@jwt_required()
def cash_flow_xlsx():
    """The same cash-flow report as an Excel workbook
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
    payload = get_accounting_service().cash_flow_xlsx(
        user_id=ObjectId(get_jwt_identity()), month=month, request=request
    )
    response = Response(
        payload,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response.headers["Content-Disposition"] = f'attachment; filename="tresorerie-{month}.xlsx"'
    response.headers["Cache-Control"] = "private, no-store"
    return response


def _pdf_response(payload: bytes, filename: str) -> Response:
    response = Response(payload, mimetype="application/pdf")
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.get("/balance-sheet.pdf")
@jwt_required()
def balance_sheet_pdf():
    """The same balance sheet as a printable PDF (reportlab)
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: month, type: string, required: false, example: "2026-12"}
    produces: [application/pdf]
    responses:
      200: {description: The PDF bytes (attachment; see Content-Disposition).}
      401: {description: unauthorized}
      422: {description: validation_error (bad month)}
    """
    query = MonthQuery.model_validate(request.args.to_dict())
    from app.schemas.budgets import current_month

    month = query.month or current_month()
    payload = get_accounting_service().balance_sheet_pdf(
        user_id=ObjectId(get_jwt_identity()), month=month, request=request
    )
    return _pdf_response(payload, f"bilan-{month}.pdf")


@bp.get("/income-statement.pdf")
@jwt_required()
def income_statement_pdf():
    """The same income statement as a printable PDF (reportlab)
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: year, type: integer, required: false, example: 2026}
    produces: [application/pdf]
    responses:
      200: {description: The PDF bytes (attachment; see Content-Disposition).}
      401: {description: unauthorized}
      422: {description: validation_error (bad year)}
    """
    year = _resolve_year()
    payload = get_accounting_service().income_statement_pdf(
        user_id=ObjectId(get_jwt_identity()), year=year, request=request
    )
    return _pdf_response(payload, f"resultat-{year}.pdf")


@bp.get("/vat.pdf")
@jwt_required()
def vat_pdf():
    """The same VAT summary as a printable PDF (reportlab)
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: year, type: integer, required: false, example: 2026}
    produces: [application/pdf]
    responses:
      200: {description: The PDF bytes (attachment; see Content-Disposition).}
      401: {description: unauthorized}
      422: {description: validation_error (bad year)}
    """
    year = _resolve_year()
    payload = get_accounting_service().vat_pdf(
        user_id=ObjectId(get_jwt_identity()), year=year, request=request
    )
    return _pdf_response(payload, f"tva-{year}.pdf")


@bp.get("/cash-flow.pdf")
@jwt_required()
def cash_flow_pdf():
    """The same cash-flow report as a printable PDF (reportlab)
    ---
    tags: [Accounting]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: month, type: string, required: false, example: "2026-12"}
    produces: [application/pdf]
    responses:
      200: {description: The PDF bytes (attachment; see Content-Disposition).}
      401: {description: unauthorized}
      422: {description: validation_error (bad month)}
    """
    query = MonthQuery.model_validate(request.args.to_dict())
    from app.schemas.budgets import current_month

    month = query.month or current_month()
    payload = get_accounting_service().cash_flow_pdf(
        user_id=ObjectId(get_jwt_identity()), month=month, request=request
    )
    return _pdf_response(payload, f"tresorerie-{month}.pdf")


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
