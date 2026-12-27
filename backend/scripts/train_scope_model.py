#!/usr/bin/env python
"""Scope model training script (task 9).

Trains the per-user scope classifier (TF-IDF + LogisticRegression — see
:mod:`app.ml.scope_classifier`) and prints a REAL metrics report: precision,
recall and F1 per class, the confusion matrix and the accuracy, measured on
the seeded 80/20 stratified split.

Two modes:

* default (seeded, offline): trains on a deterministic synthetic dataset
  derived from the shipped cold-start seed, so anyone can reproduce the
  report without a database — the RNG seed is fixed, every run prints the
  same numbers;
* ``--user EMAIL`` (live): retrains one real user's model from their
  scope-labelled transactions (MongoDB, ``MONGO_URI``/``MONGO_DB_NAME``
  environment variables), stores the next versioned model metadata and
  prints that model's report. Never touches another user's data.

Usage (from ``backend/``):

    .venv/bin/python scripts/train_scope_model.py
    .venv/bin/python scripts/train_scope_model.py --user claire@example.tn
"""

from __future__ import annotations

import argparse
import os
import random
import sys
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.constants import SCOPE_RANDOM_STATE
from app.ml.scope_classifier import SCOPE_CLASSES, train_and_evaluate
from app.ml.scope_seed import COLD_START_SAMPLES

#: Fixed RNG seed of the synthetic seeded dataset (reproducible report).
SEED_DATASET_RANDOM_STATE = 20261222

#: Deterministic variations applied to the seed notes to grow the dataset.
_PERSONAL_CONTEXTS = ("semaine", "du mois", "avec la famille", "à la maison", "courses")
_PROFESSIONAL_CONTEXTS = ("client", "mission", "equipe", "societe", "facture")

_PATTERNS: tuple[tuple[str, str], ...] = (
    ("Courses {ctx}", "personal"),
    ("Supermarche {ctx}", "personal"),
    ("Pharmacie {ctx}", "personal"),
    ("Restaurant {ctx}", "personal"),
    ("Facture {ctx}", "professional"),
    ("Fournitures {ctx}", "professional"),
    ("Reunion {ctx}", "professional"),
    ("Formation {ctx}", "professional"),
)


def build_seeded_dataset() -> list[tuple[str, str]]:
    """Deterministic synthetic dataset around the cold-start seed.

    Every run produces the exact same list (``random.Random`` seeded): the
    cold-start seed examples plus variations grown from fixed patterns.
    """
    rng = random.Random(SEED_DATASET_RANDOM_STATE)
    dataset: list[tuple[str, str]] = list(COLD_START_SAMPLES)
    for pattern, scope in _PATTERNS:
        contexts = _PERSONAL_CONTEXTS if scope == "personal" else _PROFESSIONAL_CONTEXTS
        for _ in contexts:
            dataset.append((pattern.format(ctx=rng.choice(contexts)), scope))
    rng.shuffle(dataset)
    return dataset


def print_report(dataset: list[tuple[str, str]], *, source: str) -> None:
    """Train on ``dataset`` and print the real metrics report."""
    _, metrics = train_and_evaluate(dataset)

    print("=" * 64)
    print("Scope classifier training report (TF-IDF + LogisticRegression)")
    print(f"source: {source}")
    print(
        f"dataset: {len(dataset)} labelled notes "
        f"(train={metrics['train_size']}, test={metrics['test_size']}, "
        f"split={metrics['split']['test_size']:.0%} stratified, "
        f"seed={SCOPE_RANDOM_STATE})"
    )
    print("=" * 64)
    print()
    print(f"{'class':<16}{'precision':>10}{'recall':>10}{'f1':>10}{'support':>10}")
    for name in SCOPE_CLASSES:
        row = metrics["per_class"][name]
        print(
            f"{name:<16}{row['precision']:>10.4f}{row['recall']:>10.4f}"
            f"{row['f1']:>10.4f}{row['support']:>10d}"
        )
    print()
    print("Confusion matrix (rows = true, columns = predicted, " f"order {list(SCOPE_CLASSES)}):")
    for true_label, row in zip(SCOPE_CLASSES, metrics["confusion_matrix"], strict=True):
        print(f"  {true_label:<14}{row[0]:>8}{row[1]:>8}")
    print()
    print(f"accuracy: {metrics['accuracy']:.4f}")
    print()


def train_live_user(email: str) -> None:
    """Retrain one real user's model from MongoDB and print the report."""
    from pymongo import MongoClient

    from app.repositories.audit_logs import AuditLogsRepository
    from app.repositories.scope_models import ScopeModelsRepository
    from app.repositories.transactions import TransactionsRepository
    from app.repositories.users import UsersRepository
    from app.services.audit_service import AuditService
    from app.services.scope_service import ScopeService

    uri = os.environ.get("MONGO_URI", "mongodb://127.0.0.1:27017")
    db_name = os.environ.get("MONGO_DB_NAME", "finsight")
    db = MongoClient(uri).get_database(db_name)

    user = UsersRepository(db).find_by_email(email)
    if user is None:
        print(f"no user with email {email!r} in {db_name!r}")
        sys.exit(1)

    service = ScopeService(
        transactions=TransactionsRepository(db),
        scope_models=ScopeModelsRepository(db),
        audit=AuditService(AuditLogsRepository(db)),
    )
    result: dict[str, Any] = service.retrain(user_id=user["_id"], request=None)
    rows = TransactionsRepository(db).scope_training_samples(user["_id"], limit=2000)
    print_report(
        [(row["note"], row["scope"]) for row in rows],
        source=(
            f"user {email!r} (stored version {result['version']}, " f"source {result['source']})"
        ),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--user",
        metavar="EMAIL",
        help="retrain one real user's model from MongoDB instead of the seeded dataset",
    )
    args = parser.parse_args()

    if args.user:
        train_live_user(args.user)
    else:
        print_report(build_seeded_dataset(), source="seeded synthetic dataset")


if __name__ == "__main__":
    main()
