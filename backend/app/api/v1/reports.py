"""Expense report endpoints (all under /api/v1/reports, JWT).

The JSON summary powers the mobile screen; the PDF is a printable French
document. Both reuse the statistics aggregations so the dashboard, budgets and
reports always agree on the spend of a month.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, Response, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.api.dependencies import get_report_service
from app.schemas.budgets import current_month
from app.schemas.receipts import ReportQuery

bp = Blueprint("reports", __name__, url_prefix="/reports")


@bp.get("/expenses")
@jwt_required()
def expense_report():
    """Monthly expense totals per category (JSON)
    ---
    tags: [Reports]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: month, type: string, required: false, example: "2026-12",
         description: "YYYY-MM; defaults to the current UTC month."}
    responses:
      200:
        description: >
          Totals per category, biggest spend first (uncategorized last), with
          transaction counts and shares of the monthly total.
        schema:
          type: object
          properties:
            month: {type: string, example: "2026-12"}
            month_title: {type: string, example: "décembre 2026"}
            currency: {type: string, example: TND}
            total: {type: string, example: "145.500"}
            count: {type: integer}
            categories:
              type: array
              items:
                type: object
                properties:
                  name: {type: string}
                  total: {type: string, example: "80.000"}
                  count: {type: integer}
                  share: {type: number, example: 0.55}
      401: {description: unauthorized}
      422: {description: validation_error (bad month)}
    """
    query = ReportQuery.model_validate(request.args.to_dict())
    month = query.month or current_month()
    result = get_report_service().expenses(user_id=ObjectId(get_jwt_identity()), month=month)
    return jsonify(result), 200


@bp.get("/expenses.pdf")
@jwt_required()
def expense_report_pdf():
    """The same report as a printable French PDF (reportlab)
    ---
    tags: [Reports]
    security: [{bearerAuth: []}]
    parameters:
      - {in: query, name: month, type: string, required: false, example: "2026-12",
         description: "YYYY-MM; defaults to the current UTC month."}
    produces: [application/pdf]
    responses:
      200:
        description: The PDF bytes (attachment; see Content-Disposition).
      401: {description: unauthorized}
      422: {description: validation_error (bad month)}
    """
    query = ReportQuery.model_validate(request.args.to_dict())
    month = query.month or current_month()
    pdf = get_report_service().expenses_pdf(
        user_id=ObjectId(get_jwt_identity()), month=month, request=request
    )
    response = Response(pdf, mimetype="application/pdf")
    response.headers["Content-Disposition"] = f'attachment; filename="rapport-depenses-{month}.pdf"'
    response.headers["Cache-Control"] = "private, no-store"
    return response
