"""Financial assistant service (Task 8).

Answers five **structured** questions about the user's OWN money — no free
text, no external LLM, no cross-user data. Every answer is a French
sentence assembled from a template over computed analytics, and the
response always carries the exact figures the sentence was built from
(``figures``), so the client can render or re-verify them.

Honesty notes (also recorded in docs/STATUS.md):

* ``top_merchants`` groups expenses by **normalized transaction note**
  (strip + lower + collapse whitespace, the same normalization as the
  Phase 4 recurring rule) — transactions have no dedicated merchant field.
* ``budget_status`` and ``month_over_month`` always speak about the
  current UTC month (that is what a budget is); the three other questions
  default to it but accept any ``YYYY-MM`` period.
* Amounts are computed as ``Decimal`` (TND, 3 decimals) from Decimal128
  storage and serialized through :func:`app.core.money.format_amount`.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any, ClassVar

from bson import ObjectId

from app.constants import ASSISTANT_TOP_MERCHANTS
from app.core.money import format_amount, from_decimal128
from app.repositories.budgets import BudgetsRepository
from app.repositories.categories import CategoriesRepository
from app.repositories.transactions import TransactionsRepository
from app.schemas.assistant import AssistantAsk, assistant_answer_public
from app.schemas.budgets import current_month, month_bounds
from app.services.budgets_service import (
    PERCENTAGE_SCALE,
    STATE_EXCEEDED,
    STATE_OK,
    STATE_WARNING,
)

ZERO = Decimal("0.000")
PERCENT_SCALE = Decimal("0.1")
ONE_HUNDRED = Decimal(100)


class AssistantService:
    """Template answers over the user's own computed analytics."""

    def __init__(
        self,
        transactions: TransactionsRepository,
        categories: CategoriesRepository,
        budgets: BudgetsRepository,
    ) -> None:
        self._transactions = transactions
        self._categories = categories
        self._budgets = budgets

    def ask(self, *, user_id: ObjectId, question: AssistantAsk) -> dict[str, Any]:
        """Answer one structured question (see the module docstring)."""
        handlers = {
            "total_by_category": self._total_by_category,
            "biggest_expense": self._biggest_expense,
            "budget_status": self._budget_status,
            "month_over_month": self._month_over_month,
            "top_merchants": self._top_merchants,
        }
        return handlers[question.type](user_id=user_id, question=question)

    # ------------------------------------------------------------- questions

    def _total_by_category(self, *, user_id: ObjectId, question: AssistantAsk) -> dict[str, Any]:
        """Total expenses of one month, broken down by category."""
        period = question.period or current_month()
        date_from, date_to = month_bounds(period)

        totals: dict[str | None, dict[str, Any]] = {}
        grand_total = ZERO
        for row in self._transactions.expenses_between(
            user_id, date_from=date_from, date_to=date_to
        ):
            key = row.get("category_id")
            key = str(key) if key is not None else None
            amount = from_decimal128(row["amount"])
            bucket = totals.setdefault(key, {"total": ZERO, "count": 0})
            bucket["total"] += amount
            bucket["count"] += 1
            grand_total += amount

        if not totals:
            return self._answer(
                question,
                period,
                f"Aucune dépense enregistrée sur {self._month_label(period)}.",
                {"period": period, "total": format_amount(ZERO), "categories": []},
            )

        categories = self._categories_for(user_id, list(totals))
        ranked = sorted(totals.items(), key=lambda pair: (-pair[1]["total"], pair[0] or ""))
        lines = [
            "{name} {total} TND".format(
                name=self._category_name(categories, key),
                total=format_amount(bucket["total"]),
            )
            for key, bucket in ranked
        ]
        answer = (
            f"Sur {self._month_label(period)}, vos dépenses totalisent "
            f"{format_amount(grand_total)} TND : {', '.join(lines)}."
        )
        figures = {
            "period": period,
            "total": format_amount(grand_total),
            "categories": [
                {
                    "category_id": key,
                    "name": self._category_name(categories, key),
                    "total": format_amount(bucket["total"]),
                    "count": bucket["count"],
                }
                for key, bucket in ranked
            ],
        }
        return self._answer(question, period, answer, figures)

    def _biggest_expense(self, *, user_id: ObjectId, question: AssistantAsk) -> dict[str, Any]:
        """The single largest expense of one month."""
        period = question.period or current_month()
        date_from, date_to = month_bounds(period)

        rows = self._transactions.expenses_between(user_id, date_from=date_from, date_to=date_to)
        if not rows:
            return self._answer(
                question,
                period,
                f"Aucune dépense enregistrée sur {self._month_label(period)}.",
                {"period": period, "transaction": None},
            )

        biggest = max(rows, key=lambda row: (from_decimal128(row["amount"]), row["date"]))
        amount = from_decimal128(biggest["amount"])
        category = None
        if biggest.get("category_id") is not None:
            hydrated = self._categories_for(user_id, [str(biggest["category_id"])])
            category = hydrated.get(str(biggest["category_id"]))
        scope = category["name"] if category is not None else "Sans catégorie"
        note = biggest.get("note")
        date_label = biggest["date"].strftime("%d/%m/%Y")
        note_part = f", « {note} »" if note else ""
        answer = (
            f"Votre plus grosse dépense de {self._month_label(period)} est de "
            f"{format_amount(amount)} TND ({scope}{note_part}, le {date_label})."
        )
        figures = {
            "period": period,
            "transaction": {
                "transaction_id": str(biggest["_id"]),
                "amount": format_amount(amount),
                "category_id": (
                    str(biggest["category_id"]) if biggest.get("category_id") else None
                ),
                "category_name": scope,
                "note": note,
                "date": biggest["date"].isoformat(),
            },
        }
        return self._answer(question, period, answer, figures)

    def _budget_status(self, *, user_id: ObjectId, question: AssistantAsk) -> dict[str, Any]:
        """Where each of the current month's budgets stands."""
        period = current_month()
        budgets = self._budgets.list_for_user(user_id, period)

        if not budgets:
            return self._answer(
                question,
                None,
                f"Vous n'avez défini aucun budget pour {self._month_label(period)}.",
                {"period": period, "budgets": []},
            )

        date_from, date_to = month_bounds(period)
        spent_by_category: dict[str | None, Decimal] = {}
        month_total = ZERO
        for row in self._transactions.expenses_between(
            user_id, date_from=date_from, date_to=date_to
        ):
            key = row.get("category_id")
            key = str(key) if key is not None else None
            amount = from_decimal128(row["amount"])
            spent_by_category[key] = spent_by_category.get(key, ZERO) + amount
            month_total += amount

        categories = self._categories_for(
            user_id, [str(b["category_id"]) for b in budgets if b.get("category_id")]
        )
        statuses: list[dict[str, Any]] = []
        exceeded = 0
        for budget in budgets:
            key = budget.get("category_id")
            key = str(key) if key is not None else None
            limit = from_decimal128(budget["amount_limit"])
            spent = month_total if key is None else spent_by_category.get(key, ZERO)
            # Same state machine as the budgets module (single source:
            # budgets_service) — threshold compares the spend RATIO against
            # threshold/100, never a re-rounded percentage.
            if spent >= limit:
                state = STATE_EXCEEDED
            elif (
                limit > 0
                and (spent / limit).quantize(PERCENTAGE_SCALE, rounding=ROUND_HALF_UP)
                >= Decimal(budget["alert_threshold"]) / ONE_HUNDRED
            ):
                state = STATE_WARNING
            else:
                state = STATE_OK
            if state == STATE_EXCEEDED:
                exceeded += 1
            statuses.append(
                {
                    "budget_id": str(budget["_id"]),
                    "category_id": key,
                    "name": self._budget_name(categories, key),
                    "spent": format_amount(spent),
                    "limit": format_amount(limit),
                    "state": state,
                }
            )

        summary = (
            f"{exceeded} budget sur {len(statuses)} est dépassé"
            if exceeded == 1
            else f"{exceeded} budgets sur {len(statuses)} sont dépassés"
        )
        details = " ; ".join(
            "{name} : {spent} TND sur {limit} TND ({state})".format(
                name=status["name"],
                spent=status["spent"],
                limit=status["limit"],
                state=self._STATE_LABELS[status["state"]],
            )
            for status in statuses
        )
        answer = f"{self._month_label(period).capitalize()} : {summary}. {details}."
        return self._answer(question, period, answer, {"period": period, "budgets": statuses})

    def _month_over_month(self, *, user_id: ObjectId, question: AssistantAsk) -> dict[str, Any]:
        """Current month's total expenses against the previous month's."""
        period = current_month()
        previous = _previous_month(period)

        current_total = self._month_expenses_total(user_id, period)
        previous_total = self._month_expenses_total(user_id, previous)

        if current_total == ZERO and previous_total == ZERO:
            answer = (
                f"Aucune dépense enregistrée ni sur {self._month_label(previous)} "
                f"ni sur {self._month_label(period)}."
            )
            return self._answer(
                question,
                period,
                answer,
                {
                    "period": period,
                    "current_total": format_amount(ZERO),
                    "previous_month": previous,
                    "previous_total": format_amount(ZERO),
                    "difference": format_amount(ZERO),
                    "difference_percent": None,
                },
            )

        difference = current_total - previous_total
        difference_percent: Decimal | None = None
        if previous_total > 0:
            difference_percent = ((difference / previous_total) * ONE_HUNDRED).quantize(
                PERCENT_SCALE, rounding=ROUND_HALF_UP
            )

        if difference > 0:
            change = f"une hausse de {format_amount(difference)} TND"
            if difference_percent is not None:
                change += f" (+{self._percent(difference_percent)} %)"
        elif difference < 0:
            change = f"une baisse de {format_amount(-difference)} TND"
            if difference_percent is not None:
                change += f" (-{self._percent(-difference_percent)} %)"
        else:
            change = "un montant stable"

        answer = (
            f"Vos dépenses passent de {format_amount(previous_total)} TND sur "
            f"{self._month_label(previous)} à {format_amount(current_total)} TND sur "
            f"{self._month_label(period)} : {change}."
        )
        figures = {
            "period": period,
            "current_total": format_amount(current_total),
            "previous_month": previous,
            "previous_total": format_amount(previous_total),
            "difference": format_amount(difference),
            "difference_percent": (
                self._percent(difference_percent) if difference_percent is not None else None
            ),
        }
        return self._answer(question, period, answer, figures)

    def _top_merchants(self, *, user_id: ObjectId, question: AssistantAsk) -> dict[str, Any]:
        """Largest expense notes of one month, used as merchant proxies."""
        period = question.period or current_month()
        date_from, date_to = month_bounds(period)

        rows = self._transactions.expenses_between(user_id, date_from=date_from, date_to=date_to)
        series: dict[str, dict[str, Any]] = {}
        for row in rows:
            note = row.get("note")
            if not note:
                continue
            key = " ".join(note.strip().lower().split())
            if not key:
                continue
            bucket = series.setdefault(key, {"total": ZERO, "count": 0, "label": note.strip()})
            bucket["total"] += from_decimal128(row["amount"])
            bucket["count"] += 1

        if not series:
            return self._answer(
                question,
                period,
                f"Aucune dépense avec note sur {self._month_label(period)} : "
                "impossible d'identifier des commerçants.",
                {"period": period, "merchants": []},
            )

        ranked = sorted(
            series.items(),
            key=lambda pair: (-pair[1]["total"], pair[0]),
        )[:ASSISTANT_TOP_MERCHANTS]
        merchants = [
            {
                "label": bucket["label"],
                "total": format_amount(bucket["total"]),
                "count": bucket["count"],
            }
            for _, bucket in ranked
        ]
        listing = " ; ".join(
            "{label} ({total} TND sur {count} dépense{s})".format(
                label=merchant["label"],
                total=merchant["total"],
                count=merchant["count"],
                s="s" if merchant["count"] > 1 else "",
            )
            for merchant in merchants
        )
        answer = f"Vos principaux commerçants sur {self._month_label(period)} : {listing}."
        figures = {"period": period, "merchants": merchants}
        return self._answer(question, period, answer, figures)

    # ---------------------------------------------------------------- helpers

    _STATE_LABELS: ClassVar[dict[str, str]] = {
        "ok": "à l'aise",
        "warning": "attention",
        "exceeded": "dépassé",
    }

    def _answer(
        self,
        question: AssistantAsk,
        period: str | None,
        answer: str,
        figures: dict[str, Any],
    ) -> dict[str, Any]:
        """Serialize one answer, echoing the question type (and period)."""
        return assistant_answer_public(
            type_=question.type, period=period, answer=answer, figures=figures
        )

    def _month_expenses_total(self, user_id: ObjectId, month: str) -> Decimal:
        date_from, date_to = month_bounds(month)
        total = ZERO
        for row in self._transactions.expenses_between(
            user_id, date_from=date_from, date_to=date_to
        ):
            total += from_decimal128(row["amount"])
        return total

    def _categories_for(
        self, user_id: ObjectId, keys: list[str | None]
    ) -> dict[str, dict[str, Any]]:
        ids = [ObjectId(key) for key in keys if key is not None]
        if not ids:
            return {}
        return self._categories.find_by_ids_for_user(user_id, ids)

    @staticmethod
    def _category_name(categories: dict[str, dict[str, Any]], key: str | None) -> str:
        """Display name of a category key ("Sans catégorie" when absent)."""
        category = categories.get(key) if key is not None else None
        return category["name"] if category is not None else "Sans catégorie"

    @staticmethod
    def _budget_name(categories: dict[str, dict[str, Any]], key: str | None) -> str:
        """Display name of a budget scope ("Toutes les dépenses" when global)."""
        category = categories.get(key) if key is not None else None
        return category["name"] if category is not None else "Toutes les dépenses"

    @staticmethod
    def _month_label(month: str) -> str:
        """French month + year label (« décembre 2026 »)."""
        year, position = int(month[:4]), int(month[5:7])
        names = [
            "janvier",
            "février",
            "mars",
            "avril",
            "mai",
            "juin",
            "juillet",
            "août",
            "septembre",
            "octobre",
            "novembre",
            "décembre",
        ]
        month_name = names[position - 1]
        return f"{month_name} {year}"

    @staticmethod
    def _percent(value: Decimal) -> str:
        """French decimal label of a percentage (« 12,5 »)."""
        return f"{value:.1f}".replace(".", ",")


def _previous_month(month: str) -> str:
    """The "YYYY-MM" immediately before ``month`` (wraps the year)."""
    year, mon = int(month[:4]), int(month[5:7])
    total = year * 12 + (mon - 1) - 1
    return f"{total // 12:04d}-{total % 12 + 1:02d}"
