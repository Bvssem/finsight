"""Receipt service: OCR scanning, field parsing, transaction matching, drafts.

A scan runs Tesseract on a stored receipt image (JPEG/PNG only — PDFs cannot
be OCRed), parses merchant/date/amount/VAT from the raw text together with
confidence scores, stores the result in the document metadata and suggests
matching transactions (same exact amount, date within the configured
tolerance). Attaching links an existing document to one of the user's
transactions.

Pending drafts (Phase 3) turn a scan into a transaction in two reviewable
steps: ``draft`` freezes the parsed fields on the document (``metadata.draft``,
*not* a transaction — statistics, budgets, ML and imports never see it),
``confirm`` creates the expense transaction through the regular transaction
validation path and links the receipt, ``discard`` drops the draft. Every
operation is user-scoped (IDOR -> 404).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from bson import ObjectId
from flask import Request, current_app

from app.constants import AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.money import format_amount, to_decimal128
from app.core.tokens import utcnow
from app.repositories.categories import CategoriesRepository
from app.repositories.documents import DocumentsRepository
from app.repositories.transactions import TransactionsRepository
from app.schemas.receipts import DraftConfirmRequest, receipt_scan_public
from app.schemas.transactions import TransactionCreate
from app.services.audit_service import AuditService
from app.services.ocr_engine import OcrDecodeError, OcrEngine, OcrUnavailableError
from app.services.receipt_parser import (
    MAX_TEXT_LENGTH,
    parse_receipt_text,
    scan_confidence,
)
from app.services.transactions_service import TransactionService

#: Maximum suggested matches returned by a scan.
MAX_MATCHES = 5


class ReceiptService:
    """Business logic for receipt OCR scans, matching and pending drafts."""

    def __init__(
        self,
        documents: DocumentsRepository,
        transactions: TransactionsRepository,
        categories: CategoriesRepository,
        engine: OcrEngine,
        audit: AuditService,
        transaction_service: TransactionService,
    ) -> None:
        self._documents = documents
        self._transactions = transactions
        self._categories = categories
        self._engine = engine
        self._audit = audit
        self._transaction_service = transaction_service

    # ------------------------------------------------------------------ scan

    def scan(self, *, user_id: ObjectId, document_id: ObjectId, request: Request) -> dict[str, Any]:
        """OCR one receipt document, store the parsed fields, suggest matches."""
        document = self._documents.find_by_id_for_user(document_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        if document["metadata"].get("content_type") not in ("image/jpeg", "image/png"):
            # Tesseract reads raster images only; PDFs are archived, not OCRed.
            raise ApiError(
                415,
                ErrorCode.OCR_UNSUPPORTED_TYPE,
                "Only JPEG and PNG receipts can be scanned.",
            )
        if not self._engine.available():
            raise ApiError(
                503,
                ErrorCode.OCR_UNAVAILABLE,
                "OCR is not available on this server (Tesseract is missing).",
            )

        try:
            content = self._documents.open_stream(document_id, user_id)
            result = self._engine.extract(content)
        except OcrDecodeError as exc:
            raise ApiError(
                415, ErrorCode.OCR_UNSUPPORTED_TYPE, "The image could not be decoded."
            ) from exc
        except OcrUnavailableError as exc:
            raise ApiError(
                503, ErrorCode.OCR_UNAVAILABLE, "OCR is not available on this server."
            ) from exc

        text = result.text
        parsed = parse_receipt_text(text)
        confidence = scan_confidence(parsed.field_scores, result.confidence)
        scan = {
            "status": parsed.status,
            "merchant": parsed.merchant,
            "date": parsed.date,
            "amount": format_amount(parsed.amount) if parsed.amount is not None else None,
            "vat": format_amount(parsed.vat) if parsed.vat is not None else None,
            "vat_rate": parsed.vat_rate,
            "confidence": confidence,
            "ocr_confidence": result.confidence,
            "text": text[:MAX_TEXT_LENGTH],
            "scanned_at": utcnow(),
        }
        updated = self._documents.set_scan(document_id, user_id, scan)
        if updated is None:  # pragma: no cover - existed a moment ago
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")

        matches = self._find_matches(user_id, parsed.amount, parsed.date)
        self._audit.log(
            AuditAction.DOCUMENT_SCAN,
            user_id=user_id,
            request=request,
            document_id=str(document_id),
            status=parsed.status,
            confidence=confidence,
            matches=len(matches),
        )
        return receipt_scan_public(updated, scan, matches, self._categories_for(user_id, matches))

    def last_scan(self, *, user_id: ObjectId, document_id: ObjectId) -> dict[str, Any]:
        """The latest stored scan of a document (404 when never scanned)."""
        document = self._documents.find_by_id_for_user(document_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        scan = document["metadata"].get("scan")
        if not scan:
            raise ApiError(404, ErrorCode.NOT_FOUND, "This document has not been scanned yet.")
        matches = []
        amount = scan.get("amount")
        if amount:
            from app.core.money import parse_amount

            matches = self._find_matches(user_id, parse_amount(amount), scan.get("date"))
        return receipt_scan_public(document, scan, matches, self._categories_for(user_id, matches))

    # ----------------------------------------------------------------- attach

    def attach(
        self,
        *,
        user_id: ObjectId,
        document_id: ObjectId,
        transaction_id: ObjectId,
        request: Request,
    ) -> dict[str, Any]:
        """Link a receipt document to one of the user's transactions."""
        document = self._documents.find_by_id_for_user(document_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        if self._transactions.find_by_id_for_user(transaction_id, user_id) is None:
            # Unknown or foreign: same error, no existence leak.
            raise ApiError(404, ErrorCode.NOT_FOUND, "Transaction not found.")

        updated = self._documents.link_transaction(document_id, user_id, transaction_id)
        if updated is None:  # pragma: no cover - existed a moment ago
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        self._audit.log(
            AuditAction.DOCUMENT_ATTACH,
            user_id=user_id,
            request=request,
            document_id=str(document_id),
            transaction_id=str(transaction_id),
        )
        from app.schemas.documents import document_public

        return document_public(updated)

    # ----------------------------------------------------- drafts (Phase 3)

    def create_draft(
        self, *, user_id: ObjectId, document_id: ObjectId, request: Request
    ) -> dict[str, Any]:
        """Freeze the latest scan into a pending draft on the document."""
        document = self._documents.find_by_id_for_user(document_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        metadata = document["metadata"]
        if metadata.get("transaction_id"):
            raise ApiError(
                409, ErrorCode.DOCUMENT_ALREADY_LINKED, "This receipt is already linked."
            )
        draft = metadata.get("draft")
        if draft and draft.get("status") == "pending":
            raise ApiError(409, ErrorCode.RECEIPT_DRAFT_EXISTS, "A pending draft already exists.")
        scan = metadata.get("scan")
        if not scan:
            raise ApiError(
                409, ErrorCode.RECEIPT_DRAFT_NO_SCAN, "Scan the receipt before drafting."
            )
        if not scan.get("amount"):
            raise ApiError(
                409,
                ErrorCode.RECEIPT_DRAFT_NO_AMOUNT,
                "The scan has no parsable amount to draft.",
            )

        draft = {
            "status": "pending",
            "amount": scan["amount"],
            "date": scan.get("date"),
            "note": scan.get("merchant"),
            "created_at": utcnow(),
        }
        updated = self._documents.set_draft(document_id, user_id, draft)
        if updated is None:  # pragma: no cover - existed a moment ago
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        self._audit.log(
            AuditAction.RECEIPT_DRAFT_CREATE,
            user_id=user_id,
            request=request,
            document_id=str(document_id),
            amount=draft["amount"],
        )
        from app.schemas.documents import document_public

        return document_public(updated)

    def confirm_draft(
        self,
        *,
        user_id: ObjectId,
        document_id: ObjectId,
        data: DraftConfirmRequest,
        request: Request,
    ) -> dict[str, Any]:
        """Create the expense transaction from a pending draft and link it.

        Optional body fields override the frozen draft values; everything is
        validated by the regular transaction creation path (category kind,
        account ownership, TND amount rules). The repository flips the draft
        to ``confirmed`` and links the receipt in one atomic update guarded
        on the pending state, so a double submission cannot create two
        transactions.
        """
        document = self._documents.find_by_id_for_user(document_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        metadata = document["metadata"]
        if metadata.get("transaction_id"):
            raise ApiError(
                409, ErrorCode.DOCUMENT_ALREADY_LINKED, "This receipt is already linked."
            )
        draft = metadata.get("draft")
        if not draft or draft.get("status") != "pending":
            raise ApiError(409, ErrorCode.RECEIPT_DRAFT_NOT_FOUND, "No pending draft to confirm.")

        # A transaction requires a date; when neither the scan nor the body
        # provided one the client must send it (422, not a server error).
        date = data.date if data.date is not None else draft.get("date")
        if date is None:
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                "A date is required to confirm this draft.",
            )

        transaction = self._transaction_service.create(
            user_id=user_id,
            request=request,
            data=TransactionCreate(
                type="expense",
                amount=data.amount if data.amount is not None else draft["amount"],
                date=date,
                note=data.note if data.note is not None else draft.get("note"),
                category_id=data.category_id,
                account_id=data.account_id,
            ),
        )
        transaction_id = ObjectId(transaction["id"])

        updated = self._documents.confirm_draft(document_id, user_id, transaction_id)
        if updated is None:  # pragma: no cover - pending guard raced
            raise ApiError(409, ErrorCode.RECEIPT_DRAFT_NOT_FOUND, "No pending draft to confirm.")
        self._audit.log(
            AuditAction.DOCUMENT_ATTACH,
            user_id=user_id,
            request=request,
            document_id=str(document_id),
            transaction_id=str(transaction_id),
        )
        self._audit.log(
            AuditAction.RECEIPT_DRAFT_CONFIRM,
            user_id=user_id,
            request=request,
            document_id=str(document_id),
            transaction_id=str(transaction_id),
            amount=transaction["amount"],
        )
        from app.schemas.documents import document_public

        return {"transaction": transaction, "document": document_public(updated)}

    def discard_draft(
        self, *, user_id: ObjectId, document_id: ObjectId, request: Request
    ) -> dict[str, Any]:
        """Drop the pending draft of a document (the scan result stays)."""
        document = self._documents.find_by_id_for_user(document_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        draft = document["metadata"].get("draft")
        if not draft or draft.get("status") != "pending":
            raise ApiError(409, ErrorCode.RECEIPT_DRAFT_NOT_FOUND, "No pending draft to discard.")

        updated = self._documents.unset_draft(document_id, user_id)
        if updated is None:  # pragma: no cover - pending guard raced
            raise ApiError(409, ErrorCode.RECEIPT_DRAFT_NOT_FOUND, "No pending draft to discard.")
        self._audit.log(
            AuditAction.RECEIPT_DRAFT_DISCARD,
            user_id=user_id,
            request=request,
            document_id=str(document_id),
        )
        from app.schemas.documents import document_public

        return document_public(updated)

    # ---------------------------------------------------------------- helpers

    def _find_matches(
        self, user_id: ObjectId, amount: Any, target_date: Any
    ) -> list[dict[str, Any]]:
        """Expense transactions with the exact same amount, closest date first."""
        if amount is None:
            return []
        tolerance: int = current_app.config["OCR_MATCH_DAYS"]
        date_from = date_to = None
        if target_date is not None:
            date_from = target_date - timedelta(days=tolerance)
            date_to = target_date + timedelta(days=tolerance)
        candidates = self._transactions.list_amount_matches(
            user_id, to_decimal128(amount), date_from=date_from, date_to=date_to
        )
        if target_date is not None:
            candidates.sort(key=lambda tx: abs((tx["date"] - target_date).total_seconds()))
        return candidates[:MAX_MATCHES]

    def _categories_for(
        self, user_id: ObjectId, matches: list[dict[str, Any]]
    ) -> dict[str, dict[str, Any]]:
        """Category documents referenced by the matched transactions."""
        if not matches:
            return {}
        ids = [tx["category_id"] for tx in matches if tx.get("category_id") is not None]
        return self._categories.find_by_ids_for_user(user_id, ids)
