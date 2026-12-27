"""Per-user scope classifier (task 9): TF-IDF over the note + LogisticRegression.

This is the only scikit-learn consumer of the codebase (the Sprint 8 category
categorizer stays dependency-free Naive Bayes): the optional transaction
``scope`` (personal / professional) is a binary text-classification problem,
which ``TfidfVectorizer`` + ``LogisticRegression`` handle well even on the
small per-user datasets of a personal-finance app.

Determinism: the vectorizer, the estimator seed and the stratified split seed
are all fixed, so the same labelled data always produces the same model and
the same metrics — a re-run of the training script reproduces its report.

Evaluation: ``train_and_evaluate`` first measures honest held-out metrics on
an 80/20 **stratified** split, then refits the returned pipeline on 100 % of
the samples for serving (the metrics describe the method, the served model
uses every label it has).

The rule-based fallback (:func:`rule_based_scope`) classifies unambiguous
French keywords when no model is confident enough — it never sees another
user's data any more than the model does.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from app.constants import (
    SCOPE_RANDOM_STATE,
    SCOPE_TEST_SIZE,
)
from app.ml.categorizer import tokenize

#: Class order used everywhere (confusion-matrix rows/columns, label lists).
SCOPE_CLASSES: tuple[str, ...] = ("personal", "professional")

#: Unambiguous personal keywords (single words are matched whole-token,
#: phrases as substrings of the lowercased note).
_PERSONAL_KEYWORDS: frozenset[str] = frozenset(
    {
        "courses",
        "supermarché",
        "supermarche",
        "carrefour",
        "monoprix",
        "aziza",
        "boulangerie",
        "pharmacie",
        "médicaments",
        "medicaments",
        "cinéma",
        "cinema",
        "restaurant",
        "café",
        "coiffeur",
        "famille",
        "pizza",
        "netflix",
        "cadeau",
        "vêtements",
        "vetements",
        "sport",
        "personnel",
        "loyer appartement",
        "salle de sport",
        "à domicile",
        "carte d'identité",
    }
)

#: Unambiguous professional keywords. Deliberately overlapping-free with the
#: personal set: "loyer" alone is ambiguous (maison vs bureau) and is not a
#: keyword; only the qualified phrases are.
_PROFESSIONAL_KEYWORDS: frozenset[str] = frozenset(
    {
        "client",
        "clients",
        "facture",
        "factures",
        "fournisseur",
        "fournisseurs",
        "fournitures",
        "bureau",
        "réunion",
        "reunion",
        "formation",
        "entreprise",
        "société",
        "societe",
        "sarl",
        "mission",
        "missions",
        "consulting",
        "honoraires",
        "comptable",
        "avocat",
        "professionnel",
        "professionnelle",
        "atelier",
        "conférence",
        "conference",
        "cartes de visite",
        "déplacement",
        "deplacement",
        "mission client",
        "loyer bureau",
        "assurance professionnelle",
    }
)


def build_scope_pipeline() -> Pipeline:
    """The per-user estimator: TF-IDF (unigrams + bigrams) -> LogisticRegression.

    ``class_weight="balanced"`` keeps a user who labels 18 personal and 5
    professional transactions from getting a model that never predicts
    "professional"; the fixed ``random_state`` keeps training deterministic.
    """
    return Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    lowercase=True,
                    strip_accents="unicode",  # "Réunion" and "reunion" are one token
                    ngram_range=(1, 2),
                    min_df=1,
                    sublinear_tf=True,
                ),
            ),
            (
                "clf",
                LogisticRegression(
                    max_iter=1000,
                    class_weight="balanced",
                    random_state=SCOPE_RANDOM_STATE,
                ),
            ),
        ]
    )


def class_counts(labels: Sequence[str]) -> dict[str, int]:
    """label -> document count, every SCOPE_CLASSES key always present."""
    counts = dict.fromkeys(SCOPE_CLASSES, 0)
    for label in labels:
        if label in counts:
            counts[label] += 1
    return counts


def train_and_evaluate(
    samples: Sequence[tuple[str, str]],
    *,
    test_size: float = SCOPE_TEST_SIZE,
    random_state: int = SCOPE_RANDOM_STATE,
) -> tuple[Pipeline, dict[str, Any]]:
    """Train on ``samples`` and measure honest held-out metrics.

    The 80/20 split is **stratified** (both scopes keep their share in train
    and test) and seeded, so the report is reproducible. Precision, recall and
    F1 are reported **per class**, with the raw confusion matrix (rows = true
    scope, columns = predicted scope, class order ``SCOPE_CLASSES``). The
    returned pipeline is refit on the full sample set afterwards for serving.

    Args:
        samples: ``(note, scope)`` pairs; needs both classes with at least 2
            members each (stratification requirement) — callers enforce the
            real minimums before calling.
        test_size: held-out fraction (default 0.2).
        random_state: split and estimator seed (default 42).

    Returns:
        ``(pipeline, metrics)`` where ``metrics`` is JSON-ready (no numpy
        types — every number is a Python float/int).
    """
    notes = [note for note, _ in samples]
    labels = [label for _, label in samples]

    train_notes, test_notes, train_labels, test_labels = train_test_split(
        notes,
        labels,
        test_size=test_size,
        stratify=labels,
        random_state=random_state,
    )

    evaluation = build_scope_pipeline()
    evaluation.fit(train_notes, train_labels)
    predicted = evaluation.predict(test_notes)

    precision, recall, f1, support = precision_recall_fscore_support(
        test_labels, predicted, labels=list(SCOPE_CLASSES), zero_division=0
    )
    metrics: dict[str, Any] = {
        "accuracy": round(float(accuracy_score(test_labels, predicted)), 4),
        "per_class": {
            label: {
                "precision": round(float(precision[index]), 4),
                "recall": round(float(recall[index]), 4),
                "f1": round(float(f1[index]), 4),
                "support": int(support[index]),
            }
            for index, label in enumerate(SCOPE_CLASSES)
        },
        "confusion_matrix": [
            [int(cell) for cell in row]
            for row in confusion_matrix(test_labels, predicted, labels=list(SCOPE_CLASSES))
        ],
        "train_size": len(train_labels),
        "test_size": len(test_labels),
        "split": {"test_size": test_size, "stratified": True, "random_state": random_state},
    }

    # Serving model: refit on every labelled sample.
    serving = build_scope_pipeline()
    serving.fit(notes, labels)
    return serving, metrics


def predict_scope(pipeline: Pipeline, note: str) -> tuple[str, float]:
    """Top ``(scope, confidence)`` for one note.

    Confidence is the LogisticRegression probability of the winning class
    (softmax over the two classes), in ``[0, 1]``.
    """
    probabilities = pipeline.predict_proba([note])[0]
    classes = [str(label) for label in pipeline.classes_]
    best = max(range(len(classes)), key=lambda index: probabilities[index])
    return classes[best], float(probabilities[best])


def rule_based_scope(note: str) -> str | None:
    """Keyword fallback: the scope whose unambiguous keywords dominate.

    Single keywords are matched as whole (accent-aware) tokens, phrases as
    substrings of the lowercased note. A tie or no keyword at all returns
    ``None`` — the rules never guess, they only recognise.
    """
    text = note.lower()
    tokens = set(tokenize(note))

    def hits(keywords: frozenset[str]) -> int:
        return sum(
            1
            for keyword in keywords
            if ((keyword in text) if " " in keyword else (keyword in tokens))
        )

    professional = hits(_PROFESSIONAL_KEYWORDS)
    personal = hits(_PERSONAL_KEYWORDS)
    if professional > personal:
        return "professional"
    if personal > professional:
        return "personal"
    return None
