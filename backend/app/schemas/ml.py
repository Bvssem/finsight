"""ML smart categorization schemas (Sprint 8).

The suggestion endpoint takes a free-text note (what the user is typing in
the mobile form) and returns the categories the per-user Naive Bayes model
considers most likely, with a softmax confidence in ``[0, 1]``.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.constants import ML_MAX_SUGGESTIONS


class MlSuggestQuery(BaseModel):
    """Validated query parameters for GET /ml/suggest."""

    note: str
    type: Literal["income", "expense"] | None = None
    limit: int = Field(default=ML_MAX_SUGGESTIONS, ge=1, le=ML_MAX_SUGGESTIONS)

    @field_validator("note")
    @classmethod
    def _valid_note(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 3:
            raise ValueError("note must contain at least 3 characters")
        if len(stripped) > 500:
            raise ValueError("note must not exceed 500 characters")
        return stripped


class SuggestionPublic(BaseModel):
    """One suggested category with its confidence."""

    category_id: str
    name: str
    color: str
    kind: str
    confidence: float


def suggestion_public(category: dict[str, Any], confidence: float) -> dict[str, Any]:
    """Serialize one suggestion from a category document."""
    return SuggestionPublic(
        category_id=str(category["_id"]),
        name=category["name"],
        color=category["color"],
        kind=category["kind"],
        confidence=round(confidence, 4),
    ).model_dump(mode="json")
