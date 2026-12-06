"""ML service: per-user smart categorization and auto-labeling.

The model is a multinomial Naive Bayes over the user's own transaction
notes (:mod:`app.ml.categorizer`), rebuilt on demand from the newest
``ML_MAX_TRAINING_SAMPLES`` labelled transactions. No cross-user data ever
mixes: two accounts with identical notes get independent models.

``suggest`` (Sprint 8) is read-only — it never mutates anything, so the
endpoint is cheap to call on every keystroke (debounced client-side).
``auto_label`` (Phase 4) is the mutating sibling: it applies the model to
the user's own uncategorized transactions, but only above a confidence
threshold, only to categories the user still owns, and only with an audit
entry per run. A ``dry_run`` flag previews the outcome without writing.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from flask import Request

from app.constants import (
    ML_AUTO_LABEL_MAX,
    ML_AUTO_LABEL_THRESHOLD,
    ML_MAX_TRAINING_SAMPLES,
    ML_MIN_TRAINING_SAMPLES,
    AuditAction,
)
from app.ml.categorizer import NaiveBayesClassifier
from app.repositories.categories import CategoriesRepository
from app.repositories.transactions import TransactionsRepository
from app.schemas.ml import MlSuggestQuery, auto_label_item, suggestion_public
from app.services.audit_service import AuditService


class MlService:
    """Business logic for category suggestions and auto-labeling."""

    def __init__(
        self,
        transactions: TransactionsRepository,
        categories: CategoriesRepository,
        audit: AuditService,
    ) -> None:
        self._transactions = transactions
        self._categories = categories
        self._audit = audit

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

    def auto_label(self, *, user_id: ObjectId, request: Request, dry_run: bool) -> dict[str, Any]:
        """Categorize the user's unlabeled transactions with their own model.

        One model per transaction type (mirroring ``suggest``'s optional type
        filter) so an expense note can never land in an income category. A
        candidate is labeled only when its type's model is trained, the top
        prediction reaches ``ML_AUTO_LABEL_THRESHOLD`` and the category is
        still owned and alive. Everything else is skipped, never guessed.

        Returns:
            ``{"trained", "candidates", "labeled", "skipped",
            "average_confidence", "items"}`` — counts plus the applied
            assignments (empty when nothing cleared the bar).
        """
        rows = self._transactions.training_samples(user_id, limit=ML_MAX_TRAINING_SAMPLES)
        candidates = self._transactions.unlabeled_for_user(user_id, limit=ML_AUTO_LABEL_MAX)

        models: dict[str, NaiveBayesClassifier | None] = {}
        for kind in ("income", "expense"):
            typed = [row for row in rows if row.get("type") == kind]
            if len(typed) < ML_MIN_TRAINING_SAMPLES:
                models[kind] = None
                continue
            model = NaiveBayesClassifier()
            model.train([(row["note"], str(row["category_id"])) for row in typed])
            models[kind] = model
        trained = any(model is not None for model in models.values())

        picked: list[tuple[dict[str, Any], str, float]] = []
        for candidate in candidates:
            candidate_model = models.get(candidate.get("type", "expense"))
            if candidate_model is None:
                continue
            ranked = candidate_model.predict(candidate.get("note") or "", limit=1)
            if not ranked:
                continue
            category_id, confidence = ranked[0]
            if confidence < ML_AUTO_LABEL_THRESHOLD:
                continue
            picked.append((candidate, category_id, confidence))

        # Hydrate once: only categories the user still owns and that are
        # still alive may be assigned (same rule as /ml/suggest).
        ids = [ObjectId(category_id) for _, category_id, _ in picked]
        categories = self._categories.find_by_ids_for_user(user_id, ids)

        items: list[dict[str, Any]] = []
        for candidate, category_id, confidence in picked:
            # find_by_ids_for_user keys its result by str(id).
            category = categories.get(category_id)
            if category is None:
                continue
            if not dry_run:
                self._transactions.update_fields(
                    candidate["_id"], user_id, {"category_id": category["_id"]}
                )
            items.append(auto_label_item(candidate, category, confidence))

        labeled = len(items)
        average = round(sum(item["confidence"] for item in items) / labeled, 4) if labeled else None
        result: dict[str, Any] = {
            "trained": trained,
            "candidates": len(candidates),
            "labeled": labeled,
            "skipped": len(candidates) - labeled,
            "average_confidence": average,
            "items": items,
        }

        if not dry_run:
            self._audit.log(
                AuditAction.ML_AUTO_LABEL,
                user_id=user_id,
                request=request,
                candidates=result["candidates"],
                labeled=labeled,
                skipped=result["skipped"],
                average_confidence=average,
            )
        return result
