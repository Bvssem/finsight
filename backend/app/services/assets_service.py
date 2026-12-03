"""Asset service (Sprint 7): immobilisations with linear depreciation.

Depreciation is never stored: the summary and the schedule are recomputed
from the asset's definition, using the French "linéaire" method with
day-based prorata (365-day years). The last schedule row absorbs rounding so
the schedule always ends exactly at the salvage value.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from bson import ObjectId
from flask import Request

from app.constants import AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.money import TND_SCALE, format_amount, from_decimal128, to_decimal128
from app.core.tokens import utcnow
from app.repositories.assets import AssetsRepository
from app.schemas.accounting import AssetCreate, asset_public
from app.services.audit_service import AuditService

ZERO = Decimal("0.000")

#: Depreciation years are modeled as 365-day periods (linéaire convention).
_YEAR_DAYS = 365


class AssetsService:
    """Business logic for fixed assets (immobilisations)."""

    def __init__(self, assets: AssetsRepository, audit: AuditService) -> None:
        self._assets = assets
        self._audit = audit

    # --------------------------------------------------------------- create

    def create(
        self, *, user_id: ObjectId, payload: AssetCreate, request: Request
    ) -> dict[str, Any]:
        if self._assets.name_exists_for_user(user_id, payload.name):
            raise ApiError(409, ErrorCode.ASSET_NAME_TAKEN, "An asset already has this name.")
        purchase_value = payload.purchase_value
        salvage = payload.salvage_value if payload.salvage_value is not None else ZERO
        if purchase_value <= ZERO or salvage < ZERO or salvage >= purchase_value:
            raise ApiError(
                422,
                ErrorCode.ASSET_VALUE_INVALID,
                "purchase_value must be positive and salvage_value in [0, purchase_value).",
            )
        now = utcnow()
        document = {
            "user_id": user_id,
            "name": payload.name,
            "description": payload.description,
            "purchase_value": to_decimal128(purchase_value),
            "salvage_value": to_decimal128(salvage),
            "purchase_date": payload.purchase_date,
            "useful_years": payload.useful_years,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        inserted = self._assets.insert(document)
        self._audit.log(
            AuditAction.ASSET_CREATE,
            user_id=user_id,
            request=request,
            asset_id=str(inserted["_id"]),
            name=payload.name,
        )
        return asset_public(inserted, self._depreciation_summary(inserted))

    # ----------------------------------------------------------------- read

    def list(self, *, user_id: ObjectId) -> dict[str, Any]:
        """The user's assets with the current depreciation summary."""
        documents = self._assets.list_for_user(user_id)
        return {"items": [asset_public(doc, self._depreciation_summary(doc)) for doc in documents]}

    def get(self, *, user_id: ObjectId, asset_id: ObjectId) -> dict[str, Any]:
        asset = self._assets.find_by_id_for_user(asset_id, user_id)
        if asset is None:
            raise ApiError(404, ErrorCode.ASSET_NOT_FOUND, "Asset not found.")
        result = asset_public(asset, self._depreciation_summary(asset))
        result["schedule"] = self._schedule(asset)
        return result

    # --------------------------------------------------------------- delete

    def delete(self, *, user_id: ObjectId, asset_id: ObjectId, request: Request) -> None:
        asset = self._assets.find_by_id_for_user(asset_id, user_id)
        if asset is None:
            raise ApiError(404, ErrorCode.ASSET_NOT_FOUND, "Asset not found.")
        self._assets.delete_for_user(asset_id, user_id)
        self._audit.log(
            AuditAction.ASSET_DELETE,
            user_id=user_id,
            request=request,
            asset_id=str(asset_id),
            name=asset["name"],
        )

    # --------------------------------------------------------- depreciation

    @staticmethod
    def _depreciable(asset: dict[str, Any]) -> Decimal:
        return from_decimal128(asset["purchase_value"]) - from_decimal128(asset["salvage_value"])

    @classmethod
    def _accumulated_at(cls, asset: dict[str, Any], when: datetime) -> Decimal:
        """Day-based linear prorata, clamped to the useful life."""
        purchase: datetime = asset["purchase_date"]
        life_end = purchase + timedelta(days=asset["useful_years"] * _YEAR_DAYS)
        elapsed = (min(when, life_end) - purchase).days
        if elapsed <= 0:
            return ZERO
        daily = cls._depreciable(asset) / (asset["useful_years"] * _YEAR_DAYS)
        accumulated = daily * elapsed
        depreciable = cls._depreciable(asset)
        return accumulated if accumulated < depreciable else depreciable

    def _depreciation_summary(self, asset: dict[str, Any]) -> dict[str, str]:
        """Annual charge, accumulated to now, current net book value."""
        depreciable = self._depreciable(asset)
        annual = (depreciable / asset["useful_years"]).quantize(TND_SCALE)
        accumulated = self._accumulated_at(asset, utcnow()).quantize(TND_SCALE)
        purchase_value = from_decimal128(asset["purchase_value"])
        return {
            "annual": format_amount(annual),
            "accumulated": format_amount(accumulated),
            "book_value": format_amount((purchase_value - accumulated).quantize(TND_SCALE)),
        }

    def _schedule(self, asset: dict[str, Any]) -> Sequence[dict[str, Any]]:
        """Year-by-year schedule; the last row absorbs rounding to end at salvage."""
        depreciable = self._depreciable(asset)
        purchase: datetime = asset["purchase_date"]
        rows: list[dict[str, Any]] = []
        cumulative = ZERO
        for year in range(1, asset["useful_years"] + 1):
            year_from = purchase + timedelta(days=(year - 1) * _YEAR_DAYS)
            year_to = purchase + timedelta(days=year * _YEAR_DAYS)
            accumulated_end = self._accumulated_at(asset, year_to).quantize(TND_SCALE)
            if year == asset["useful_years"]:
                # Last row: exact remainder so the schedule ends at the salvage value.
                depreciation = (depreciable - cumulative).quantize(TND_SCALE)
            else:
                depreciation = (accumulated_end - cumulative).quantize(TND_SCALE)
            cumulative += depreciation
            purchase_value = from_decimal128(asset["purchase_value"])
            rows.append(
                {
                    "year": year,
                    "from": year_from,
                    "to": year_to,
                    "depreciation": format_amount(depreciation),
                    "cumulative": format_amount(cumulative),
                    "book_value": format_amount((purchase_value - cumulative).quantize(TND_SCALE)),
                }
            )
        return rows
