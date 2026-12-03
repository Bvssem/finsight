"""Expense report service: monthly JSON summary and PDF export.

The JSON summary powers the mobile screen; the PDF (reportlab, generated
locally) is a printable French document with the totals per category. Both
reuse the statistics aggregations so the dashboard, budgets and reports always
agree on the spend of a month.
"""

from __future__ import annotations

import io
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from bson import ObjectId
from flask import Request
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.constants import AuditAction
from app.core.money import format_amount, from_decimal128
from app.core.tokens import utcnow
from app.repositories.categories import CategoriesRepository
from app.repositories.stats import StatsRepository
from app.repositories.users import UsersRepository
from app.schemas.budgets import month_bounds
from app.schemas.receipts import expense_report_public
from app.services.audit_service import AuditService

#: French month names for the report header (1-indexed).
MONTHS_FR = (
    "",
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
)

#: Progress/share ratios are rounded to 4 decimal places (like budgets).
SHARE_SCALE = Decimal("0.0001")

ZERO = Decimal("0.000")

UNCATEGORIZED = "Sans catégorie"


def month_title_fr(month: str) -> str:
    """ "2026-12" -> "décembre 2026"."""
    year, mon = month.split("-")
    return f"{MONTHS_FR[int(mon)]} {year}"


def format_tnd_fr(value: Decimal) -> str:
    """French display: thousands space, comma decimals ("1 250,500")."""
    text = format_amount(value)
    whole, _, decimals = text.partition(".")
    grouped = f"{int(whole):,}".replace(",", " ")
    return f"{grouped},{decimals}"


class ReportService:
    """Business logic for the monthly expense report."""

    def __init__(
        self,
        stats: StatsRepository,
        categories: CategoriesRepository,
        users: UsersRepository,
        audit: AuditService,
    ) -> None:
        self._stats = stats
        self._categories = categories
        self._users = users
        self._audit = audit

    # ------------------------------------------------------------------ JSON

    def expenses(self, *, user_id: ObjectId, month: str) -> dict[str, Any]:
        """Monthly expense totals per category (JSON model for the app)."""
        date_from, date_to = month_bounds(month)
        total = ZERO
        count = 0
        buckets: dict[str, dict[str, Any]] = {}
        for row in self._stats.totals_by_category(user_id, date_from, date_to):
            if row["_id"]["type"] != "expense":
                continue
            amount = from_decimal128(row["total"])
            total += amount
            count += row["count"]
            key = str(row["_id"]["category_id"]) if row["_id"]["category_id"] else "none"
            buckets[key] = {"count": row["count"], "total": amount}

        category_docs = self._categories.find_by_ids_for_user(
            user_id, [ObjectId(key) for key in buckets if key != "none"]
        )
        items = []
        for key, bucket in buckets.items():
            category = category_docs.get(key)
            share = (
                (bucket["total"] / total).quantize(SHARE_SCALE, rounding=ROUND_HALF_UP)
                if total > 0
                else Decimal("0.0000")
            )
            items.append(
                {
                    "category_id": key if key != "none" else None,
                    "name": category["name"] if category else UNCATEGORIZED,
                    "color": category["color"] if category else "#64748B",
                    "count": bucket["count"],
                    "total": format_amount(bucket["total"]),
                    "share": float(share),
                }
            )
        # Biggest spend first, uncategorized last.
        items.sort(key=lambda item: (-Decimal(item["total"]), item["name"]))

        return expense_report_public(
            {
                "month": month,
                "month_title": month_title_fr(month),
                "currency": "TND",
                "period": {"date_from": date_from, "date_to": date_to},
                "total": format_amount(total),
                "count": count,
                "categories": items,
                "generated_at": utcnow(),
            }
        )

    # ------------------------------------------------------------------- PDF

    def expenses_pdf(
        self, *, user_id: ObjectId, month: str, request: Request | None = None
    ) -> bytes:
        """The same report as a printable French PDF (reportlab)."""
        report = self.expenses(user_id=user_id, month=month)
        user = self._users.find_by_id(user_id) or {}

        buffer = io.BytesIO()
        document = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=16 * mm,
            bottomMargin=16 * mm,
            title=f"Rapport de dépenses — {report['month_title']}",
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ReportTitle", parent=styles["Title"], fontSize=20, spaceAfter=4
        )
        meta_style = ParagraphStyle(
            "ReportMeta", parent=styles["Normal"], fontSize=10, textColor=colors.grey
        )

        story: list[Any] = [
            Paragraph("Rapport de dépenses", title_style),
            Paragraph(
                f"Période : {report['month_title']} · Compte : {user.get('email', '')}",
                meta_style,
            ),
            Spacer(1, 10 * mm),
        ]

        rows = [["Catégorie", "Transactions", "Total (TND)", "Part"]]
        for item in report["categories"]:
            rows.append(
                [
                    item["name"],
                    str(item["count"]),
                    format_tnd_fr(Decimal(item["total"])),
                    f"{item['share'] * 100:.1f}".replace(".", ",") + " %",
                ]
            )
        if not rows[1:]:
            rows.append(["Aucune dépense sur la période", "0", "0,000", "0,0 %"])
        rows.append(
            ["Total", str(report["count"]), format_tnd_fr(Decimal(report["total"])), "100,0 %"]
        )

        table = Table(rows, colWidths=[75 * mm, 30 * mm, 45 * mm, 30 * mm])
        table.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
                    ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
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
        story.append(
            Paragraph(
                f"Généré le {utcnow().strftime('%d/%m/%Y à %H:%M')} UTC par FinSight",
                meta_style,
            )
        )
        document.build(story)
        self._audit.log(
            AuditAction.REPORT_EXPORT,
            user_id=user_id,
            request=request,
            month=month,
            format="pdf",
        )
        return buffer.getvalue()
