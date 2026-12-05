"""Multinomial Naive Bayes text classifier (log-space, Laplace smoothing).

Design constraints:

* **No dependencies** — plain Python 3.12, fully typed, deterministic.
* **Log-space scoring** — ``log P(class) + sum(log P(token|class))`` avoids
  the float underflow of naive probability products.
* **Laplace smoothing** (alpha = 1) — a note containing an unseen token
  still scores every class instead of zeroing out.
* **Bounded input** — at most ``MAX_TOKENS`` tokens per text, tokens of at
  least 2 characters, so a pathological note cannot blow up training.

The classifier is intentionally generic (text -> class); the FinSight
mapping is "transaction note -> category id" and lives in
:class:`app.services.ml_service.MlService`.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence

from app.constants import ML_MIN_SAMPLES_PER_CLASS

#: Unicode word characters (letters, incl. French accents) or digit runs.
_TOKEN_RE = re.compile(r"[^\W\d_]+|\d+", re.UNICODE)

#: Tokens shorter than this are dropped (noise like "a", "le", "1").
MIN_TOKEN_LENGTH = 2

#: Hard cap on tokens per text (training AND scoring).
MAX_TOKENS = 60

#: Laplace smoothing factor for unseen tokens.
ALPHA = 1.0

#: Token -> (class -> count); class -> document count; class -> token total.
Sample = tuple[str, str]


def tokenize(text: str) -> list[str]:
    """Lowercase a text into bounded word tokens (accent-aware, French-safe).

    >>> tokenize("Carrefour Market - courses 12/03")
    ['carrefour', 'market', 'courses', '12', '03']
    """
    return [
        token
        for token in (match.group(0).lower() for match in _TOKEN_RE.finditer(text))
        if len(token) >= MIN_TOKEN_LENGTH
    ][:MAX_TOKENS]


class NaiveBayesClassifier:
    """A trained multinomial Naive Bayes model over tokenized text."""

    def __init__(self) -> None:
        self._class_docs: dict[str, int] = {}
        self._class_tokens: dict[str, int] = {}
        self._token_counts: dict[str, dict[str, int]] = {}
        self._vocabulary: set[str] = set()
        self._total_docs = 0

    @property
    def total_docs(self) -> int:
        """Number of training documents consumed so far."""
        return self._total_docs

    def train(self, samples: Iterable[Sample]) -> None:
        """Consume labelled ``(text, class)`` pairs.

        Classes with fewer than ``ML_MIN_SAMPLES_PER_CLASS`` documents are
        skipped: a single example is not evidence, and the mobile app would
        get a noisy suggestion from it.
        """
        counts: dict[str, int] = {}
        working: list[tuple[list[str], str]] = []
        for text, label in samples:
            tokens = tokenize(text)
            if not tokens:
                continue
            working.append((tokens, label))
            counts[label] = counts.get(label, 0) + 1

        for tokens, label in working:
            if counts[label] < ML_MIN_SAMPLES_PER_CLASS:
                continue
            self._class_docs[label] = self._class_docs.get(label, 0) + 1
            self._class_tokens[label] = self._class_tokens.get(label, 0) + len(tokens)
            class_counts = self._token_counts.setdefault(label, {})
            for token in tokens:
                class_counts[token] = class_counts.get(token, 0) + 1
                self._vocabulary.add(token)
            self._total_docs += 1

    def predict(self, text: str, *, limit: int) -> list[tuple[str, float]]:
        """Score ``text`` and return the best ``(class, confidence)`` pairs.

        Confidence is the softmax of the log-scores: the probability mass
        the model assigns to each class for this text, in ``[0, 1]``, with
        the winner first. Ties break alphabetically for determinism.

        Args:
            text: the raw note (tokenized here).
            limit: maximum number of classes returned (<= number of classes).

        Returns:
            A possibly empty list — empty when the model has no usable
            class, or the text has no token.
        """
        if not self._class_docs or limit <= 0:
            return []

        tokens = tokenize(text)
        if not tokens:
            return []

        vocabulary_size = len(self._vocabulary)
        log_scores: dict[str, float] = {}
        for label, doc_count in self._class_docs.items():
            prior = math.log(doc_count) - math.log(self._total_docs)
            token_total = self._class_tokens[label]
            denominator = math.log(token_total + ALPHA * vocabulary_size)
            class_counts = self._token_counts[label]
            log_likelihood = 0.0
            for token in tokens:
                count = class_counts.get(token, 0)
                log_likelihood += math.log(count + ALPHA) - denominator
            log_scores[label] = prior + log_likelihood

        # Softmax over log-scores (numerically stable: subtract the max).
        peak = max(log_scores.values())
        weights = {label: math.exp(score - peak) for label, score in log_scores.items()}
        total = sum(weights.values()) or 1.0
        ranked = sorted(
            ((label, weight / total) for label, weight in weights.items()),
            key=lambda pair: (-pair[1], pair[0]),
        )
        return ranked[:limit]


def suggest_from_samples(
    samples: Sequence[Sample], text: str, *, limit: int
) -> list[tuple[str, float]]:
    """One-shot helper: train on ``samples`` and score ``text``."""
    classifier = NaiveBayesClassifier()
    classifier.train(samples)
    return classifier.predict(text, limit=limit)
