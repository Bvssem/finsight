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
from typing import Any

import gridfs
from bson import ObjectId
from flask import Request, current_app

from app.constants import AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.files import sniff_content_type
from app.repositories.documents import DocumentsRepository
from app.repositories.transactions import TransactionsRepository
from app.schemas.documents import document_public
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

    def list(self, *, user_id: ObjectId, transaction_id: ObjectId | None = None) -> dict[str, Any]:
        documents = self._documents.list_for_user(user_id, transaction_id=transaction_id)
        return {"items": [document_public(document) for document in documents]}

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

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _sanitize_filename(filename: str) -> str:
        """Strip any path component and cap the length."""
        name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
        return name[:100] or "document"
