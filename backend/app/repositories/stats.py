"""Statistics repository — read-only aggregations over ``transactions``.

Every pipeline matches on ``user_id`` (IDOR protection), so another user's
documents can never leak into a summary. Amounts are summed as BSON
Decimal128 by MongoDB, preserving the exact 3-decimal TND scale.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import ObjectId

from app.repositories.base import BaseRepository


class StatsRepository(BaseRepository):
    """Aggregation queries backing the dashboard."""

    collection_name = "transactions"

    def _window(self, user_id: ObjectId, date_from: datetime, date_to: datetime) -> dict[str, Any]:
        return {
            "user_id": user_id,
            "date": {"$gte": date_from, "$lt": date_to},
        }

    def totals_by_type(
        self, user_id: ObjectId, date_from: datetime, date_to: datetime
    ) -> list[dict[str, Any]]:
        """``[{"_id": "income", "total": Decimal128, "count": n}, …]``."""
        return list(
            self._collection.aggregate(
                [
                    {"$match": self._window(user_id, date_from, date_to)},
                    {
                        "$group": {
                            "_id": "$type",
                            "total": {"$sum": "$amount"},
                            "count": {"$sum": 1},
                        }
                    },
                ]
            )
        )

    def totals_by_category(
        self, user_id: ObjectId, date_from: datetime, date_to: datetime
    ) -> list[dict[str, Any]]:
        """``[{"_id": {"type": …, "category_id": …}, "total": …, "count": n}, …]``."""
        return list(
            self._collection.aggregate(
                [
                    {"$match": self._window(user_id, date_from, date_to)},
                    {
                        "$group": {
                            "_id": {"type": "$type", "category_id": "$category_id"},
                            "total": {"$sum": "$amount"},
                            "count": {"$sum": 1},
                        }
                    },
                ]
            )
        )

    def totals_by_month(
        self, user_id: ObjectId, date_from: datetime, date_to: datetime
    ) -> list[dict[str, Any]]:
        """``[{"_id": {"year": …, "month": …, "type": …}, "total": …}, …]`` (UTC)."""
        return list(
            self._collection.aggregate(
                [
                    {"$match": self._window(user_id, date_from, date_to)},
                    {
                        "$group": {
                            "_id": {
                                "year": {"$year": "$date"},
                                "month": {"$month": "$date"},
                                "type": "$type",
                            },
                            "total": {"$sum": "$amount"},
                        }
                    },
                ]
            )
        )

    def flows_for_account(self, user_id: ObjectId, account_id: ObjectId) -> list[dict[str, Any]]:
        """Income/expense totals of ALL transactions linked to one account.

        ``[{"_id": "income", "total": Decimal128}, …]`` — no date window: an
        account balance covers the account's whole history.
        """
        return list(
            self._collection.aggregate(
                [
                    {"$match": {"user_id": user_id, "account_id": account_id}},
                    {
                        "$group": {
                            "_id": "$type",
                            "total": {"$sum": "$amount"},
                        }
                    },
                ]
            )
        )

    def flows_by_account(
        self, user_id: ObjectId, account_ids: list[ObjectId]
    ) -> list[dict[str, Any]]:
        """Income/expense totals grouped by account (one query for lists).

        ``[{"_id": {"account_id": …, "type": …}, "total": Decimal128}, …]``.
        """
        if not account_ids:
            return []
        return list(
            self._collection.aggregate(
                [
                    {
                        "$match": {
                            "user_id": user_id,
                            "account_id": {"$in": account_ids, "$ne": None},
                        }
                    },
                    {
                        "$group": {
                            "_id": {"account_id": "$account_id", "type": "$type"},
                            "total": {"$sum": "$amount"},
                        }
                    },
                ]
            )
        )
