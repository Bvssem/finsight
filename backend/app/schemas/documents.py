"""Document schemas (GridFS archive: receipts and attachments).

Documents are binary files stored in GridFS with user-scoped metadata
(``metadata.user_id``): every read, list and delete filters on it — the
storage layer has no unscoped accessor (IDOR protection by construction).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.constants import DOCUMENT_MAX_TAGS, DOCUMENT_TAG_MAX_LENGTH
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
    """Validated query parameters for GET /documents (Task 11 filters)."""

    transaction_id: str | None = None
    q: str | None = Field(default=None, max_length=200)
    tags: str | None = None
    retention: bool | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @field_validator("transaction_id")
    @classmethod
    def _valid_transaction_id(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        return _validate_object_id(value)

    @field_validator("q")
    @classmethod
    def _clean_q(cls, value: str | None) -> str | None:
        """Blank search means no filter (never a 422)."""
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("tags")
    @classmethod
    def _clean_tags(cls, value: str | None) -> str | None:
        """Comma-separated tag filter; blank entries are dropped."""
        if value is None:
            return None
        parts = [part.strip() for part in value.split(",")]
        cleaned = [part for part in parts if part]
        if not cleaned:
            return None
        if len(cleaned) > DOCUMENT_MAX_TAGS:
            raise ValueError("at most 20 tags can be filtered at once")
        return ",".join(cleaned)


class DocumentTagAdd(BaseModel):
    """Payload for POST /documents/<id>/tags."""

    tag: str = Field(min_length=1, max_length=DOCUMENT_TAG_MAX_LENGTH)

    @field_validator("tag")
    @classmethod
    def _clean_tag(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("the tag must not be blank")
        return cleaned


class DocumentUpdate(BaseModel):
    """Payload for PATCH /documents/<id> — at least one field required.

    Currently only the retention flag is editable (Task 11); the file
    itself is immutable.
    """

    retention: bool | None = None

    @model_validator(mode="after")
    def _require_one_field(self) -> DocumentUpdate:
        if not self.model_fields_set:
            raise ValueError("at least one field is required")
        return self


class DocumentPublic(BaseModel):
    """Document metadata in API responses (content fetched separately)."""

    id: str
    filename: str
    content_type: str
    size: int
    sha256: str
    transaction_id: str | None = None
    tags: list[str] = Field(default_factory=list)
    retention: bool = False
    uploaded_at: datetime
    draft: DraftPublic | None = None


class DraftPublic(BaseModel):
    """Pending (or confirmed) receipt draft stored on a document (Phase 3).

    A draft freezes the parsed scan fields on the receipt document itself —
    it is NOT a transaction: statistics, budgets and ML never see it until
    the user confirms, at which point ``transaction_id`` is set.
    """

    status: Literal["pending", "confirmed"]
    amount: str
    date: datetime | None = None
    note: str | None = None
    created_at: datetime
    transaction_id: str | None = None
    confirmed_at: datetime | None = None


def _draft_model(file_document: dict[str, Any]) -> DraftPublic | None:
    """``metadata.draft`` as a model (None when the document has no draft)."""
    draft = (file_document.get("metadata") or {}).get("draft")
    if not draft:
        return None
    return DraftPublic(
        status=draft["status"],
        amount=draft["amount"],
        date=draft.get("date"),
        note=draft.get("note"),
        created_at=draft["created_at"],
        transaction_id=str(draft["transaction_id"]) if draft.get("transaction_id") else None,
        confirmed_at=draft.get("confirmed_at"),
    )


def draft_public(file_document: dict[str, Any]) -> dict[str, Any] | None:
    """Serialize ``metadata.draft`` (None when the document has no draft)."""
    model = _draft_model(file_document)
    return model.model_dump(mode="json") if model is not None else None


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
        tags=list(metadata.get("tags") or []),
        retention=bool(metadata.get("retention") or False),
        uploaded_at=file_document["uploadDate"],
        draft=_draft_model(file_document),
    ).model_dump(mode="json")
