"""Expense report service (notes de frais, Phase 7).

Rules enforced here (all tested):

* every referenced transaction belongs to the user AND is an expense;
* one transaction lives in at most one NON-rejected report — the unique
  partial index ``ux_expense_reports_claims`` is the atomic guarantee, the
  pre-check produces a precise 409 instead of a raw duplicate-key error;
* status machine: draft -> submitted (owner), submitted -> approved |
  rejected (an admin, never the report's owner), rejected -> draft (the
  owner's edit reopens the report);
* edit/delete only in draft (a rejected report must be reopened first);
* the total is computed server-side from the transactions (Decimal128,
  3 decimals) at create, update and submit time — never trusted from the
  wire;
* every action is audited (ids, counts and amounts only).
"""

from __future__ import annotations

import io
from datetime import datetime
from decimal import Decimal
from typing import Any

from bson import ObjectId
from flask import Request
from pymongo.errors import DuplicateKeyError
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.constants import AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.money import format_amount, from_decimal128, to_decimal128
from app.core.tokens import utcnow
from app.repositories.categories import CategoriesRepository
from app.repositories.expense_reports import ExpenseReportsRepository
from app.repositories.transactions import TransactionsRepository
from app.repositories.users import UsersRepository
from app.schemas.expense_reports import (
    ExpenseReportCreate,
    ExpenseReportListQuery,
    ExpenseReportUpdate,
    expense_report_public,
)
from app.services.audit_service import AuditService
from app.services.report_service import format_tnd_fr, month_title_fr

ZERO = Decimal("0.000")

#: French labels for the status machine (PDF + audit-adjacent surfaces).
STATUS_FR: dict[str, str] = {
    "draft": "Brouillon",
    "submitted": "Soumise",
    "approved": "Approuvée",
    "rejected": "Rejetée",
}


