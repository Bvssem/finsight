"""Robust anomaly detection over expense amounts (Phase 4).

Design constraints (same spirit as :mod:`app.ml.categorizer`):

* **No dependencies** — only :mod:`statistics` from the standard library.
* **Robust statistics** — median and MAD (median absolute deviation) instead
  of mean/stddev: one fat grocery run must not poison the baseline that
  judges the next one. The score is the classic modified z-score
  ``0.6745 * (x - median) / MAD`` (Iglewicz & Hoaglin), which is ~standard
  normal when the sample is symmetric.
* **Causal per-transaction baselines** — each expense is scored against the
  history of the *same category* that came strictly *before* it, so the
  detector never learns from the future and stays explainable ("x is 4.1
  robust sigmas above your median for Alimentation").
* **Honest guards** — fewer than ``min_samples`` priors means *no verdict*
  (not "normal"). A zero MAD is scored against a floor of 5 % of the
  median instead of a raw sentinel: with a perfectly constant baseline
  (a subscription), any real jump still flags, but a 1-unit drift after a
  one-off outlier no longer does — the outlier contaminates the median
  absolute deviations to exactly zero, and an "infinite" score for every
  later non-identical amount would be noise, not insight.

The module is intentionally generic over ``Decimal``-friendly inputs; the
FinSight wiring (fetching, per-user isolation, serialization) lives in
:class:`app.services.insights_service.InsightsService`.
"""

from __future__ import annotations

from decimal import Decimal
from statistics import median
from typing import Any

from app.constants import (
    ML_ANOMALY_MIN_SAMPLES,
    ML_ANOMALY_Z_THRESHOLD,
)

#: 0.6745 = 0.75-th quantile of the standard normal: scales MAD so the
#: modified z-score is comparable across symmetric distributions.
MAD_SCALE = Decimal("0.6745")

#: Floor (relative to the median) replacing a zero MAD, so a constant
#: baseline stays scoreable without sending every later amount to 99.
MAD_FLOOR_RATIO = Decimal("0.05")

#: Anomaly record as consumed by the serializer (Decimal amounts, not strings).
Anomaly = dict[str, Any]


def modified_z_score(amount: Decimal, values: list[Decimal]) -> Decimal | None:
    """Robust z-score of ``amount`` against ``values`` (median/MAD).

    Returns:
        ``None`` when no verdict is possible (no priors, amount equal to
        the median with a zero MAD, or a degenerate all-zero baseline).
        A finite score otherwise — a zero MAD is floored at 5 % of the
        median so constant baselines stay scoreable (a subscription price
        jump still flags) without "infinite" scores for tiny drifts.
    """
    if not values:
        return None
    center = median(values)
    deviations = [abs(value - center) for value in values]
    mad = median(deviations)
    difference = amount - center
    if mad == 0:
        if difference == 0 or center <= 0:
            return None
        mad = center * MAD_FLOOR_RATIO
    return abs(MAD_SCALE * difference / mad)


def detect_anomalies(
    transactions: list[dict[str, Any]],
    *,
    min_samples: int = ML_ANOMALY_MIN_SAMPLES,
    z_threshold: Decimal | float = ML_ANOMALY_Z_THRESHOLD,
) -> list[Anomaly]:
    """Flag expenses whose amount is an outlier for their own category.

    Args:
        transactions: The user's expenses, **oldest first**, each with at
            least ``_id``, ``amount`` (Decimal), ``date`` (datetime) and
            ``category_id`` (str; ``None`` allowed — uncategorized expenses
            share one fallback bucket).
        min_samples: Prior same-category expenses required before scoring.
        z_threshold: Absolute modified z-score above which an expense is
            reported.

    Returns:
        Anomalies newest-first (input order reversed), each carrying the
        transaction id, category id, the amount, the category median, the
        sample size the verdict is based on, the z-score and a severity
        (``"high"`` >= 2x threshold, ``"medium"`` otherwise).
    """
    threshold = Decimal(str(z_threshold))
    history: dict[str | None, list[Decimal]] = {}
    anomalies: list[Anomaly] = []

    for transaction in transactions:
        category_id = transaction.get("category_id")
        amount: Decimal = transaction["amount"]
        priors = history.get(category_id, [])

        if len(priors) >= min_samples:
            score = modified_z_score(amount, priors)
            if score is not None and score >= threshold:
                anomalies.append(
                    {
                        "transaction_id": transaction["_id"],
                        "category_id": category_id,
                        "note": transaction.get("note"),
                        "date": transaction["date"],
                        "amount": amount,
                        "median": median(priors),
                        "sample_size": len(priors),
                        "z_score": score,
                        "severity": "high" if score >= threshold * 2 else "medium",
                    }
                )

        history.setdefault(category_id, []).append(amount)

    anomalies.reverse()
    return anomalies
