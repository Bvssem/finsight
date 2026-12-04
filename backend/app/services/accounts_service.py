"""Account service: money holders with exact TND balances.

The live balance of an account is ``opening_balance + income - expense`` over
every transaction linked to it, computed with ``Decimal128`` aggregations —
the same exactness the dashboard and budgets rely on. All operations are
user-scoped (IDOR: a foreign account is a 404). Accounts referenced by
transactions cannot be deleted (409 ``account_in_use``); archived accounts
keep their history but reject new transaction links.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from bson import ObjectId
from flask import Request

from app.constants import AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.money import from_decimal128, to_decimal128
from app.core.tokens import utcnow
from app.repositories.accounts import AccountsRepository
from app.repositories.entities import EntitiesRepository
from app.repositories.stats import StatsRepository
from app.repositories.transactions import TransactionsRepository
from app.schemas.accounts import (
    AccountCreate,
    AccountListQuery,
    AccountUpdate,
    account_public,
)
from app.services.audit_service import AuditService

ZERO = Decimal("0.000")


class AccountService:
    """Business logic for user accounts."""

    def __init__(
        self,
        accounts: AccountsRepository,
        entities: EntitiesRepository,
        stats: StatsRepository,
        transactions: TransactionsRepository,
        audit: AuditService,
    ) -> None:
        self._accounts = accounts
        self._entities = entities
        self._stats = stats
        self._transactions = transactions
        self._audit = audit

    # ------------------------------------------------------------------ create

    def create(self, *, user_id: ObjectId, data: AccountCreate, request: Request) -> dict[str, Any]:
        entity_id = None
        if data.entity_id is not None:
            entity_id = self._resolve_entity(user_id, data.entity_id)

        if self._accounts.name_taken(user_id, data.name):
            raise ApiError(
                409,
                ErrorCode.ACCOUNT_NAME_TAKEN,
                "An account already exists with this name.",
            )

        now = utcnow()
        document = {
            "user_id": user_id,
            "name": data.name,
            "type": data.type,
            "currency": "TND",
            "entity_id": entity_id,
            "opening_balance": to_decimal128(data.opening_balance),
            "archived": False,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        account = self._accounts.insert(document)
        self._audit.log(
            AuditAction.ACCOUNT_CREATE,
            user_id=user_id,
            request=request,
            type=data.type,
            entity_id=str(entity_id) if entity_id is not None else None,
        )
        return self._serialize(user_id, account)

    # ------------------------------------------------------------------ read

    def list(self, *, user_id: ObjectId, query: AccountListQuery) -> dict[str, Any]:
        documents = self._accounts.list_for_user(user_id, include_archived=query.include_archived)
        entities = self._entities_for(user_id, documents)
        flows = self._stats.flows_by_account(user_id, [doc["_id"] for doc in documents])
        balances: dict[str, dict[str, Decimal]] = {}
        for row in flows:
            account_key = str(row["_id"]["account_id"])
            balances.setdefault(account_key, {})[row["_id"]["type"]] = from_decimal128(row["total"])

        items = [
            self._serialize(
                user_id,
                doc,
                entities=entities,
                flows=balances.get(str(doc["_id"]), {}),
            )
            for doc in documents
        ]
        return {"items": items}

    def get(self, *, user_id: ObjectId, account_id: ObjectId) -> dict[str, Any]:
        account = self._accounts.find_by_id_for_user(account_id, user_id)
        if account is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Account not found.")
        return self._serialize(user_id, account)

    # ------------------------------------------------------------------ update

    def update(
        self,
        *,
        user_id: ObjectId,
        account_id: ObjectId,
        data: AccountUpdate,
        request: Request,
    ) -> dict[str, Any]:
        existing = self._accounts.find_by_id_for_user(account_id, user_id)
        if existing is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Account not found.")

        fields: dict[str, Any] = {}
        provided = data.model_fields_set

        if "name" in provided and data.name is not None and data.name != existing["name"]:
            if self._accounts.name_taken(user_id, data.name, exclude_id=account_id):
                raise ApiError(
                    409,
                    ErrorCode.ACCOUNT_NAME_TAKEN,
                    "An account already exists with this name.",
                )
            fields["name"] = data.name
        if "type" in provided and data.type is not None and data.type != existing["type"]:
            fields["type"] = data.type
        if "entity_id" in provided:
            # Present-but-null (or "") detaches; a value must be owned.
            fields["entity_id"] = (
                None if data.entity_id is None else self._resolve_entity(user_id, data.entity_id)
            )
        if (
            "opening_balance" in provided
            and data.opening_balance is not None
            and data.opening_balance != from_decimal128(existing["opening_balance"])
        ):
            fields["opening_balance"] = to_decimal128(data.opening_balance)
        if (
            "archived" in provided
            and data.archived is not None
            and data.archived != existing["archived"]
        ):
            fields["archived"] = data.archived

        if not fields:
            return self._serialize(user_id, existing)  # no-op keeps the version

        updated = self._accounts.update_fields(account_id, user_id, fields)
        if updated is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Account not found.")
        self._audit.log(
            AuditAction.ACCOUNT_UPDATE,
            user_id=user_id,
            request=request,
            fields=sorted(fields),
        )
        return self._serialize(user_id, updated)

    # ------------------------------------------------------------------ delete

    def delete(self, *, user_id: ObjectId, account_id: ObjectId, request: Request) -> None:
        existing = self._accounts.find_by_id_for_user(account_id, user_id)
        if existing is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Account not found.")

        transaction_count = self._transactions.count_for_account(user_id, account_id)
        if transaction_count > 0:
            # History is immutable: an account with transactions is kept.
            raise ApiError(
                409,
                ErrorCode.ACCOUNT_IN_USE,
                "Transactions still reference this account.",
                details={"transaction_count": transaction_count},
            )

        self._accounts.delete_for_user(account_id, user_id)
        self._audit.log(AuditAction.ACCOUNT_DELETE, user_id=user_id, request=request)

    # ------------------------------------------------------------------ helpers

    def _resolve_entity(self, user_id: ObjectId, entity_id: str) -> ObjectId:
        """Validate the referenced entity: owned and existing (no leak)."""
        parsed = ObjectId(entity_id)
        entity = self._entities.find_by_id_for_user(parsed, user_id)
        if entity is None:
            raise ApiError(422, ErrorCode.ENTITY_NOT_FOUND, "Unknown entity.")
        return parsed

    def _entities_for(
        self, user_id: ObjectId, documents: Sequence[dict[str, Any]]
    ) -> dict[str, dict[str, Any]]:
        ids = [doc["entity_id"] for doc in documents if doc.get("entity_id") is not None]
        return self._entities.find_by_ids_for_user(user_id, ids)

    def _account_balance(
        self,
        user_id: ObjectId,
        account: dict[str, Any],
        flows: dict[str, Decimal] | None = None,
    ) -> Decimal:
        """opening_balance + income - expense (exact millimes)."""
        if flows is None:
            flows = {}
            for row in self._stats.flows_for_account(user_id, account["_id"]):
                flows[row["_id"]] = from_decimal128(row["total"])
        income = flows.get("income", ZERO)
        expense = flows.get("expense", ZERO)
        return from_decimal128(account["opening_balance"]) + income - expense

    def _serialize(
        self,
        user_id: ObjectId,
        account: dict[str, Any],
        *,
        entities: dict[str, dict[str, Any]] | None = None,
        flows: dict[str, Decimal] | None = None,
    ) -> dict[str, Any]:
        if entities is None:
            entities = self._entities_for(user_id, [account])
        raw_entity_id = account.get("entity_id")
        entity = entities.get(str(raw_entity_id)) if raw_entity_id is not None else None
        balance = self._account_balance(user_id, account, flows=flows)
        return account_public(account, entity, balance)
