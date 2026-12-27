"""Notifications service: budget alerts, anomaly alerts + the inbox.

Sprint 8 — after any transaction or budget change the API layer calls
:meth:`evaluate_budgets`, which re-aggregates the current month's spend
and, for every budget crossing its warning threshold or its limit, emits
**at most one** notification per ``(budget, month, level)`` — the unique
``(user_id, dedupe_key)`` index makes the rule race-proof.

Task 8 — after a new expense is committed the API layer also calls
:meth:`evaluate_anomaly`, which scores that one transaction with the same
median/MAD detector as ``GET /ml/anomalies`` (same window, same constants)
and notifies **at most once per transaction** (dedupe key
``anomaly:<transaction_id>``) when the detector flags it.

Resilience: evaluation failures are the caller's choice to absorb (the
transaction itself was already committed); the API layer logs and moves on.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from bson import ObjectId
from bson.decimal128 import Decimal128

from app.constants import ML_ANOMALY_WINDOW_DAYS, ErrorCode
from app.core.errors import ApiError
from app.core.money import format_amount, from_decimal128
from app.core.tokens import utcnow
from app.ml.anomaly import detect_anomalies
from app.repositories.budgets import BudgetsRepository
from app.repositories.categories import CategoriesRepository
from app.repositories.notifications import (
    NotificationSettingsRepository,
    NotificationsRepository,
)
from app.repositories.stats import StatsRepository
from app.repositories.transactions import TransactionsRepository
from app.schemas.budgets import current_month, month_bounds
from app.schemas.notifications import (
    NotificationListQuery,
    NotificationSettingsUpdate,
    notification_public,
    notification_settings_public,
)
from app.services.budgets_service import PERCENTAGE_SCALE, STATE_EXCEEDED, STATE_WARNING

ZERO = Decimal("0.000")

SETTINGS_BUDGET_ALERTS = "budget_alerts"
SETTINGS_WEEKLY_REPORT = "weekly_report"
SETTINGS_ANOMALY_ALERTS = "anomaly_alerts"


class NotificationsService:
    """Business logic for the notification center."""

    def __init__(
        self,
        notifications: NotificationsRepository,
        settings: NotificationSettingsRepository,
        budgets: BudgetsRepository,
        categories: CategoriesRepository,
        stats: StatsRepository,
        transactions: TransactionsRepository,
    ) -> None:
        self._notifications = notifications
        self._settings = settings
        self._budgets = budgets
        self._categories = categories
        self._stats = stats
        self._transactions = transactions

    # ------------------------------------------------------------- evaluation

    def evaluate_budgets(self, user_id: ObjectId) -> int:
        """Re-check every budget of the current month; emit new alerts.

        Returns:
            The number of notifications created (0 when the month has no
            budget, nothing crossed, or every crossing was already notified).
        """
        preferences = self._settings.find_for_user(user_id)
        if preferences is not None and not preferences.get(SETTINGS_BUDGET_ALERTS, True):
            return 0

        month = current_month()
        budgets = self._budgets.list_for_user(user_id, month)
        if not budgets:
            return 0

        total, by_category = self._month_spend(user_id, month)
        categories = self._categories_for(user_id, budgets)

        created = 0
        for budget in budgets:
            limit = from_decimal128(budget["amount_limit"])
            spent = (
                total
                if budget.get("category_id") is None
                else by_category.get(str(budget["category_id"]), ZERO)
            )
            state = self._state(spent=spent, limit=limit, threshold=budget["alert_threshold"])
            if state == "ok":
                continue

            dedupe_key = f"budget:{budget['_id']}:{month}:{state}"
            if self._already_raised(user_id, dedupe_key):
                continue

            category = categories.get(str(budget.get("category_id")))
            stored = self._notifications.insert_if_new(
                self._budget_alert_document(
                    user_id=user_id,
                    budget=budget,
                    category=category,
                    month=month,
                    state=state,
                    spent=spent,
                    limit=limit,
                    threshold=budget["alert_threshold"],
                    dedupe_key=dedupe_key,
                )
            )
            if stored is not None:
                created += 1
        return created

    def evaluate_anomaly(self, *, user_id: ObjectId, transaction_id: ObjectId) -> int:
        """Score one freshly created expense; notify when the detector flags it.

        The exact same median/MAD detector, window and constants as
        ``GET /ml/anomalies`` (Phase 4) decide: the transaction's own
        category history inside ``ML_ANOMALY_WINDOW_DAYS`` days is the
        baseline, and only a flagged verdict creates a notification. A
        transaction can therefore be notified **at most once** — the
        dedupe key ``anomaly:<transaction_id>`` and the unique
        ``(user_id, dedupe_key)`` index enforce it even under concurrent
        evaluations.

        Returns:
            The number of notifications created (0 or 1).
        """
        preferences = self._settings.find_for_user(user_id)
        if preferences is not None and not preferences.get(SETTINGS_ANOMALY_ALERTS, True):
            return 0

        now = utcnow()
        rows = self._transactions.expenses_since(
            user_id, date_from=now - timedelta(days=ML_ANOMALY_WINDOW_DAYS)
        )
        prepared = [_with_decimal_amount(row) for row in rows]
        anomaly = next(
            (
                record
                for record in detect_anomalies(prepared)
                if record["transaction_id"] == transaction_id
            ),
            None,
        )
        if anomaly is None:
            return 0

        dedupe_key = f"anomaly:{transaction_id}"
        if self._already_raised(user_id, dedupe_key):
            return 0

        category = None
        if anomaly.get("category_id") is not None:
            hydrated = self._categories.find_by_ids_for_user(
                user_id, [ObjectId(anomaly["category_id"])]
            )
            category = hydrated.get(str(anomaly["category_id"]))

        stored = self._notifications.insert_if_new(
            self._anomaly_alert_document(
                user_id=user_id,
                anomaly=anomaly,
                category=category,
                dedupe_key=dedupe_key,
            )
        )
        return 1 if stored is not None else 0

    # ------------------------------------------------------------------ inbox

    def list(self, *, user_id: ObjectId, query: NotificationListQuery) -> dict[str, Any]:
        documents = self._notifications.list_for_user(
            user_id, unread_only=query.unread_only, limit=query.limit
        )
        return {
            "items": [notification_public(document) for document in documents],
            "unread_count": self._notifications.count_unread(user_id),
        }

    def mark_read(self, *, user_id: ObjectId, notification_id: ObjectId) -> dict[str, Any]:
        document = self._notifications.mark_read(notification_id, user_id)
        if document is None:
            # Already read, or not owned: uniform 404, no existence leak.
            missing = self._notifications.find_by_id_for_user(notification_id, user_id)
            if missing is None:
                raise ApiError(404, ErrorCode.NOT_FOUND, "Notification not found.")
            document = missing
        return notification_public(document)

    def mark_all_read(self, *, user_id: ObjectId) -> dict[str, Any]:
        return {"marked_read": self._notifications.mark_all_read(user_id)}

    # --------------------------------------------------------------- settings

    def get_settings(self, *, user_id: ObjectId) -> dict[str, Any]:
        document = self._settings.find_for_user(user_id)
        if document is None:
            # Defaults, materialized lazily: the serializer handles absence.
            return notification_settings_public({"user_id": user_id})
        return notification_settings_public(document)

    def update_settings(
        self, *, user_id: ObjectId, data: NotificationSettingsUpdate
    ) -> dict[str, Any]:
        """Patch the preferences; both fields are materialized on write.

        The collection validator requires every field on a document, so a
        partial update resolves the untouched field against the current
        value (or the defaults) before the upsert.
        """
        current = self._settings.find_for_user(user_id) or {}
        fields = {
            SETTINGS_BUDGET_ALERTS: (
                data.budget_alerts
                if data.budget_alerts is not None
                else current.get(SETTINGS_BUDGET_ALERTS, True)
            ),
            SETTINGS_WEEKLY_REPORT: (
                data.weekly_report
                if data.weekly_report is not None
                else current.get(SETTINGS_WEEKLY_REPORT, False)
            ),
            SETTINGS_ANOMALY_ALERTS: (
                data.anomaly_alerts
                if data.anomaly_alerts is not None
                else current.get(SETTINGS_ANOMALY_ALERTS, True)
            ),
        }
        document = self._settings.upsert(user_id, fields)
        return notification_settings_public(document)

    # ---------------------------------------------------------------- helpers

    def _already_raised(self, user_id: ObjectId, dedupe_key: str) -> bool:
        """True when an identical alert already sits in the inbox (fast path).

        The authoritative guard is the unique ``(user_id, dedupe_key)``
        index: :meth:`NotificationsRepository.insert_if_new` returns ``None``
        on a duplicate, so a concurrent evaluation cannot double-notify.
        """
        existing = self._notifications.find_by_dedupe_key(user_id, dedupe_key)
        return existing is not None

    @staticmethod
    def _state(*, spent: Decimal, limit: Decimal, threshold: int) -> str:
        """Same state machine as the budgets module (single source: budgets_service)."""
        if spent >= limit:
            return STATE_EXCEEDED
        if limit > 0:
            ratio = (spent / limit).quantize(PERCENTAGE_SCALE, rounding=ROUND_HALF_UP)
            if ratio >= Decimal(threshold) / Decimal(100):
                return STATE_WARNING
        return "ok"

    def _month_spend(self, user_id: ObjectId, month: str) -> tuple[Decimal, dict[str, Decimal]]:
        """The month's expenses: total + per category (same aggregations as budgets)."""
        date_from, date_to = month_bounds(month)

        total = ZERO
        for row in self._stats.totals_by_type(user_id, date_from, date_to):
            if row["_id"] == "expense":
                total = from_decimal128(row["total"])

        by_category: dict[str, Decimal] = {}
        for row in self._stats.totals_by_category(user_id, date_from, date_to):
            if row["_id"]["type"] != "expense":
                continue
            category_id = row["_id"]["category_id"]
            if category_id is not None:
                by_category[str(category_id)] = from_decimal128(row["total"])
        return total, by_category

    def _categories_for(
        self, user_id: ObjectId, budgets: Sequence[dict[str, Any]]
    ) -> dict[str, dict[str, Any]]:
        ids = [budget["category_id"] for budget in budgets if budget.get("category_id") is not None]
        return self._categories.find_by_ids_for_user(user_id, ids)

    def _budget_alert_document(
        self,
        *,
        user_id: ObjectId,
        budget: dict[str, Any],
        category: dict[str, Any] | None,
        month: str,
        state: str,
        spent: Decimal,
        limit: Decimal,
        threshold: int,
        dedupe_key: str,
    ) -> dict[str, Any]:
        """Build the notification document for one crossing."""
        scope = category["name"] if category is not None else "Toutes les dépenses"
        percentage = int(
            ((spent / limit).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * 100)
            if limit > 0
            else Decimal(100)
        )
        if state == STATE_EXCEEDED:
            title = f"Budget dépassé — {scope}"
            body = (
                f"{format_amount(spent)} TND dépensés sur une limite de "
                f"{format_amount(limit)} TND ({month})."
            )
        else:
            title = f"Budget à {percentage} % — {scope}"
            body = (
                f"Vous avez atteint {percentage} % de la limite de "
                f"{format_amount(limit)} TND ({month})."
            )
        return {
            "user_id": user_id,
            "type": "budget_alert",
            "title": title,
            "body": body,
            "data": {
                "budget_id": str(budget["_id"]),
                "month": month,
                "state": state,
                "threshold": threshold,
                "spent": format_amount(spent),
                "amount_limit": format_amount(limit),
                "category_id": (str(budget["category_id"]) if budget.get("category_id") else None),
            },
            "dedupe_key": dedupe_key,
            "read_at": None,
            "created_at": utcnow(),
        }

    def _anomaly_alert_document(
        self,
        *,
        user_id: ObjectId,
        anomaly: dict[str, Any],
        category: dict[str, Any] | None,
        dedupe_key: str,
    ) -> dict[str, Any]:
        """Build the notification document for one flagged expense."""
        scope = category["name"] if category is not None else "Sans catégorie"
        amount = anomaly["amount"]
        median = anomaly["median"]
        note = anomaly.get("note")
        note_part = f" (« {note} »)" if note else ""
        title = f"Dépense atypique — {scope}"
        body = (
            f"{format_amount(amount)} TND{note_part} : montant atypique pour "
            f"{scope}, votre médiane habituelle est de {format_amount(median)} TND."
        )
        return {
            "user_id": user_id,
            "type": "anomaly_alert",
            "title": title,
            "body": body,
            "data": {
                "transaction_id": str(anomaly["transaction_id"]),
                "category_id": (
                    str(anomaly["category_id"]) if anomaly.get("category_id") else None
                ),
                "amount": format_amount(amount),
                "median": format_amount(median),
                "sample_size": anomaly["sample_size"],
                "z_score": float(anomaly["z_score"]),
                "severity": anomaly["severity"],
            },
            "dedupe_key": dedupe_key,
            "read_at": None,
            "created_at": utcnow(),
        }


def _with_decimal_amount(row: dict[str, Any]) -> dict[str, Any]:
    """Copy a transaction row with its amount as a plain ``Decimal``."""
    prepared = dict(row)
    amount = prepared.get("amount")
    if isinstance(amount, Decimal128):
        prepared["amount"] = from_decimal128(amount)
    return prepared
