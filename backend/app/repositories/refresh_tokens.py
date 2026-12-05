"""Refresh token repository (server-side revocation list)."""

from __future__ import annotations

from typing import Any

from bson import ObjectId

from app.core.tokens import utcnow
from app.repositories.base import BaseRepository


class RefreshTokensRepository(BaseRepository):
    """Persistence for the ``refresh_tokens`` collection.

    Only SHA-256 fingerprints of refresh tokens are stored. A token belongs
    to a *family* (the jti of the first token of the session); rotation
    revokes the old record and links it to its replacement. Reuse of a
    revoked token is treated as theft (see AuthService.refresh).
    """

    collection_name = "refresh_tokens"

    def create(self, record: dict[str, Any]) -> None:
        self._collection.insert_one(record)

    def find_by_hash(self, token_hash: str) -> dict[str, Any] | None:
        return self._collection.find_one({"token_hash": token_hash})

    def revoke(self, token_hash: str, *, replaced_by: str | None = None) -> bool:
        """Revoke a single active token; returns True when it was active."""
        result = self._collection.update_one(
            {"token_hash": token_hash, "revoked": False},
            {"$set": {"revoked": True, "revoked_at": utcnow(), "replaced_by": replaced_by}},
        )
        return result.modified_count == 1

    def revoke_all_for_user(self, user_id: ObjectId) -> int:
        """Revoke every active refresh token of a user; returns the count."""
        result = self._collection.update_many(
            {"user_id": user_id, "revoked": False},
            {"$set": {"revoked": True, "revoked_at": utcnow()}},
        )
        return result.modified_count

    def rotate(self, old_token_hash: str, new_record: dict[str, Any]) -> None:
        """Revoke the presented token and persist its replacement.

        Two operations without a transaction (standalone MongoDB deployments
        do not provide multi-document transactions). The failure window is
        one extra valid refresh token, which expiry bounds to 7 days.
        """
        self.revoke(old_token_hash, replaced_by=new_record["jti"])
        self.create(new_record)

    # -------------------------------------------- account lifecycle (Phase 2)

    def delete_all_for_user(self, user_id: ObjectId) -> int:
        """Physically delete every token of the user (account deletion).

        Unlike :meth:`revoke_all_for_user` the rows are removed, not flagged:
        the account itself is being deleted, so nothing may remain that
        could ever be replayed or brute-forced. Credentials are never part
        of the data export.
        """
        result = self._collection.delete_many({"user_id": user_id})
        return int(result.deleted_count)
