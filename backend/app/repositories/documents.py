"""Document repository (GridFS).

Files live in the ``fs`` bucket (``fs.files`` + ``fs.chunks``). Every
operation filters on ``metadata.user_id`` — there is NO unscoped accessor,
so one user can never read or delete another user's documents (IDOR
protection by construction, defense in depth with the service checks).
"""

from __future__ import annotations

from typing import Any

import gridfs
from bson import ObjectId
from pymongo.database import Database

from app.core.text import contains_pattern, normalize_text
from app.core.tokens import utcnow
from app.repositories.base import BaseRepository


class DocumentsRepository(BaseRepository):
    """Persistence + streaming for the GridFS ``fs`` bucket.

    Task 11 metadata: ``metadata.tags`` / ``metadata.tags_norm`` (original
    and normalized tag arrays, kept in lockstep) and ``metadata.retention``
    (bool). ``metadata.filename_norm`` is the normalized filename. Every
    operation below filters on ``metadata.user_id``.
    """

    #: Not a regular collection: the fs.files collection is managed by GridFS.
    collection_name = "fs.files"

    def __init__(self, db: Database) -> None:
        super().__init__(db)
        self._bucket = gridfs.GridFSBucket(db, bucket_name="fs")

    # ------------------------------------------------------------------ write

    def upload(
        self,
        data: bytes,
        *,
        filename: str,
        metadata: dict[str, Any],
        content_type: str,
    ) -> dict[str, Any]:
        """Store one file and return its ``fs.files`` document."""
        # Search-friendly copies: normalized filename plus empty tag arrays
        # so every document has the Task 11 fields from birth (legacy files
        # are backfilled by scripts/backfill_search_fields.py).
        metadata = {
            "filename_norm": normalize_text(filename),
            "tags": [],
            "tags_norm": [],
            "retention": False,
            **metadata,
        }
        file_id = self._bucket.upload_from_stream(
            filename, data, metadata={"contentType": content_type, **metadata}
        )
        return self.find_by_id_for_user(file_id, metadata["user_id"]) or {
            "_id": file_id,
            "length": len(data),
            "uploadDate": metadata.get("uploaded_at"),
            "metadata": metadata,
        }

    # ------------------------------------------------------------------ read

    def find_by_id_for_user(
        self, document_id: ObjectId, user_id: ObjectId
    ) -> dict[str, Any] | None:
        """The ``fs.files`` document, only when it belongs to the user."""
        return self._collection.find_one({"_id": document_id, "metadata.user_id": user_id})

    def list_for_user(
        self,
        user_id: ObjectId,
        *,
        transaction_id: ObjectId | None = None,
        q: str | None = None,
        tags: list[str] | None = None,
        retention: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        """The user's documents, newest first, paginated and filterable.

        Args:
            transaction_id: only documents linked to this transaction.
            q: substring search over the filename AND the tags, case- and
                accent-insensitive (matched against the normalized copies).
            tags: normalized tags the document must have ALL of (AND).
            retention: True → only retention-flagged; False → only unflagged
                (missing flag counts as False).

        Returns:
            ``(documents, total_matching)`` for the page metadata.
        """
        query: dict[str, Any] = {"metadata.user_id": user_id}
        if transaction_id is not None:
            query["metadata.transaction_id"] = transaction_id
        if q:
            pattern = {"$regex": contains_pattern(q)}
            query["$or"] = [
                {"metadata.filename_norm": pattern},
                {"metadata.tags_norm": pattern},
            ]
        if tags:
            query["metadata.tags_norm"] = {"$all": sorted(tags)}
        if retention is not None:
            query["metadata.retention"] = True if retention else {"$ne": True}
        total = self._collection.count_documents(query)
        documents = list(
            self._collection.find(query)
            .sort([("uploadDate", -1), ("_id", -1)])
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
        return documents, total

    def open_stream(self, document_id: ObjectId, user_id: ObjectId) -> bytes:
        """Read the full content of one user-owned document.

        Raises:
            gridfs.errors.NoFile: when the id does not exist or belongs to
                another user (the service layer maps this to a 404).
        """
        # Ownership is re-checked on the files collection first: GridFS's
        # open_download_stream with an id alone would ignore ownership.
        if self.find_by_id_for_user(document_id, user_id) is None:
            raise gridfs.errors.NoFile(f"no document {document_id} for this user")
        return self._bucket.open_download_stream(document_id).read()

    # ----------------------------------------------------------------- delete

    def delete_for_user(self, document_id: ObjectId, user_id: ObjectId) -> bool:
        """Delete a user-owned document from the bucket (files + chunks)."""
        if self.find_by_id_for_user(document_id, user_id) is None:
            return False
        self._bucket.delete(document_id)
        return True

    # ------------------------------------------------------ scan + link (Sprint 6)

    def set_scan(
        self, document_id: ObjectId, user_id: ObjectId, scan: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Store the latest OCR scan result in the document metadata."""
        return self._collection.find_one_and_update(
            {"_id": document_id, "metadata.user_id": user_id},
            {"$set": {"metadata.scan": scan}},
            return_document=True,
        )

    def link_transaction(
        self, document_id: ObjectId, user_id: ObjectId, transaction_id: ObjectId
    ) -> dict[str, Any] | None:
        """Attach the document to one of the user's transactions."""
        return self._collection.find_one_and_update(
            {"_id": document_id, "metadata.user_id": user_id},
            {"$set": {"metadata.transaction_id": transaction_id}},
            return_document=True,
        )

    # ------------------------------------------- tags + retention (Task 11)

    def add_tag(
        self, document_id: ObjectId, user_id: ObjectId, tag: str, tag_norm: str
    ) -> dict[str, Any] | None:
        """Add one tag (original + normalized copies are kept in lockstep).

        The caller has already verified ``tag_norm`` is not present;
        ``$addToSet`` on both arrays is the race-safe backstop.
        """
        return self._collection.find_one_and_update(
            {"_id": document_id, "metadata.user_id": user_id},
            {"$addToSet": {"metadata.tags": tag, "metadata.tags_norm": tag_norm}},
            return_document=True,
        )

    def remove_tag(
        self, document_id: ObjectId, user_id: ObjectId, tag: str, tag_norm: str
    ) -> dict[str, Any] | None:
        """Remove one tag — the exact original plus its normalized copy.

        ``tag`` is the original spelling stored in ``metadata.tags`` (found by
        the service via its normalized form, so removing "facture" also
        removes a tag stored as "Facture"); ``tag_norm`` is its search copy.
        """
        return self._collection.find_one_and_update(
            {"_id": document_id, "metadata.user_id": user_id},
            {"$pull": {"metadata.tags": tag, "metadata.tags_norm": tag_norm}},
            return_document=True,
        )

    def set_retention(
        self, document_id: ObjectId, user_id: ObjectId, retention: bool
    ) -> dict[str, Any] | None:
        """Set or clear the retention flag."""
        return self._collection.find_one_and_update(
            {"_id": document_id, "metadata.user_id": user_id},
            {"$set": {"metadata.retention": retention}},
            return_document=True,
        )

    # ------------------------------------------------ drafts (Phase 3)

    def set_draft(
        self, document_id: ObjectId, user_id: ObjectId, draft: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Store a pending draft in the document metadata."""
        return self._collection.find_one_and_update(
            {"_id": document_id, "metadata.user_id": user_id},
            {"$set": {"metadata.draft": draft}},
            return_document=True,
        )

    def confirm_draft(
        self, document_id: ObjectId, user_id: ObjectId, transaction_id: ObjectId
    ) -> dict[str, Any] | None:
        """Flip a PENDING draft to confirmed and link its transaction.

        The update is guarded on ``metadata.draft.status == "pending"`` so a
        double submission (or a discard racing a confirm) can never link a
        second transaction: the loser sees ``None``.
        """
        return self._collection.find_one_and_update(
            {
                "_id": document_id,
                "metadata.user_id": user_id,
                "metadata.draft.status": "pending",
            },
            {
                "$set": {
                    "metadata.transaction_id": transaction_id,
                    "metadata.draft.status": "confirmed",
                    "metadata.draft.transaction_id": transaction_id,
                    "metadata.draft.confirmed_at": utcnow(),
                }
            },
            return_document=True,
        )

    def unset_draft(self, document_id: ObjectId, user_id: ObjectId) -> dict[str, Any] | None:
        """Remove the PENDING draft (guarded the same way as confirm)."""
        return self._collection.find_one_and_update(
            {
                "_id": document_id,
                "metadata.user_id": user_id,
                "metadata.draft.status": "pending",
            },
            {"$unset": {"metadata.draft": ""}},
            return_document=True,
        )

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Delete every user-owned document from the bucket (files + chunks)."""
        file_ids = [
            doc["_id"] for doc in self._collection.find({"metadata.user_id": user_id}, {"_id": 1})
        ]
        for file_id in file_ids:
            self._bucket.delete(file_id)
        return len(file_ids)

    def export_all_for_user(self, user_id: ObjectId) -> list[dict[str, Any]]:
        """``fs.files`` metadata for the data export.

        Binary contents are deliberately NOT embedded (they can be huge);
        each file remains individually downloadable through the existing
        endpoints while the account exists. The export records what was
        stored: filename, size, content type, scan results and links.
        """
        return list(self._collection.find({"metadata.user_id": user_id}).sort("uploadDate", 1))
