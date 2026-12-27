"""Financial assistant schemas (Task 8).

The assistant answers a small set of **structured** questions — the client
picks a question ``type`` (and, for the period questions, a ``YYYY-MM``
month); there is no free text and no external LLM. Answers are French
sentences built from templates over the user's own computed analytics, and
every response carries the exact figures the sentence was built from.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, field_validator, model_validator

from app.schemas.budgets import _parse_month

#: Question types that accept (and default) a ``period`` month.
PERIOD_QUESTION_TYPES = ("total_by_category", "biggest_expense", "top_merchants")

#: Every accepted question type (the wire enum).
QUESTION_TYPES = (*PERIOD_QUESTION_TYPES, "budget_status", "month_over_month")

QuestionType = Literal[
    "total_by_category",
    "biggest_expense",
    "budget_status",
    "month_over_month",
    "top_merchants",
]


class AssistantAsk(BaseModel):
    """Payload for POST /assistant/ask.

    ``period`` ("YYYY-MM") is required-shaped but optional in practice for
    the three period questions (it defaults to the current UTC month) and
    **rejected** for ``budget_status`` / ``month_over_month``, which are
    always about the current month — a structured question has a fixed
    shape, and an ignored period would silently answer something else than
    what was asked.
    """

    type: QuestionType
    period: str | None = None

    @field_validator("period")
    @classmethod
    def _valid_period(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            _parse_month(value)
        except ValueError as exc:
            raise ValueError("period must use the YYYY-MM format") from exc
        return value

    @model_validator(mode="after")
    def _period_only_for_period_questions(self) -> AssistantAsk:
        if self.period is not None and self.type not in PERIOD_QUESTION_TYPES:
            raise ValueError(f"period is not accepted for the {self.type} question")
        return self


class AssistantAnswerPublic(BaseModel):
    """Wire format of one assistant answer.

    ``answer`` is the French sentence; ``figures`` carries every number the
    sentence was built from (amounts as TND strings with 3 decimals).
    """

    type: QuestionType
    period: str | None
    answer: str
    figures: dict[str, Any]


def assistant_answer_public(
    *, type_: str, period: str | None, answer: str, figures: dict[str, Any]
) -> dict[str, Any]:
    """Serialize one assistant answer."""
    return AssistantAnswerPublic(
        type=type_,  # type: ignore[arg-type]
        period=period,
        answer=answer,
        figures=figures,
    ).model_dump(mode="json")
