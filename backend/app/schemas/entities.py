"""Entity module schemas.

An entity separates personal from professional finances (the platform serves
both). Accounts may reference one entity; transactions never do directly.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.constants import ENTITY_KINDS


def _clean_name(value: str) -> str:
    """Trim entity names; a blank name is invalid."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("name must not be blank")
    return cleaned


class EntityCreate(BaseModel):
    """Payload for POST /entities."""

    name: str = Field(min_length=1, max_length=50)
    kind: Literal["personal", "professional"]

    @field_validator("name")
    @classmethod
    def _valid_name(cls, value: str) -> str:
        return _clean_name(value)


class EntityUpdate(BaseModel):
    """Payload for PATCH /entities/<id> — at least one field required."""

    name: str | None = Field(default=None, min_length=1, max_length=50)
    kind: Literal["personal", "professional"] | None = None

    @field_validator("name")
    @classmethod
    def _valid_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_name(value)

    @model_validator(mode="after")
    def _require_one_field(self) -> EntityUpdate:
        if self.name is None and self.kind is None:
            raise ValueError("at least one field is required")
        return self


class EntityPublic(BaseModel):
    """Entity representation in API responses."""

    id: str
    name: str
    kind: str
    created_at: datetime
    updated_at: datetime
    version: int


def entity_public(entity: dict[str, Any]) -> dict[str, Any]:
    """Serialize an entity document."""
    return EntityPublic(
        id=str(entity["_id"]),
        name=entity["name"],
        kind=entity["kind"],
        created_at=entity["created_at"],
        updated_at=entity["updated_at"],
        version=entity["version"],
    ).model_dump(mode="json")


#: Entity kinds accepted by the API (mirror of the collection validator).
VALID_ENTITY_KINDS: tuple[str, ...] = ENTITY_KINDS
