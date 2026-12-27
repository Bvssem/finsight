"""Document service: GridFS archive for receipts and attachments.

Security rules:
  * the content type is decided by magic-byte sniffing, never by the
    client-declared MIME type (no renamed executables / polyglots);
  * only JPEG, PNG and PDF are accepted;
  * the size is capped by ``DOCUMENT_MAX_FILE_BYTES`` (checked on the real
    payload length, after decoding);
  * every read/delete is scoped by ``metadata.user_id`` (IDOR → 404).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import math
from typing import Any

import gridfs
from bson import ObjectId
from flask import Request, current_app

from app.constants import DOCUMENT_MAX_TAGS, AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.files import sniff_content_type
from app.core.text import normalize_text
from app.repositories.documents import DocumentsRepository
from app.repositories.transactions import TransactionsRepository
from app.schemas.documents import DocumentListQuery, document_public
from app.services.audit_service import AuditService

#: Magic signature -> canonical type (subset of sniff_content_type results).
_ALLOWED_SNIFFED: dict[str, str] = {
    "image/jpeg": "image/jpeg",
    "image/png": "image/png",
    "application/pdf": "application/pdf",
}


class DocumentsService:
    """Business logic for user documents (receipts, attachments)."""

    def __init__(
        self,
        documents: DocumentsRepository,
        transactions: TransactionsRepository,
        audit: AuditService,
    ) -> None:
        self._documents = documents
        self._transactions = transactions
        self._audit = audit

    # ------------------------------------------------------------------ upload

    def upload(
        self,
        *,
        user_id: ObjectId,
        filename: str,
        data: bytes,
        transaction_id: ObjectId | None,
        request: Request,
    ) -> dict[str, Any]:
        """Validate and store one document; returns its metadata."""
        if not data:
            raise ApiError(422, ErrorCode.DOCUMENT_INVALID_TYPE, "The file is empty.")

        max_bytes = current_app.config["DOCUMENT_MAX_FILE_BYTES"]
        if len(data) > max_bytes:
            raise ApiError(
                413,
                ErrorCode.DOCUMENT_TOO_LARGE,
                f"Documents must not exceed {max_bytes // (1024 * 1024)} MiB.",
            )

        sniffed = sniff_content_type(data)
        content_type = _ALLOWED_SNIFFED.get(sniffed or "")
        if content_type is None:
            raise ApiError(
                415,
                ErrorCode.DOCUMENT_INVALID_TYPE,
                "Only JPEG, PNG and PDF documents are accepted.",
            )

        if transaction_id is not None and (
            self._transactions.find_by_id_for_user(transaction_id, user_id) is None
        ):
            raise ApiError(404, ErrorCode.NOT_FOUND, "Transaction not found.")

        safe_name = self._sanitize_filename(filename)
        metadata = {
            "user_id": user_id,
            "filename": safe_name,
            "content_type": content_type,
            "sha256": hashlib.sha256(data).hexdigest(),
            "transaction_id": transaction_id,
        }
        stored = self._documents.upload(
            data, filename=safe_name, metadata=metadata, content_type=content_type
        )
        self._audit.log(
            AuditAction.DOCUMENT_UPLOAD,
            user_id=user_id,
            request=request,
            document_id=str(stored["_id"]),
            content_type=content_type,
            size=len(data),
            transaction_id=str(transaction_id) if transaction_id else None,
        )
        return document_public(stored)

    def upload_base64(
        self,
        *,
        user_id: ObjectId,
        filename: str,
        content_base64: str,
        transaction_id: ObjectId | None,
        request: Request,
    ) -> dict[str, Any]:
        """JSON variant for the mobile app (``expo-image-picker`` base64)."""
        try:
            data = base64.b64decode(content_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ApiError(
                400, ErrorCode.BAD_REQUEST, "content_base64 is not valid base64."
            ) from exc
        return self.upload(
            user_id=user_id,
            filename=filename,
            data=data,
            transaction_id=transaction_id,
            request=request,
        )

    # -------------------------------------------------------------------- read

    def list(self, *, user_id: ObjectId, query: DocumentListQuery) -> dict[str, Any]:
        """Paginated, filterable list of the user's documents (Task 11).

        ``q`` searches the filename AND the tags (case- and accent-insensitive);
        ``tags`` keeps only documents carrying ALL listed tags; ``retention``
        filters on the flag. Every path is scoped by ``metadata.user_id``.
        """
        page_size = min(query.page_size, current_app.config["DOCUMENTS_MAX_PAGE_SIZE"])
        tag_filter = [normalize_text(tag) for tag in query.tags.split(",")] if query.tags else None
        documents, total = self._documents.list_for_user(
            user_id,
            transaction_id=ObjectId(query.transaction_id) if query.transaction_id else None,
            q=query.q,
            tags=[tag for tag in (tag_filter or []) if tag],
            retention=query.retention,
            page=query.page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
        return {
            "items": [document_public(document) for document in documents],
            "page": query.page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
        }

    def get(self, *, user_id: ObjectId, document_id: ObjectId) -> dict[str, Any]:
        document = self._documents.find_by_id_for_user(document_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        return document_public(document)

    def open_content(
        self, *, user_id: ObjectId, document_id: ObjectId
    ) -> tuple[bytes, dict[str, Any]]:
        """Full content + metadata for one user-owned document (download)."""
        document = self._documents.find_by_id_for_user(document_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        try:
            content = self._documents.open_stream(document_id, user_id)
        except gridfs.errors.NoFile as exc:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.") from exc
        return content, document_public(document)

    # ------------------------------------------------------------------ delete

    def delete(self, *, user_id: ObjectId, document_id: ObjectId, request: Request) -> None:
        document = self._documents.find_by_id_for_user(document_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        self._documents.delete_for_user(document_id, user_id)
        self._audit.log(
            AuditAction.DOCUMENT_DELETE,
            user_id=user_id,
            request=request,
            document_id=str(document_id),
        )

    # ------------------------------------------------- tags + retention (Task 11)

    def add_tag(
        self, *, user_id: ObjectId, document_id: ObjectId, tag: str, request: Request
    ) -> dict[str, Any]:
        """Add one tag to a user-owned document (idempotent on duplicates).

        Adding a tag whose normalized form already exists is a no-op that
        returns the unchanged document (e.g. "Facture" then "facture").
        """
        document = self._documents.find_by_id_for_user(document_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")

        metadata = document.get("metadata") or {}
        existing_norms = set(metadata.get("tags_norm") or [])
        tag_norm = normalize_text(tag)
        if tag_norm is None:
            # Non-blank per the schema, but normalizes to nothing (e.g. lone
            # combining marks): it could never be searched back.
            raise ApiError(422, ErrorCode.VALIDATION_ERROR, "The tag has no searchable text.")
        if tag_norm in existing_norms:
            return document_public(document)  # idempotent add

        if len(existing_norms) >= DOCUMENT_MAX_TAGS:
            raise ApiError(
                422,
                ErrorCode.DOCUMENT_TAG_LIMIT,
                f"A document carries at most {DOCUMENT_MAX_TAGS} tags.",
            )

        updated = self._documents.add_tag(document_id, user_id, tag, tag_norm)
        if updated is None:  # pragma: no cover - existed a moment ago
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        self._audit.log(
            AuditAction.DOCUMENT_TAG_ADD,
            user_id=user_id,
            request=request,
            document_id=str(document_id),
            tags_count=len((updated.get("metadata") or {}).get("tags") or []),
        )
        return document_public(updated)

    def remove_tag(
        self, *, user_id: ObjectId, document_id: ObjectId, tag: str, request: Request
    ) -> dict[str, Any]:
        """Remove one tag (matched case- and accent-insensitively).

        Removing a tag the document does not carry is a 404
        (``document_tag_not_found``); an unknown or foreign document is the
        same ``not_found`` as everywhere else (no existence leak).
        """
        document = self._documents.find_by_id_for_user(document_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")

        metadata = document.get("metadata") or {}
        tag_norm = normalize_text(tag)
        if tag_norm not in set(metadata.get("tags_norm") or []):
            raise ApiError(404, ErrorCode.DOCUMENT_TAG_NOT_FOUND, "Tag not found.")

        # Find the ORIGINAL spelling whose normalized form matches, so the
        # display array and the search array stay in lockstep.
        originals = metadata.get("tags") or []
        original = next(
            (stored for stored in originals if normalize_text(stored) == tag_norm),
            tag,
        )
        updated = self._documents.remove_tag(document_id, user_id, original, tag_norm or "")
        if updated is None:  # pragma: no cover - existed a moment ago
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        self._audit.log(
            AuditAction.DOCUMENT_TAG_REMOVE,
            user_id=user_id,
            request=request,
            document_id=str(document_id),
            tags_count=len((updated.get("metadata") or {}).get("tags") or []),
        )
        return document_public(updated)

    def update_retention(
        self, *, user_id: ObjectId, document_id: ObjectId, retention: bool, request: Request
    ) -> dict[str, Any]:
        """Set or clear the retention flag on a user-owned document."""
        document = self._documents.find_by_id_for_user(document_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        if bool((document.get("metadata") or {}).get("retention") or False) == retention:
            return document_public(document)  # no-op keeps the metadata
        updated = self._documents.set_retention(document_id, user_id, retention)
        if updated is None:  # pragma: no cover - existed a moment ago
            raise ApiError(404, ErrorCode.NOT_FOUND, "Document not found.")
        self._audit.log(
            AuditAction.DOCUMENT_RETENTION_UPDATE,
            user_id=user_id,
            request=request,
            document_id=str(document_id),
            retention=retention,
        )
        return document_public(updated)

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _sanitize_filename(filename: str) -> str:
        """Strip any path component and cap the length."""
        name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
        return name[:100] or "document"