class ExpenseReportsService:
    """Business logic for the expense reports (notes de frais)."""

    def __init__(
        self,
        reports: ExpenseReportsRepository,
        transactions: TransactionsRepository,
        categories: CategoriesRepository,
        users: UsersRepository,
        audit: AuditService,
    ) -> None:
        self._reports = reports
        self._transactions = transactions
        self._categories = categories
        self._users = users
        self._audit = audit

    # ------------------------------------------------------------------ list

    def list_reports(self, *, user_id: ObjectId, query: ExpenseReportListQuery) -> dict[str, Any]:
        """The user's reports, paginated, optional status filter.

        Named ``list_reports`` (not ``list``) so the ``list`` builtin stays
        usable inside this class (methods, calls and annotations).
        """
        documents, total = self._reports.list_for_user(
            user_id,
            status=query.status,
            page=query.page,
            page_size=query.page_size,
        )
        return {
            "items": [expense_report_public(doc) for doc in documents],
            "page": query.page,
            "page_size": query.page_size,
            "total": total,
            "total_pages": (total + query.page_size - 1) // query.page_size,
        }

    # ---------------------------------------------------------------- create

    def create(
        self,
        *,
        user_id: ObjectId,
        data: ExpenseReportCreate,
        request: Request | None = None,
    ) -> dict[str, Any]:
        transaction_ids = self._resolve_transactions(user_id, data.transaction_ids)
        self._ensure_not_claimed(user_id, transaction_ids)
        total = self._compute_total(user_id, transaction_ids)
        now = utcnow()
        document = {
            "user_id": user_id,
            "title": data.title,
            "period": data.period,
            "transaction_ids": transaction_ids,
            # Draft reports claim their transactions (unique partial index).
            "claimed_transaction_ids": list(transaction_ids),
            "status": "draft",
            "total": to_decimal128(total),
            "submitted_at": None,
            "decided_at": None,
            "decided_by": None,
            "rejection_reason": None,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        try:
            created = self._reports.insert(document)
        except DuplicateKeyError as exc:
            raise self._transaction_in_use_error(user_id, transaction_ids) from exc
        self._audit.log(
            AuditAction.EXPENSE_REPORT_CREATE,
            user_id=user_id,
            request=request,
            report_id=str(created["_id"]),
            title=created["title"],
            transactions=len(transaction_ids),
            total=format_amount(total),
        )
        return self.get(user_id=user_id, report_id=created["_id"])

    # ------------------------------------------------------------------- get

    def get(self, *, user_id: ObjectId, report_id: ObjectId) -> dict[str, Any]:
        report = self._reports.find_by_id_for_user(report_id, user_id)
        if report is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Expense report not found.")
        return expense_report_public(report, transactions=self._embed_transactions(user_id, report))

    # ---------------------------------------------------------------- update

    def update(
        self,
        *,
        user_id: ObjectId,
        report_id: ObjectId,
        data: ExpenseReportUpdate,
        request: Request | None = None,
    ) -> dict[str, Any]:
        """Edit a draft; editing a rejected report reopens it as a draft.

        Submitted/approved reports are immutable (409 ``not_draft``): they
        are records that may already have been decided on.
        """
        report = self._reports.find_by_id_for_user(report_id, user_id)
        if report is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Expense report not found.")
        if report["status"] in ("submitted", "approved"):
            raise ApiError(
                409,
                ErrorCode.EXPENSE_REPORT_NOT_DRAFT,
                "Only draft reports can be edited.",
            )

        fields: dict[str, Any] = {}
        provided = data.model_fields_set
        if "title" in provided and data.title is not None:
            fields["title"] = data.title
        if "period" in provided:
            fields["period"] = data.period

        if report["status"] == "rejected":
            # rejected -> draft: the edit reopens the report (the only exit
            # from "rejected"). Rejection had released the claimed
            # transactions, so the WHOLE list is revalidated and re-claimed —
            # even when the request does not change it (a transaction may
            # have been deleted while the report sat rejected).
            if "transaction_ids" in provided and data.transaction_ids is not None:
                wire_ids = data.transaction_ids
            else:
                wire_ids = [str(value) for value in report["transaction_ids"]]
            transaction_ids = self._resolve_transactions(user_id, wire_ids)
            self._ensure_not_claimed(user_id, transaction_ids, exclude_report_id=report_id)
            fields["transaction_ids"] = transaction_ids
            fields["claimed_transaction_ids"] = list(transaction_ids)
            fields["total"] = to_decimal128(self._compute_total(user_id, transaction_ids))
            updated = self._reports.reopen_and_update(report_id, user_id, fields)
        else:
            if "transaction_ids" in provided and data.transaction_ids is not None:
                transaction_ids = self._resolve_transactions(user_id, data.transaction_ids)
                self._ensure_not_claimed(user_id, transaction_ids, exclude_report_id=report_id)
                fields["transaction_ids"] = transaction_ids
                fields["claimed_transaction_ids"] = list(transaction_ids)
                fields["total"] = to_decimal128(self._compute_total(user_id, transaction_ids))
            updated = self._reports.update_fields(report_id, user_id, fields)
        if updated is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Expense report not found.")

        self._audit.log(
            AuditAction.EXPENSE_REPORT_UPDATE,
            user_id=user_id,
            request=request,
            report_id=str(report_id),
            title=updated["title"],
            transactions=len(updated["transaction_ids"]),
            total=format_amount(from_decimal128(updated["total"])),
            status=updated["status"],
        )
        return self.get(user_id=user_id, report_id=report_id)

    # ---------------------------------------------------------------- delete

    def delete(
        self, *, user_id: ObjectId, report_id: ObjectId, request: Request | None = None
    ) -> None:
        """Delete a draft (its transactions are released for other reports)."""
        report = self._reports.find_by_id_for_user(report_id, user_id)
        if report is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Expense report not found.")
        if report["status"] != "draft":
            raise ApiError(
                409,
                ErrorCode.EXPENSE_REPORT_NOT_DRAFT,
                "Only draft reports can be deleted.",
            )
        self._reports.delete_for_user(report_id, user_id)
        self._audit.log(
            AuditAction.EXPENSE_REPORT_DELETE,
            user_id=user_id,
            request=request,
            report_id=str(report_id),
            title=report["title"],
            transactions=len(report["transaction_ids"]),
        )

    # ---------------------------------------------------------------- submit

    def submit(
        self, *, user_id: ObjectId, report_id: ObjectId, request: Request | None = None
    ) -> dict[str, Any]:
        """draft -> submitted (owner action).

        The referenced transactions are revalidated and the total recomputed
        at submission time, so the amount an admin decides on is the amount
        the transactions sum to right then.
        """
        report = self._reports.find_by_id_for_user(report_id, user_id)
        if report is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Expense report not found.")
        if report["status"] != "draft":
            raise self._invalid_transition(report["status"], "submitted")

        transaction_ids = self._resolve_transactions(user_id, report["transaction_ids"])
        fields = {
            "transaction_ids": transaction_ids,
            "claimed_transaction_ids": list(transaction_ids),
            "total": to_decimal128(self._compute_total(user_id, transaction_ids)),
            "submitted_at": utcnow(),
        }
        updated = self._reports.submit(report_id, user_id, fields)
        if updated is None:  # lost a race: another submit/reject already moved it
            raise self._invalid_transition(None, "submitted")
        self._audit.log(
            AuditAction.EXPENSE_REPORT_SUBMIT,
            user_id=user_id,
            request=request,
            report_id=str(report_id),
            title=updated["title"],
            transactions=len(transaction_ids),
            total=format_amount(from_decimal128(updated["total"])),
        )
        return self.get(user_id=user_id, report_id=report_id)

    # --------------------------------------------------------- approve/reject

    def approve(
        self, *, admin_id: ObjectId, report_id: ObjectId, request: Request | None = None
    ) -> dict[str, Any]:
        """submitted -> approved, by an admin who is not the report's owner."""
        return self._decide(
            admin_id=admin_id,
            report_id=report_id,
            decision="approved",
            request=request,
        )

    def reject(
        self,
        *,
        admin_id: ObjectId,
        report_id: ObjectId,
        reason: str | None = None,
        request: Request | None = None,
    ) -> dict[str, Any]:
        """submitted -> rejected, by an admin who is not the report's owner.

        Rejecting releases the claimed transactions, so they can immediately
        be referenced by another report.
        """
        return self._decide(
            admin_id=admin_id,
            report_id=report_id,
            decision="rejected",
            reason=reason,
            request=request,
        )

    def _decide(
        self,
        *,
        admin_id: ObjectId,
        report_id: ObjectId,
        decision: str,
        reason: str | None = None,
        request: Request | None = None,
    ) -> dict[str, Any]:
        if decision not in ("approved", "rejected"):
            raise ValueError("decision must be approved or rejected")  # pragma: no cover
        fields: dict[str, Any] = {
            "decided_at": utcnow(),
            "decided_by": admin_id,
            "rejection_reason": reason if decision == "rejected" else None,
        }
        updated = self._reports.decide(
            report_id,
            exclude_owner=admin_id,
            decision=decision,
            fields=fields,
            release_claims=(decision == "rejected"),
        )
        if updated is None:
            report = self._reports.find_by_id(report_id)
            if report is None:
                raise ApiError(404, ErrorCode.NOT_FOUND, "Expense report not found.")
            if report["user_id"] == admin_id:
                raise ApiError(
                    403,
                    ErrorCode.EXPENSE_REPORT_SELF_DECISION,
                    "An administrator cannot approve or reject their own expense report.",
                )
            raise self._invalid_transition(report["status"], decision)

        action = (
            AuditAction.EXPENSE_REPORT_APPROVE
            if decision == "approved"
            else AuditAction.EXPENSE_REPORT_REJECT
        )
        self._audit.log(
            action,
            user_id=admin_id,
            request=request,
            report_id=str(report_id),
            owner_id=str(updated["user_id"]),
            title=updated["title"],
            transactions=len(updated["transaction_ids"]),
            total=format_amount(from_decimal128(updated["total"])),
        )
        # The decision fields are read back for the owner below.
        return self.get(user_id=updated["user_id"], report_id=report_id)

    # ------------------------------------------------------------------- PDF

    def pdf(
        self, *, user_id: ObjectId, report_id: ObjectId, request: Request | None = None
    ) -> bytes:
        """A printable French PDF of the note de frais (reportlab)."""
        report = self._reports.find_by_id_for_user(report_id, user_id)
        if report is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Expense report not found.")
        owner = self._users.find_by_id(user_id) or {}
        lines = self._embed_transactions(user_id, report)

        buffer = io.BytesIO()
        document = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=16 * mm,
            bottomMargin=16 * mm,
            title=f"Note de frais — {report['title']}",
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ReportTitle", parent=styles["Title"], fontSize=20, spaceAfter=4
        )
        meta_style = ParagraphStyle(
            "ReportMeta", parent=styles["Normal"], fontSize=10, textColor=colors.grey
        )

        period_fr = month_title_fr(report["period"]) if report.get("period") else "—"
        story: list[Any] = [
            Paragraph("Note de frais", title_style),
            Paragraph(
                f"Titre : {report['title']} · Période : {period_fr} · "
                f"Statut : {STATUS_FR[report['status']]} · Compte : "
                f"{owner.get('email', '')}",
                meta_style,
            ),
            Spacer(1, 10 * mm),
        ]

        rows = [["Date", "Libellé", "Catégorie", "Montant (TND)"]]
        for line in lines:
            label = "Transaction supprimée" if line.get("missing") else (line.get("note") or "—")
            rows.append(
                [
                    _format_date_fr(line["date"]) if line.get("date") else "—",
                    label,
                    line.get("category") or "Sans catégorie",
                    format_tnd_fr(Decimal(line["amount"])) if line.get("amount") else "—",
                ]
            )
        rows.append(
            [
                "Total",
                f"{len(report['transaction_ids'])} transaction(s)",
                "",
                format_tnd_fr(from_decimal128(report["total"])),
            ]
        )

        table = Table(rows, colWidths=[28 * mm, 82 * mm, 40 * mm, 30 * mm])
        table.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
                    ("ALIGN", (3, 0), (3, -1), "RIGHT"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -2),
                        [colors.white, colors.HexColor("#F8FAFC")],
                    ),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(table)
        story.append(Spacer(1, 8 * mm))
        if report.get("decided_at") and report.get("decided_by") is not None:
            story.append(
                Paragraph(
                    f"Décision : {STATUS_FR[report['status']]} le "
                    f"{report['decided_at'].strftime('%d/%m/%Y')} · "
                    + (
                        f"Motif : {report['rejection_reason']}"
                        if report.get("rejection_reason")
                        else "Sans motif"
                    ),
                    meta_style,
                )
            )
            story.append(Spacer(1, 4 * mm))
        story.append(
            Paragraph(
                f"Généré le {utcnow().strftime('%d/%m/%Y à %H:%M')} UTC par FinSight",
                meta_style,
            )
        )
        document.build(story)
        self._audit.log(
            AuditAction.EXPENSE_REPORT_EXPORT,
            user_id=user_id,
            request=request,
            report_id=str(report_id),
            title=report["title"],
            format="pdf",
        )
        return buffer.getvalue()

    # ---------------------------------------------------------------- helpers

    def _resolve_transactions(self, user_id: ObjectId, wire_ids: list[str]) -> list[ObjectId]:
        """Validate every referenced transaction.

        Rules: exists, belongs to the user (IDOR — a foreign id is rejected
        with the same error as an unknown one, no existence leak), and is an
        expense (a note de frais never contains an income). Returns the
        ObjectIds in the wire order.
        """
        object_ids = [ObjectId(value) for value in wire_ids]
        found = {
            document["_id"]: document
            for document in self._transactions.find_by_ids_for_user(user_id, object_ids)
        }
        invalid: list[str] = []
        for value, object_id in zip(wire_ids, object_ids, strict=True):
            document = found.get(object_id)
            if document is None or document.get("type") != "expense":
                invalid.append(str(value))  # wire ids may arrive as ObjectId
        if invalid:
            raise ApiError(
                422,
                ErrorCode.EXPENSE_REPORT_TRANSACTION_INVALID,
                "Every referenced transaction must exist, belong to the user " "and be an expense.",
                details=[{"transaction_id": value} for value in invalid],
            )
        return object_ids

    def _compute_total(self, user_id: ObjectId, transaction_ids: list[ObjectId]) -> Decimal:
        """Exact server-side sum of the referenced transactions (Decimal)."""
        documents = self._transactions.find_by_ids_for_user(user_id, transaction_ids)
        total = ZERO
        for document in documents:
            total += from_decimal128(document["amount"])
        return total

    def _embed_transactions(
        self, user_id: ObjectId, report: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """Transaction summaries for the detail view (and the PDF lines).

        A transaction referenced only by a rejected report may have been
        deleted afterwards; it is embedded as ``missing`` rather than
        silently dropped.
        """
        object_ids = report["transaction_ids"]
        documents = {
            document["_id"]: document
            for document in self._transactions.find_by_ids_for_user(user_id, object_ids)
        }
        category_ids = [
            document["category_id"]
            for document in documents.values()
            if document.get("category_id") is not None
        ]
        categories = (
            self._categories.find_by_ids_for_user(user_id, category_ids) if category_ids else {}
        )
        lines: list[dict[str, Any]] = []
        for object_id in object_ids:
            document = documents.get(object_id)
            if document is None:
                lines.append({"id": str(object_id), "missing": True})
                continue
            category = categories.get(str(document.get("category_id")))
            lines.append(
                {
                    "id": str(object_id),
                    "date": document["date"],
                    "amount": format_amount(from_decimal128(document["amount"])),
                    "note": document.get("note"),
                    "category": category["name"] if category else None,
                    "category_color": category["color"] if category else None,
                }
            )
        return lines

    def _ensure_not_claimed(
        self,
        user_id: ObjectId,
        transaction_ids: list[ObjectId],
        *,
        exclude_report_id: ObjectId | None = None,
    ) -> None:
        """Refuse a transaction already referenced by another non-rejected
        report (precise 409). The unique partial index on
        ``claimed_transaction_ids`` remains the atomic guarantee for the
        race window this pre-check cannot close.
        """
        if self._reports.count_non_rejected_for_transactions(
            user_id, transaction_ids, exclude_report_id=exclude_report_id
        ):
            raise self._transaction_in_use_error(user_id, transaction_ids)

    def _transaction_in_use_error(
        self, user_id: ObjectId, transaction_ids: list[ObjectId]
    ) -> ApiError:
        """409 naming the conflicting transaction AND report."""
        details: dict[str, Any] = {"transaction_id": str(transaction_ids[0])}
        for object_id in transaction_ids:
            conflict = self._reports.find_non_rejected_containing(user_id, object_id)
            if conflict is not None:
                details = {
                    "transaction_id": str(object_id),
                    "report_id": str(conflict["_id"]),
                    "report_title": conflict.get("title", ""),
                }
                break
        return ApiError(
            409,
            ErrorCode.EXPENSE_REPORT_TRANSACTION_IN_USE,
            "A transaction can only belong to one non-rejected expense report.",
            details=details,
        )

    def _invalid_transition(self, current: str | None, target: str) -> ApiError:
        source = current if current is not None else "changed concurrently"
        return ApiError(
            409,
            ErrorCode.EXPENSE_REPORT_INVALID_TRANSITION,
            f"Transition {source} -> {target} is not allowed.",
        )


def _format_date_fr(value: datetime) -> str:
    """dd/mm/yyyy (the PDF's French date format)."""
    return value.strftime("%d/%m/%Y")
