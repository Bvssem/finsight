"""Scope classification service (task 9).

Per-user personal/professional classification of transaction notes with
scikit-learn (TF-IDF + LogisticRegression). No cross-user data ever mixes:
the training set of user A is read from user A's transactions only, and the
``scope_models`` metadata is stored and queried per user.

Decision cascade of :meth:`suggest`:

1. **user_model** — the user owns at least ``SCOPE_MIN_TRAINING_SAMPLES``
   labelled transactions (``SCOPE_MIN_SAMPLES_PER_CLASS`` per class, i.e.
   10 total with 5+5 — the minimum for a meaningful 80/20 stratified split);
   the model is trained on the spot from their newest labelled rows.
2. **cold_start** — below that minimum, the model is trained on the shipped
   seed dataset (:mod:`app.ml.scope_seed`) plus the user's own labelled rows
   (when they exist; their notes never leave their model).
3. **rules** — when the model's winning probability stays below
   ``SCOPE_SUGGEST_MIN_CONFIDENCE``, the keyword fallback answers for
   unambiguous French notes; otherwise no suggestion at all.

:meth:`retrain` is the explicit (audited) path: it trains the same cascade,
measures precision/recall/F1 per class and the confusion matrix on a seeded
80/20 stratified split, and stores the result as the next **version** of the
user's model metadata. Corrections (a user fixing a transaction's scope) are
ordinary transaction updates: the next suggest/retrain reads the newest
labels, so every correction feeds the next model.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from flask import Request

from app.constants import (
    SCOPE_MAX_TRAINING_SAMPLES,
    SCOPE_MIN_SAMPLES_PER_CLASS,
    SCOPE_MIN_TRAINING_SAMPLES,
    SCOPE_RULE_CONFIDENCE,
    SCOPE_SUGGEST_MIN_CONFIDENCE,
    AuditAction,
)
from app.core.tokens import utcnow
from app.ml.scope_classifier import (
    SCOPE_CLASSES,
    class_counts,
    predict_scope,
    rule_based_scope,
    train_and_evaluate,
)
from app.ml.scope_seed import COLD_START_SAMPLES
from app.repositories.scope_models import ScopeModelsRepository
from app.repositories.transactions import TransactionsRepository
from app.schemas.scope import ScopeSuggestQuery, scope_model_public, scope_suggest_public
from app.services.audit_service import AuditService


class ScopeService:
    """Business logic for scope suggestions, retraining and metrics."""

    def __init__(
        self,
        transactions: TransactionsRepository,
        scope_models: ScopeModelsRepository,
        audit: AuditService,
    ) -> None:
        self._transactions = transactions
        self._scope_models = scope_models
        self._audit = audit

    # ---------------------------------------------------------------- suggest

    def suggest(self, *, user_id: ObjectId, query: ScopeSuggestQuery) -> dict[str, Any]:
        """Suggest the scope (personal/professional) of the note being typed.

        Read-only: the model is trained in-memory from the user's own data
        (plus the shipped cold-start seed when their history is too small),
        never persisted by this path, and never another user's data.
        """
        rows = self._transactions.scope_training_samples(user_id, limit=SCOPE_MAX_TRAINING_SAMPLES)
        samples = [(row["note"], row["scope"]) for row in rows]
        counts = class_counts([label for _, label in samples])

        if len(samples) >= SCOPE_MIN_TRAINING_SAMPLES and all(
            counts[label] >= SCOPE_MIN_SAMPLES_PER_CLASS for label in SCOPE_CLASSES
        ):
            source, training_set = "user_model", samples
        else:
            source, training_set = "cold_start", list(COLD_START_SAMPLES) + samples

        pipeline, _ = train_and_evaluate(training_set)
        scope, confidence = predict_scope(pipeline, query.note)

        if confidence >= SCOPE_SUGGEST_MIN_CONFIDENCE:
            return scope_suggest_public(
                source=source,
                scope=scope,
                confidence=confidence,
                labelled=len(samples),
            )

        # Low model confidence: the keyword rules get the last word for
        # unambiguous notes, otherwise no suggestion at all.
        ruled = rule_based_scope(query.note)
        if ruled is not None:
            return scope_suggest_public(
                source="rules",
                scope=ruled,
                confidence=SCOPE_RULE_CONFIDENCE,
                labelled=len(samples),
            )
        return scope_suggest_public(
            source=source, scope=None, confidence=confidence, labelled=len(samples)
        )

    # ---------------------------------------------------------------- retrain

    def retrain(self, *, user_id: ObjectId, request: Request | None) -> dict[str, Any]:
        """Train the user's model, store the next version, return the metrics.

        The personalised model is trained when the minimum is met
        (10 labelled transactions, 5 per scope); below it the cold-start
        dataset carries the model and the stored ``source`` says so. Metrics
        come from a seeded 80/20 stratified split of the actual training set.
        """
        rows = self._transactions.scope_training_samples(user_id, limit=SCOPE_MAX_TRAINING_SAMPLES)
        samples = [(row["note"], row["scope"]) for row in rows]
        counts = class_counts([label for _, label in samples])

        if len(samples) >= SCOPE_MIN_TRAINING_SAMPLES and all(
            counts[label] >= SCOPE_MIN_SAMPLES_PER_CLASS for label in SCOPE_CLASSES
        ):
            source, training_set = "user", samples
        else:
            source, training_set = "cold_start", list(COLD_START_SAMPLES) + samples

        _, metrics = train_and_evaluate(training_set)

        previous = self._scope_models.latest_for_user(user_id)
        version = (previous["version"] + 1) if previous else 1
        document = {
            "user_id": user_id,
            "version": version,
            "source": source,
            "labelled": len(samples),
            "class_counts": counts,
            "metrics": metrics,
            "estimator": "tfidf+logistic_regression",
            "created_at": utcnow(),
        }
        self._scope_models.insert(document)
        self._audit.log(
            AuditAction.ML_SCOPE_RETRAIN,
            user_id=user_id,
            request=request,
            version=version,
            source=source,
            labelled=len(samples),
            accuracy=metrics["accuracy"],
        )
        return scope_model_public(document)

    # ---------------------------------------------------------------- metrics

    def metrics(self, *, user_id: ObjectId) -> dict[str, Any]:
        """The active (latest) model version and its held-out metrics.

        ``trained: false`` (HTTP 200) means the user never retrained — the
        suggest flow still works through the cold-start cascade.
        """
        document = self._scope_models.latest_for_user(user_id)
        if document is None:
            return {
                "trained": False,
                "version": None,
                "source": None,
                "labelled": 0,
                "class_counts": dict.fromkeys(SCOPE_CLASSES, 0),
                "minimum_samples": SCOPE_MIN_TRAINING_SAMPLES,
                "minimum_per_class": SCOPE_MIN_SAMPLES_PER_CLASS,
            }
        return {"trained": True, **scope_model_public(document)}
