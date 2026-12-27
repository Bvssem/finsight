"""Financial assistant endpoint (mounted under /api/v1/assistant, JWT required).

POST /ask answers one structured question with a French template sentence
built from the user's own analytics — no free text, no external LLM — and
always returns the figures the sentence was built from.
"""

from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.api.dependencies import get_assistant_service
from app.core.http import parse_json_body
from app.schemas.assistant import AssistantAsk

bp = Blueprint("assistant", __name__, url_prefix="/assistant")


@bp.post("/ask")
@jwt_required()
def ask():
    """Answer one structured question about the user's own money
    ---
    tags: [Assistant]
    security: [{bearerAuth: []}]
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [type]
            properties:
              type:
                type: string
                enum: [total_by_category, biggest_expense, budget_status,
                       month_over_month, top_merchants]
              period:
                type: string
                example: "2026-12"
                description: >
                  "YYYY-MM" month of the question. Optional for
                  total_by_category / biggest_expense / top_merchants
                  (defaults to the current month); rejected (422) for
                  budget_status and month_over_month, which always speak
                  about the current month.
    responses:
      200:
        description: >
          A French answer plus the exact figures used. Merchants are
          approximated by normalized transaction notes (no merchant field).
        schema:
          type: object
          properties:
            type: {type: string}
            period: {type: string, nullable: true}
            answer: {type: string}
            figures: {type: object}
      400: {description: bad_json}
      401: {description: unauthorized}
      422:
        description: >
          validation_error — unknown question type, malformed period, or a
          period sent for a current-month-only question.
    """
    question = parse_json_body(AssistantAsk)
    result = get_assistant_service().ask(user_id=ObjectId(get_jwt_identity()), question=question)
    return jsonify(result), 200
