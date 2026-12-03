"""Document schemas (GridFS archive: receipts and attachments).

Documents are binary files stored in GridFS with user-scoped metadata
(``metadata.user_id``): every read, list and delete filters on it — the
storage layer has no unscoped accessor (IDOR protection by construction).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.schemas.categories import _validate_object_id


class DocumentUploadJson(BaseModel):
    """Payload for POST /documents with a JSON body (base64, mobile app).

    The multipart variant (uploaded file) is the primary path; the JSON
    variant matches ``expo-image-picker`` which returns base64 directly.
    """

    filename: str = Field(min_length=1, max_length=100)
    content_base64: str = Field(min_length=8)
    transaction_id: str | None = None

    @field_validator("transaction_id")
    @classmethod
    def _valid_transaction_id(cls, value: str | None) -> str | None:
        return _validate_object_id(value)


class DocumentListQuery(BaseModel):
    """Validated query parameters for GET /documents."""

    transaction_id: str | None = None

    @field_validator("transaction_id")
    @classmethod
    def _valid_transaction_id(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        return _validate_object_id(value)


class DocumentPublic(BaseModel):
    """Document metadata in API responses (content fetched separately)."""

    id: str
    filename: str
    content_type: str
    size: int
    sha256: str
    transaction_id: str | None = None
    uploaded_at: datetime


def document_public(file_document: dict[str, Any]) -> dict[str, Any]:
    """Serialize a GridFS ``fs.files`` document."""
    metadata = file_document.get("metadata") or {}
    return DocumentPublic(
        id=str(file_document["_id"]),
        filename=metadata.get("filename", "document"),
        content_type=metadata.get("content_type", "application/octet-stream"),
        size=int(file_document.get("length", 0)),
        sha256=metadata.get("sha256", ""),
        transaction_id=str(metadata["transaction_id"]) if metadata.get("transaction_id") else None,
        uploaded_at=file_document["uploadDate"],
    ).model_dump(mode="json")
