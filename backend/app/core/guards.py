"""Route guards (Sprint 8): role-based access control.

``admin_required`` layers on top of ``jwt_required`` and re-checks the role
**in the database** — never trusting the JWT claim alone — so a demoted
admin loses access even while an old access token is still unexpired, and
a disabled admin is refused outright.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any

from bson import ObjectId
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.constants import ErrorCode, Roles
from app.core.errors import ApiError
from app.db.mongo import get_db
from app.repositories.users import UsersRepository


def admin_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Require a valid JWT whose user is an ACTIVE admin (DB-verified)."""

    @wraps(view)
    @jwt_required()
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        user = UsersRepository(get_db()).find_by_id(ObjectId(get_jwt_identity()))
        if user is None:
            raise ApiError(401, ErrorCode.INVALID_TOKEN, "Account no longer exists.")
        if user.get("role") != Roles.ADMIN:
            raise ApiError(403, ErrorCode.FORBIDDEN, "Administrator role required.")
        if not user.get("is_active", True):
            raise ApiError(403, ErrorCode.ACCOUNT_DISABLED, "This account has been disabled.")
        return view(*args, **kwargs)

    return wrapper
