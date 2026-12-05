"""User repository."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo.results import UpdateResult

from app.core.tokens import utcnow
from app.repositories.base import BaseRepository


class UsersRepository(BaseRepository):
    """Persistence for the ``users`` collection."""

    collection_name = "users"

    def insert(self, document: dict[str, Any]) -> dict[str, Any]:
        """Insert a new user document and return it (with _id set)."""
        result = self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def find_by_email(self, email: str) -> dict[str, Any] | None:
        return self._collection.find_one({"email": email})

    def find_by_id(self, user_id: ObjectId) -> dict[str, Any] | None:
        return self._collection.find_one({"_id": user_id})

    def email_exists(self, email: str) -> bool:
        return self._collection.find_one({"email": email}, {"_id": 1}) is not None

    def reset_login_failures(self, user_id: ObjectId) -> None:
        """Clear failure counters after a successful login."""
        self._update(user_id, {"failed_login_attempts": 0, "locked_until": None})

    def record_failed_login(
        self, user_id: ObjectId, attempts: int, locked_until: datetime | None
    ) -> None:
        """Persist the incremented failure count and optional lockout expiry."""
        self._update(user_id, {"failed_login_attempts": attempts, "locked_until": locked_until})

    def update_full_name(self, user_id: ObjectId, full_name: str) -> dict[str, Any] | None:
        """Rename the user; returns the updated document (None if gone)."""
        return self._collection.find_one_and_update(
            {"_id": user_id},
            {"$set": {"full_name": full_name}, "$inc": {"version": 1}},
            return_document=True,
        )

    def update_password(self, user_id: ObjectId, password_hash: str) -> dict[str, Any] | None:
        """Store a new argon2id hash; returns the updated document (None if gone)."""
        return self._collection.find_one_and_update(
            {"_id": user_id},
            {"$set": {"password_hash": password_hash}, "$inc": {"version": 1}},
            return_document=True,
        )

    def _update(self, user_id: ObjectId, fields: dict[str, Any]) -> UpdateResult:
        """Update fields, bumping the document version (server-side versioning)."""
        return self._collection.update_one(
            {"_id": user_id},
            {"$set": {**fields, "updated_at": utcnow()}, "$inc": {"version": 1}},
        )

    # ------------------------------------------------- admin console (Sprint 8)

    def list_users(
        self, *, page: int = 1, page_size: int = 20, q: str | None = None
    ) -> tuple[list[dict[str, Any]], int]:
        """Newest-registered users first, with an optional email/full-name search.

        The search term is regex-escaped and applied as a case-insensitive
        substring, so user input is never interpreted as a pattern.
        """
        query: dict[str, Any] = {}
        if q:
            pattern = re.escape(q.strip())
            query["$or"] = [
                {"email": {"$regex": pattern, "$options": "i"}},
                {"full_name": {"$regex": pattern, "$options": "i"}},
            ]
        total = self._collection.count_documents(query)
        documents = list(
            self._collection.find(query)
            .sort("created_at", -1)
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
        return documents, total

    def count_all(self) -> int:
        return self._collection.count_documents({})

    def count_admins(self) -> int:
        return self._collection.count_documents({"role": "admin"})

    def count_active(self) -> int:
        return self._collection.count_documents({"is_active": True})

    def count_new_since(self, since: datetime) -> int:
        return self._collection.count_documents({"created_at": {"$gte": since}})

    def set_role(self, user_id: ObjectId, role: str) -> dict[str, Any] | None:
        """Change the role; returns the updated document (None if gone)."""
        return self._collection.find_one_and_update(
            {"_id": user_id},
            {"$set": {"role": role}, "$inc": {"version": 1}},
            return_document=True,
        )

    def set_active(self, user_id: ObjectId, is_active: bool) -> dict[str, Any] | None:
        """Enable/disable the account; returns the updated document (None if gone)."""
        return self._collection.find_one_and_update(
            {"_id": user_id},
            {"$set": {"is_active": is_active}, "$inc": {"version": 1}},
            return_document=True,
        )

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_by_id(self, user_id: ObjectId) -> bool:
        """Delete the account itself (last step of the deletion cascade)."""
        result = self._collection.delete_one({"_id": user_id})
        return result.deleted_count == 1
