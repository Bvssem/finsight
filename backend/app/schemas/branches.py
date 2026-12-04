"""Branch locator schemas (Sprint 8).

Branches and ATMs come from the sandbox demo catalog seeded on first use
(see :data:`app.services.branches_service.BRANCH_CATALOG`): the data is
sample/demo material for the demo bank provider, with approximate
city-center coordinates — NOT a real bank network directory.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.constants import BRANCH_DEFAULT_RADIUS_KM, BRANCH_MAX_RADIUS_KM


class BranchQuery(BaseModel):
    """Validated query parameters for GET /branches."""

    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    radius_km: float = Field(default=BRANCH_DEFAULT_RADIUS_KM, gt=0, le=BRANCH_MAX_RADIUS_KM)
    type: Literal["branch", "atm"] | None = None
    provider: str | None = Field(default=None, max_length=32)


class BranchPublic(BaseModel):
    """One branch/ATM with its distance from the requested position."""

    id: str
    provider: str
    name: str
    type: str
    city: str
    address: str
    lat: float
    lng: float
    distance_km: float


def branch_public(document: dict[str, Any], distance_km: float) -> dict[str, Any]:
    """Serialize one catalog entry with its computed distance."""
    return BranchPublic(
        id=str(document["_id"]),
        provider=document["provider"],
        name=document["name"],
        type=document["type"],
        city=document["city"],
        address=document["address"],
        lat=document["lat"],
        lng=document["lng"],
        distance_km=round(distance_km, 2),
    ).model_dump(mode="json")
