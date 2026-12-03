"""Entity service: personal/professional buckets, user-scoped CRUD.

All operations filter on ``user_id``; an entity owned by another user is
reported as ``not_found`` (404) — no existence leak. Entities referenced by
accounts cannot be deleted (409 ``entity_in_use``).
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from flask import Request

from app.constants import AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.tokens import utcnow
from app.repositories.accounts import AccountsRepository
from app.repositories.entities import EntitiesRepository
from app.schemas.entities import EntityCreate, EntityUpdate, entity_public
from app.services.audit_service import AuditService


class EntityService:
    """Business logic for user entities."""

    def __init__(
        self,
        entities: EntitiesRepository,
        accounts: AccountsRepository,
        audit: AuditService,
    ) -> None:
        self._entities = entities
        self._accounts = accounts
        self._audit = audit

    # ------------------------------------------------------------------ create

    def create(self, *, user_id: ObjectId, data: EntityCreate, request: Request) -> dict[str, Any]:
        if self._entities.name_taken(user_id, data.name):
            raise ApiError(
                409,
                ErrorCode.ENTITY_NAME_TAKEN,
                "An entity already exists with this name.",
            )

        now = utcnow()
        document = {
            "user_id": user_id,
            "name": data.name,
            "kind": data.kind,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        entity = self._entities.insert(document)
        self._audit.log(
            AuditAction.ENTITY_CREATE,
            user_id=user_id,
            request=request,
            kind=data.kind,
        )
        return entity_public(entity)

    # ------------------------------------------------------------------ read

    def list(self, *, user_id: ObjectId) -> dict[str, Any]:
        documents = self._entities.list_for_user(user_id)
        return {"items": [entity_public(doc) for doc in documents]}

    def get(self, *, user_id: ObjectId, entity_id: ObjectId) -> dict[str, Any]:
        entity = self._entities.find_by_id_for_user(entity_id, user_id)
        if entity is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Entity not found.")
        return entity_public(entity)

    # ------------------------------------------------------------------ update

    def update(
        self,
        *,
        user_id: ObjectId,
        entity_id: ObjectId,
        data: EntityUpdate,
        request: Request,
    ) -> dict[str, Any]:
        existing = self._entities.find_by_id_for_user(entity_id, user_id)
        if existing is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Entity not found.")

        fields: dict[str, Any] = {}
        provided = data.model_fields_set
        if "name" in provided and data.name is not None and data.name != existing["name"]:
            if self._entities.name_taken(user_id, data.name, exclude_id=entity_id):
                raise ApiError(
                    409,
                    ErrorCode.ENTITY_NAME_TAKEN,
                    "An entity already exists with this name.",
                )
            fields["name"] = data.name
        if "kind" in provided and data.kind is not None and data.kind != existing["kind"]:
            fields["kind"] = data.kind

        if not fields:
            return entity_public(existing)  # no-op keeps the version

        updated = self._entities.update_fields(entity_id, user_id, fields)
        if updated is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Entity not found.")
        self._audit.log(
            AuditAction.ENTITY_UPDATE,
            user_id=user_id,
            request=request,
            fields=sorted(fields),
        )
        return entity_public(updated)

    # ------------------------------------------------------------------ delete

    def delete(self, *, user_id: ObjectId, entity_id: ObjectId, request: Request) -> None:
        existing = self._entities.find_by_id_for_user(entity_id, user_id)
        if existing is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Entity not found.")

        account_count = self._accounts.count_for_entity(user_id, entity_id)
        if account_count > 0:
            # Accounts still reference the entity: detach them first.
            raise ApiError(
                409,
                ErrorCode.ENTITY_IN_USE,
                "Accounts still reference this entity.",
                details={"account_count": account_count},
            )

        self._entities.delete_for_user(entity_id, user_id)
        self._audit.log(AuditAction.ENTITY_DELETE, user_id=user_id, request=request)
