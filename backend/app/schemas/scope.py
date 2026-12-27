"""Scope classification schemas (task 9).

The suggest endpoint takes the note being typed and returns ONE scope
suggestion (binary problem, unlike the ranked category suggestions). The
retrain and metrics endpoints return the versioned model metadata: data
counts plus the held-out metrics of the 80/20 stratified split (precision,
recall, F1 per class and the confusion matrix).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, field_validator

from app.constants import (
    SCOPE_MIN_SAMPLES_PER_CLASS,
    SCOPE_MIN_TRAINING_SAMPLES,
    SCOPE_TEST_SIZE,
)


class ScopeSuggestQuery(BaseModel):
    """Validated query parameters for GET /ml/scope/suggest."""

    note: str

    @field_validator("note")
    @classmethod
    def _valid_note(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 3:
            raise ValueError("note must contain at least 3 characters")
        if len(stripped) > 500:
            raise ValueError("note must not exceed 500 characters")
        return stripped


def scope_suggest_public(
    *,
    source: str,
    scope: str | None,
    confidence: float | None,
    labelled: int,
    minimum: tuple[int, int] = (SCOPE_MIN_TRAINING_SAMPLES, SCOPE_MIN_SAMPLES_PER_CLASS),
) -> dict[str, Any]:
    """Serialize one scope suggestion.

    ``source`` tells the client which stage answered: ``user_model`` (the
    personalised TF-IDF + LogisticRegression), ``cold_start`` (the shipped
    seed dataset plus the user's few labels) or ``rules`` (keyword fallback
    after a low-confidence model answer). ``scope`` is ``None`` when nothing
    was confident enough — the UI then shows no suggestion.
    """
    return {
        "source": source,
        "scope": scope,
        "confidence": round(confidence, 4) if confidence is not None else None,
        "labelled": labelled,
        "minimum_samples": minimum[0],
        "minimum_per_class": minimum[1],
    }


def scope_model_public(document: dict[str, Any]) -> dict[str, Any]:
    """Serialize one ``scope_models`` document (retrain result / metrics)."""
    return {
        "version": document["version"],
        "source": document["source"],
        "labelled": document["labelled"],
        "class_counts": document["class_counts"],
        "minimum_samples": SCOPE_MIN_TRAINING_SAMPLES,
        "minimum_per_class": SCOPE_MIN_SAMPLES_PER_CLASS,
        "metrics": document["metrics"],
        "test_size": SCOPE_TEST_SIZE,
        "created_at": document["created_at"],
    }
