"""Backfill the Task 11 search fields on existing data.

Documents written before Task 11 (text search) lack the normalized search
copies: ``note_norm`` on transactions and ``metadata.filename_norm`` /
``metadata.tags`` / ``metadata.tags_norm`` / ``metadata.retention`` on
GridFS files. New writes set them automatically; this one-shot script
repairs existing rows so the search endpoints cover the whole history.

Idempotent: rerunning only touches documents whose search copy is missing
or no longer matches. Nothing is deleted; counts are printed at the end.

Usage (defaults follow the backend .env conventions)::

    python scripts/backfill_search_fields.py
    MONGO_URI=mongodb://host:27017 MONGO_DB_NAME=finsight python scripts/backfill_search_fields.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Allow running from any cwd: make the backend package importable.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pymongo import MongoClient

from app.core.text import normalize_text


def backfill_transactions(db) -> int:
    """(Re)compute note_norm on transactions; returns the updated count."""
    updated = 0
    for document in db.transactions.find({}, {"note": 1, "note_norm": 1}):
        expected = normalize_text(document.get("note"))
        if document.get("note_norm") != expected:
            db.transactions.update_one({"_id": document["_id"]}, {"$set": {"note_norm": expected}})
            updated += 1
    return updated


def backfill_documents(db) -> int:
    """Ensure the Task 11 metadata fields exist on GridFS files."""
    updated = 0
    for file_document in db["fs.files"].find({}, {"metadata": 1}):
        metadata = file_document.get("metadata") or {}
        patch: dict[str, object] = {}
        if "filename_norm" not in metadata:
            patch["metadata.filename_norm"] = normalize_text(metadata.get("filename", ""))
        if "tags" not in metadata:
            patch["metadata.tags"] = []
        if "tags_norm" not in metadata:
            patch["metadata.tags_norm"] = [
                normalize_text(tag) for tag in (metadata.get("tags") or [])
            ]
        if "retention" not in metadata:
            patch["metadata.retention"] = False
        if patch:
            db["fs.files"].update_one({"_id": file_document["_id"]}, {"$set": patch})
            updated += 1
    return updated


def main() -> int:
    uri = os.environ.get("MONGO_URI", "mongodb://127.0.0.1:27017")
    db_name = os.environ.get("MONGO_DB_NAME", "finsight")
    if not db_name.startswith("finsight"):
        print(f"Refusing to run against unexpected database {db_name!r}.", file=sys.stderr)
        return 2

    client = MongoClient(uri)
    try:
        transactions = backfill_transactions(client[db_name])
        documents = backfill_documents(client[db_name])
    finally:
        client.close()
    print(f"note_norm refreshed on {transactions} transaction(s).")
    print(f"Task 11 metadata added to {documents} document(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
