"""ML service: per-user smart categorization (Sprint 8).

The model is a multinomial Naive Bayes over the user's own transaction
notes (:mod:`app.ml.categorizer`), rebuilt on demand from the newest
``ML_MAX_TRAINING_SAMPLES`` labelled transactions. No cross-user data ever
mixes: two accounts with identical notes get independent models.

Read-only by design — suggestions never mutate anything, so the endpoint
is cheap to call on every keystroke (debounced client-side).
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId

from app.constants import ML_MAX_TRAINING_SAMPLES, ML_MIN_TRAINING_SAMPLES
from app.ml.categorizer import NaiveBayesClassifier
from app.repositories.categories import CategoriesRepository
from app.repositories.transactions import TransactionsRepository
from app.schemas.ml import MlSuggestQuery, suggestion_public


class MlService:
    """Business logic for category suggestions."""

    def __init__(
        self,
        transactions: TransactionsRepository,
        categories: CategoriesRepository,
    ) -> None:
        self._transactions = transactions
        self._categories = categories

    def suggest(self, *, user_id: ObjectId, query: MlSuggestQuery) -> dict[str, Any]:
        """Suggest categories for a note being typed.

        Returns:
            ``{"trained": bool, "samples": int, "items": [...]}`` — with
            ``trained: false`` and no items when the user's history is too
            small (the UI then simply hides the suggestion chip).
        """
        rows = self._transactions.training_samples(user_id, limit=ML_MAX_TRAINING_SAMPLES)
        if query.type is not None:
            rows = [row for row in rows if row.get("type") == query.type]

        if len(rows) < ML_MIN_TRAINING_SAMPLES:
            return {"trained": False, "samples": len(rows), "items": []}

        samples = [(row["note"], str(row["category_id"])) for row in rows]
        model = NaiveBayesClassifier()
        model.train(samples)

        ranked = model.predict(query.note, limit=query.limit)
        if not ranked:
            return {"trained": True, "samples": len(rows), "items": []}

        # Hydrate the surviving categories (owned + alive only); a deleted
        # category must never be suggested back to the user.
        ids = [ObjectId(category_id) for category_id, _ in ranked]
        categories = self._categories.find_by_ids_for_user(user_id, ids)

        items: list[dict[str, Any]] = []
        for category_id, confidence in ranked:
            category = categories.get(category_id)
            if category is None:
                continue
            items.append(suggestion_public(category, confidence))
            if len(items) >= query.limit:
                break
        return {"trained": True, "samples": len(rows), "items": items}
