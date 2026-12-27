"""Transaction module schemas.

Amounts follow the TND rules enforced by :mod:`app.core.money`: the wire
format is a string/int/float parsed into a ``Decimal`` with exactly 3 decimal
places and a hard upper bound of 999 999 999.999.

Task 9 adds the optional ``scope`` (``personal`` / ``professional``): absent
by default, accepted on create/update/import/sync, returned in every
serialization, and usable as a list filter.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from bson import ObjectId
from pydantic import BaseModel, BeforeValidator, Field, field_validator, model_validator

from app.core.money import format_amount, from_decimal128, parse_amount
from app.schemas.categories import _validate_object_id


class _AmountValidator:
    """Pydantic before-validator converting wire amounts to safe Decimals."""

    @staticmethod
    def validate(value: object) -> Decimal:
        try:
            return parse_amount(value)  # type: ignore[arg-type]
        except ValueError as exc:
            raise ValueError(str(exc)) from exc


Amount = Annotated[Decimal, BeforeValidator(_AmountValidator.validate)]


class TransactionCreate(BaseModel):
    """Payload for POST /transactions.

    ``latitude``/``longitude`` are optional WGS84 coordinates (decimal
    degrees); they must be provided together and are validated against
    their geographic ranges before storage.
    """

    type: Literal["income", "expense"]
    amount: Amount
    category_id: str | None = None
    account_id: str | None = None
    note: str | None = Field(default=None, max_length=500)
    date: datetime
    scope: Literal["personal", "professional"] | None = None

    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("category_id")
    @classmethod
    def _valid_category_id(cls, value: str | None) -> str | None:
        return _validate_object_id(value)

    @field_validator("account_id")
    @classmethod
    def _valid_account_id(cls, value: str | None) -> str | None:
        return _validate_object_id(value)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("date")
    @classmethod
    def _drop_microseconds(cls, value: datetime) -> datetime:
        """Millisecond precision is plenty; keep documents uniform."""
        return value.replace(microsecond=0)

    @field_validator("scope", mode="before")
    @classmethod
    def _clean_scope(cls, value: object) -> object:
        """An empty string means "no scope" (form reset); strip whitespace."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value

    @model_validator(mode="after")
    def _location_pair(self) -> TransactionCreate:
        """A coordinate needs both parts; one alone is a client mistake."""
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        return self


class TransactionUpdate(BaseModel):
    """Payload for PATCH /transactions/<id> — at least one field required.

    ``latitude``/``longitude`` follow the same rules as on creation; sending
    both as ``null`` clears the stored location.
    """

    type: Literal["income", "expense"] | None = None
    amount: Amount | None = None
    category_id: str | None = None
    account_id: str | None = None
    note: str | None = Field(default=None, max_length=500)
    date: datetime | None = None
    scope: Literal["personal", "professional"] | None = None

    @field_validator("scope", mode="before")
    @classmethod
    def _clean_scope(cls, value: object) -> object:
        """An explicit empty string clears the scope (same rule as category_id)."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value

    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("category_id")
    @classmethod
    def _valid_category_id(cls, value: str | None) -> str | None:
        if value == "":
            return None  # explicit uncategorize
        return _validate_object_id(value)

    @field_validator("account_id")
    @classmethod
    def _valid_account_id(cls, value: str | None) -> str | None:
        if value == "":
            return None  # explicit detach
        return _validate_object_id(value)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def _require_one_field(self) -> TransactionUpdate:
        if not self.model_fields_set:
            raise ValueError("at least one field is required")
        return self

    @model_validator(mode="after")
    def _location_pair(self) -> TransactionUpdate:
        """A coordinate needs both parts; ``null``/``null`` clears the pair."""
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        return self


class CategoryEmbedded(BaseModel):
    """Category summary embedded in transaction responses."""

    id: str
    name: str
    kind: str
    color: str


class AccountEmbedded(BaseModel):
    """Account summary embedded in transaction responses."""

    id: str
    name: str
    type: str


class TransactionPublic(BaseModel):
    """Transaction representation in API responses."""

    id: str
    type: str
    amount: str
    currency: str
    category: CategoryEmbedded | None
    account: AccountEmbedded | None
    note: str | None
    date: datetime
    created_at: datetime
    version: int
    scope: str | None

    latitude: float | None = None
    longitude: float | None = None


def transaction_public(
    transaction: dict[str, Any],
    categories_by_id: dict[str, dict[str, Any]] | None = None,
    accounts_by_id: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Serialize a transaction document (amount as a 3-decimal string).

    Args:
        transaction: the stored document (``amount`` is a Decimal128).
        categories_by_id: optional map of ``str(category_id) -> category doc``
            used to embed the category summary.
        accounts_by_id: optional map of ``str(account_id) -> account doc``
            used to embed the account summary.
    """
    categories_by_id = categories_by_id or {}
    accounts_by_id = accounts_by_id or {}
    raw_category_id = transaction.get("category_id")
    category: CategoryEmbedded | None = None
    if raw_category_id is not None:
        category_doc = categories_by_id.get(str(raw_category_id))
        if category_doc is not None:
            category = CategoryEmbedded(
                id=str(category_doc["_id"]),
                name=category_doc["name"],
                kind=category_doc["kind"],
                color=category_doc["color"],
            )

    raw_account_id = transaction.get("account_id")
    account: AccountEmbedded | None = None
    if raw_account_id is not None:
        account_doc = accounts_by_id.get(str(raw_account_id))
        if account_doc is not None:
            account = AccountEmbedded(
                id=str(account_doc["_id"]),
                name=account_doc["name"],
                type=account_doc["type"],
            )

    return TransactionPublic(
        id=str(transaction["_id"]),
        type=transaction["type"],
        amount=format_amount(from_decimal128(transaction["amount"])),
        currency=transaction["currency"],
        category=category,
        account=account,
        note=transaction.get("note"),
        date=transaction["date"],
        created_at=transaction["created_at"],
        version=transaction["version"],
        scope=transaction.get("scope"),
        latitude=transaction.get("latitude"),
        longitude=transaction.get("longitude"),
    ).model_dump(mode="json")


class TransactionListQuery(BaseModel):
    """Validated query parameters for GET /transactions."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    type: Literal["income", "expense"] | None = None
    category_id: str | None = None
    account_id: str | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    scope: Literal["personal", "professional"] | None = None

    @field_validator("scope", mode="before")
    @classmethod
    def _clean_scope(cls, value: object) -> object:
        """An empty query string means "no filter" (all scopes)."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value

    has_location: bool | None = None  # map screen: only geolocated rows

    q: str | None = Field(default=None, max_length=200)

    @field_validator("q")
    @classmethod
    def _clean_q(cls, value: str | None) -> str | None:
        """Blank search means no filter (never a 422)."""
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("category_id")
    @classmethod
    def _valid_category_id(cls, value: str | None) -> str | None:
        if value in (None, ""):
            return None
        if not ObjectId.is_valid(value):
            raise ValueError("category_id must be a valid id")
        return value

    @field_validator("account_id")
    @classmethod
    def _valid_account_id(cls, value: str | None) -> str | None:
        if value in (None, ""):
            return None
        if not ObjectId.is_valid(value):
            raise ValueError("account_id must be a valid id")
        return value
