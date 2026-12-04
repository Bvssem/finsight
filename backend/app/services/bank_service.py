"""Bank service: link/unlink accounts to providers, run synchronizations.

A sync fetches movements from the provider, skips those already imported
(matched by ``external_id``), creates one rollbackable import record, and
writes the transactions with ``import_id`` + ``external_id`` set. All
operations are user-scoped; foreign links are reported as 404 (no leak).
"""

from __future__ import annotations

import secrets
from typing import Any

from bson import ObjectId
from flask import Request, current_app

from app.constants import AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.tokens import utcnow
from app.repositories.accounts import AccountsRepository
from app.repositories.bank_links import BankLinksRepository
from app.schemas.bank import bank_link_public, bank_sync_result
from app.services.audit_service import AuditService
from app.services.bank_provider import PROVIDERS, BankProvider, provider_catalog
from app.services.import_service import ImportService, ParsedRow


class BankService:
    """Business logic for bank connections and synchronizations."""

    def __init__(
        self,
        links: BankLinksRepository,
        accounts: AccountsRepository,
        imports: ImportService,
        audit: AuditService,
    ) -> None:
        self._links = links
        self._accounts = accounts
        self._imports = imports
        self._audit = audit

    # -------------------------------------------------------------- providers

    @staticmethod
    def list_providers() -> list[dict[str, str | bool]]:
        return provider_catalog()

    # ------------------------------------------------------------------ links

    def link(
        self, *, user_id: ObjectId, provider_id: str, account_id: ObjectId, request: Request
    ) -> dict[str, Any]:
        provider = self._provider_or_422(provider_id)
        account = self._accounts.find_by_id_for_user(account_id, user_id)
        if account is None:
            raise ApiError(404, ErrorCode.ACCOUNT_NOT_FOUND, "Account not found.")
        if account.get("archived"):
            raise ApiError(409, ErrorCode.ACCOUNT_ARCHIVED, "This account is archived.")
        if self._links.exists_for(user_id, provider.id, account_id):
            raise ApiError(
                409,
                ErrorCode.BANK_LINK_EXISTS,
                "This account is already linked to this provider.",
            )

        document = {
            "user_id": user_id,
            "provider": provider.id,
            "account_id": account_id,
            # Provider-side reference. The sandbox derives its deterministic
            # stream from it; a real provider would store the consent handle.
            "external_ref": f"{provider.id}-{secrets.token_hex(8)}",
            "account": {
                "_id": account["_id"],
                "name": account["name"],
                "type": account["type"],
                "currency": account["currency"],
            },
            "last_synced_at": None,
            "created_at": utcnow(),
            "updated_at": utcnow(),
            "version": 1,
        }
        inserted = self._links.insert(document)
        self._audit.log(
            AuditAction.BANK_LINK,
            user_id=user_id,
            request=request,
            link_id=str(inserted["_id"]),
            provider=provider.id,
            account_id=str(account_id),
        )
        return bank_link_public(inserted)

    def list_links(self, *, user_id: ObjectId) -> dict[str, Any]:
        documents = self._links.list_for_user(user_id)
        return {"items": [bank_link_public(document) for document in documents]}

    def unlink(self, *, user_id: ObjectId, link_id: ObjectId, request: Request) -> None:
        document = self._links.find_by_id_for_user(link_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Bank link not found.")
        self._links.delete_for_user(link_id, user_id)
        self._audit.log(
            AuditAction.BANK_UNLINK,
            user_id=user_id,
            request=request,
            link_id=str(link_id),
            provider=document["provider"],
        )

    # ------------------------------------------------------------------- sync

    def sync(self, *, user_id: ObjectId, link_id: ObjectId, request: Request) -> dict[str, Any]:
        """Fetch the provider movements and import the new ones."""
        link = self._links.find_by_id_for_user(link_id, user_id)
        if link is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Bank link not found.")
        provider = self._provider_or_422(link["provider"])

        months = int(current_app.config["BANK_SYNC_MONTHS"])
        movements = provider.fetch_transactions(external_ref=link["external_ref"], months=months)
        rows = [
            ParsedRow(
                date=movement.date,
                type=movement.direction,
                amount=movement.amount,
                category_id=None,  # uncategorized: labeled later (Sprint 7 ML)
                note=movement.description,
                external_id=movement.external_id,
            )
            for movement in movements
        ]
        account_id = link["account_id"]
        record = self._imports.create_from_rows(
            user_id=user_id,
            source=f"bank_{provider.id}",
            filename=f"sync-{provider.id}.sync",
            rows=rows,
            account_id=account_id,
            request=request,
        )
        updated_link = self._links.mark_synced(link_id, user_id) or link
        self._audit.log(
            AuditAction.BANK_SYNC,
            user_id=user_id,
            request=request,
            link_id=str(link_id),
            provider=provider.id,
            fetched=len(rows),
            imported=record["counts"]["imported"] if record else 0,
        )
        return bank_sync_result(updated_link, record, len(rows))

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _provider_or_422(provider_id: str) -> BankProvider:
        provider = PROVIDERS.get(provider_id)
        if provider is None:
            raise ApiError(
                422, ErrorCode.BANK_PROVIDER_UNKNOWN, f"Unknown bank provider: {provider_id}."
            )
        return provider
