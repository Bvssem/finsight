"""Bank connection schemas (provider registry, account links, sync results).

Sprint 5 ships the provider *interface* plus a deterministic ``sandbox``
provider: a fake bank used by the mobile app for demos and by the test suite.
Real providers plug in by registering into ``app.services.bank_provider``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.schemas.categories import _validate_object_id
from app.schemas.imports import AccountEmbedded, ImportPublic, import_public


class BankLinkCreate(BaseModel):
    """Payload for POST /bank/links."""

    provider: str = Field(min_length=1, max_length=32)
    account_id: str

    @field_validator("account_id")
    @classmethod
    def _valid_account_id(cls, value: str) -> str:
        if not _validate_object_id(value):
            raise ValueError("must be a valid id")
        return value


class BankLinkPublic(BaseModel):
    """One bank connection of the user, with the linked account embedded."""

    id: str
    provider: str
    account: AccountEmbedded | None = None
    last_synced_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    version: int


class BankSyncResult(BaseModel):
    """Result of a synchronization: what was fetched and what an import kept."""

    link: BankLinkPublic
    import_record: ImportPublic | None = None
    fetched: int
    imported: int
    skipped: int


def bank_link_public(link: dict[str, Any]) -> dict[str, Any]:
    """Serialize a bank link document (account snapshot embedded)."""
    embedded: AccountEmbedded | None = None
    account = link.get("account")
    if isinstance(account, dict) and {"_id", "name", "type", "currency"} <= set(account):
        embedded = AccountEmbedded(
            id=str(account["_id"]),
            name=account["name"],
            type=account["type"],
            currency=account["currency"],
        )
    return BankLinkPublic(
        id=str(link["_id"]),
        provider=link["provider"],
        account=embedded,
        last_synced_at=link.get("last_synced_at"),
        created_at=link["created_at"],
        updated_at=link["updated_at"],
        version=link["version"],
    ).model_dump(mode="json")


def bank_sync_result(
    link: dict[str, Any], imported: dict[str, Any] | None, fetched: int
) -> dict[str, Any]:
    """Serialize a sync result (``imported`` may be None when all rows were
    duplicates: no import record is created in that case)."""
    return BankSyncResult(
        link=BankLinkPublic(**bank_link_public(link)),
        import_record=ImportPublic(**import_public(imported)) if imported else None,
        fetched=fetched,
        imported=imported["counts"]["imported"] if imported else 0,
        skipped=imported["counts"]["skipped"] if imported else fetched,
    ).model_dump(mode="json")
