"""Category module schemas (create / update / public representation)."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from bson import ObjectId
from pydantic import BaseModel, Field, field_validator, model_validator

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _normalize_name(value: str) -> str:
    """Strip and collapse internal whitespace in a category name."""
    normalized = " ".join(value.split())
    if not normalized:
        raise ValueError("name must not be blank")
    return normalized


def _validate_object_id(value: str | None) -> str | None:
    """Ensure an optional id field is a valid ObjectId hex string."""
    if value is None or value == "":
        return None
    if not ObjectId.is_valid(value):
        raise ValueError("must be a valid id")
    return value


class CategoryCreate(BaseModel):
    """Payload for POST /categories."""

    name: str = Field(min_length=1, max_length=50)
    kind: Literal["income", "expense"]
    color: str | None = None

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return _normalize_name(value)

    @field_validator("color")
    @classmethod
    def _validate_color(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not HEX_COLOR_RE.match(value):
            raise ValueError("color must be a hex value like #1E90FF")
        return value.upper()


class CategoryUpdate(BaseModel):
    """Payload for PATCH /categories/<id> — at least one field required."""

    name: str | None = Field(default=None, min_length=1, max_length=50)
    color: str | None = None

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        return None if value is None else _normalize_name(value)

    @field_validator("color")
    @classmethod
    def _validate_color(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not HEX_COLOR_RE.match(value):
            raise ValueError("color must be a hex value like #1E90FF")
        return value.upper()

    @model_validator(mode="after")
    def _require_one_field(self) -> CategoryUpdate:
        if self.name is None and self.color is None:
            raise ValueError("at least one of name or color is required")
        return self


class CategoryPublic(BaseModel):
    """Category representation in API responses."""

    id: str
    name: str
    kind: str
    color: str
    created_at: datetime
    version: int


def category_public(category: dict[str, Any]) -> dict[str, Any]:
    """Serialize a category document for API responses."""
    return CategoryPublic(
        id=str(category["_id"]),
        name=category["name"],
        kind=category["kind"],
        color=category["color"],
        created_at=category["created_at"],
        version=category["version"],
    ).model_dump(mode="json")
