"""Machine learning helpers (Sprint 8): smart categorization.

The package is intentionally dependency-free: a small, auditable
multinomial Naive Bayes classifier over transaction notes, trained per user
from their own labelled history. No third-party ML stack, no model files on
disk, no network calls — the model is rebuilt on demand and stays private
to each account.
"""
