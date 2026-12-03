"""Account module schemas.

Accounts are money holders (cash, bank, card, savings) with an optional
entity link and a signed opening balance. The live balance is computed by
the service as ``opening_balance + income - expense`` over the linked
transactions — always with exact 3-decimal TND arithmetic (``Decimal`` /
``Decimal128``, never floats).

Opening balances differ from transaction amounts: they may be zero or
negative (overdraft), but stay within ±999 999 999.999 TND with at most
3 fractional digits.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any, Literal

from bson import ObjectId
from pydantic import BaseModel, BeforeValidator, Field, field_validator, model_validator

from app.core.money import MAX_AMOUNT, TND_SCALE, format_amount, from_decimal128
from app.schemas.categories import _validate_object_id

#: Signed opening balances stay within ±MAX_AMOUNT TND.
MAX_OPENING_BALANCE = MAX_AMOUNT


def parse_signed_amount(value: object) -> Decimal:
    """Parse a signed TND amount (opening balance): -max … +max, 3 decimals.

    Unlike :func:`app.core.money.parse_amount`, zero and negative values are
    accepted; NaN/Infinity, extra fractional digits and out-of-range values
    are rejected (money is never silently rounded).
    """
    if isinstance(value, bool):
        raise ValueError("amount must be a number or numeric string")
    try:
        parsed = Decimal(str(value).strip())  # type: ignore[arg-type]
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("amount must be a number or numeric string") from exc

    if parsed.is_nan() or parsed.is_infinite():
        raise ValueError("amount must be finite")

    if abs(parsed) > MAX_OPENING_BALANCE:
        raise ValueError(f"amount exceeds the maximum of {MAX_OPENING_BALANCE} TND")

    if parsed != parsed.quantize(TND_SCALE):
        raise ValueError("amount supports at most 3 decimal places (millimes)")

    return parsed.quantize(TND_SCALE)


SignedAmount = Annotated[Decimal, BeforeValidator(parse_signed_amount)]


def _clean_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("name must not be blank")
    return cleaned


class AccountCreate(BaseModel):
    """Payload for POST /accounts."""

    name: str = Field(min_length=1, max_length=50)
    type: Literal["cash", "bank", "card", "savings"]
    entity_id: str | None = None
    opening_balance: SignedAmount = Decimal("0.000")

    @field_validator("name")
    @classmethod
    def _valid_name(cls, value: str) -> str:
        return _clean_name(value)

    @field_validator("entity_id")
    @classmethod
    def _valid_entity_id(cls, value: str | None) -> str | None:
        return _validate_object_id(value)


class AccountUpdate(BaseModel):
    """Payload for PATCH /accounts/<id> — at least one field required.

    A present-but-null ``entity_id`` detaches the account from its entity;
    an empty string does the same (mirrors the category handling).
    """

    name: str | None = Field(default=None, min_length=1, max_length=50)
    type: Literal["cash", "bank", "card", "savings"] | None = None
    entity_id: str | None = None
    opening_balance: SignedAmount | None = None
    archived: bool | None = None

    @field_validator("name")
    @classmethod
    def _valid_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_name(value)

    @field_validator("entity_id")
    @classmethod
    def _valid_entity_id(cls, value: str | None) -> str | None:
        if value == "":
            return None  # explicit detach
        return _validate_object_id(value)

    @model_validator(mode="after")
    def _require_one_field(self) -> AccountUpdate:
        if not self.model_fields_set:
            raise ValueError("at least one field is required")
        return self


class AccountListQuery(BaseModel):
    """Validated query parameters for GET /accounts."""

    include_archived: bool = False

    @field_validator("include_archived", mode="before")
    @classmethod
    def _parse_bool(cls, value: object) -> object:
        """Accept "true"/"1"/"yes" style flags from the query string."""
        if isinstance(value, str):
            return value.strip().lower() in {"1", "true", "yes", "on"}
        return value


class EntityEmbedded(BaseModel):
    """Entity summary embedded in account responses."""

    id: str
    name: str
    kind: str


class AccountEmbedded(BaseModel):
    """Account summary embedded in transaction responses."""

    id: str
    name: str
    type: str


class AccountPublic(BaseModel):
    """Account representation in API responses (computed balance included)."""

    id: str
    name: str
    type: str
    currency: str
    entity: EntityEmbedded | None
    opening_balance: str
    balance: str
    archived: bool
    created_at: datetime
    updated_at: datetime
    version: int


def account_public(
    account: dict[str, Any],
    entity: dict[str, Any] | None,
    balance: Decimal,
) -> dict[str, Any]:
    """Serialize an account document with its computed balance.

    Args:
        account: the stored document (``opening_balance`` is a Decimal128).
        entity: the referenced entity document, when the account has one.
        balance: live balance (opening + income - expense), exact Decimal.
    """
    embedded: EntityEmbedded | None = None
    if entity is not None:
        embedded = EntityEmbedded(
            id=str(entity["_id"]),
            name=entity["name"],
            kind=entity["kind"],
        )
    return AccountPublic(
        id=str(account["_id"]),
        name=account["name"],
        type=account["type"],
        currency=account["currency"],
        entity=embedded,
        opening_balance=format_amount(from_decimal128(account["opening_balance"])),
        balance=format_amount(balance),
        archived=account["archived"],
        created_at=account["created_at"],
        updated_at=account["updated_at"],
        version=account["version"],
    ).model_dump(mode="json")


def account_embedded(account: dict[str, Any]) -> AccountEmbedded:
    """Build the account summary embedded in transaction responses."""
    return AccountEmbedded(
        id=str(account["_id"]),
        name=account["name"],
        type=account["type"],
    )


def account_embedded_from_id(
    account_id: ObjectId, accounts_by_id: dict[str, dict[str, Any]]
) -> AccountEmbedded | None:
    """Embed an account summary from a preloaded map (or None)."""
    doc = accounts_by_id.get(str(account_id)) if account_id is not None else None
    return account_embedded(doc) if doc is not None else None
