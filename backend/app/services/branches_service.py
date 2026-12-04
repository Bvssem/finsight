"""Branches service: bank branch / ATM locator (Sprint 8).

The catalog is **sandbox demo data** tied to the Sprint 5 demo bank
provider ("Banque Sandbox"): a handful of branches and ATMs in major
Tunisian cities, placed at approximate city-center coordinates. It powers
the mobile locator UI (distance, radius filter, open-in-maps) the same way
a real bank directory would; swapping in a real provider means replacing
:data:`BRANCH_CATALOG` (or pre-loading the collection) — the API contract
stays identical.

Distances use the haversine formula on a spherical Earth (mean radius
6 371 km), accurate to well under 1 % for the ≤ 100 km radii the API
accepts.
"""

from __future__ import annotations

import contextlib
import math
from typing import Any

from pymongo.errors import BulkWriteError

from app.constants import BRANCH_MAX_RESULTS
from app.core.tokens import utcnow
from app.repositories.branches import BranchesRepository
from app.schemas.branches import BranchQuery, branch_public

#: Mean Earth radius in kilometers (spherical approximation).
EARTH_RADIUS_KM = 6371.0088

#: Demo catalog: (name, type, city, address, lat, lng).
#: Sample locations — city-center approximations, NOT a real directory.
BRANCH_CATALOG: tuple[tuple[str, str, str, str, float, float], ...] = (
    ("Agence Centrale", "branch", "Tunis", "Avenue Habib Bourguiba", 36.8065, 10.1815),
    ("Distributeur Médina", "atm", "Tunis", "Rue de la Kasbah", 36.7996, 10.1735),
    ("Agence Ariana", "branch", "Ariana", "Avenue de la Liberté", 36.8625, 10.1956),
    ("Distributeur Ariana", "atm", "Ariana", "Rue Ennour", 36.8665, 10.1775),
    ("Agence Sfax", "branch", "Sfax", "Avenue Habib Maazoun", 34.7406, 10.7603),
    ("Distributeur Sfax", "atm", "Sfax", "Rue de Rome", 34.7452, 10.7611),
    ("Agence Sousse", "branch", "Sousse", "Avenue Habib Bourguiba", 35.8256, 10.6084),
    ("Distributeur Sousse", "atm", "Sousse", "Rue de la République", 35.8215, 10.6358),
    ("Distributeur Monastir", "atm", "Monastir", "Avenue Habib Bourguiba", 35.7780, 10.8262),
    ("Agence Bizerte", "branch", "Bizerte", "Avenue Habib Bourguiba", 37.2744, 9.8739),
    ("Distributeur Nabeul", "atm", "Nabeul", "Avenue Habib Thameur", 36.4513, 10.7357),
    ("Agence Kairouan", "branch", "Kairouan", "Avenue des Martyrs", 35.6781, 10.0963),
    ("Distributeur Gabès", "atm", "Gabès", "Avenue de la République", 33.8815, 10.0982),
    ("Agence Djerba", "branch", "Djerba", "Avenue Abdelfattah Karray", 33.8757, 10.8582),
)

#: The provider every demo entry belongs to (Sprint 5 sandbox bank).
SANDBOX_PROVIDER_ID = "sandbox"


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two (lat, lng) points, in kilometers."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


class BranchesService:
    """Business logic for the branch locator."""

    def __init__(self, branches: BranchesRepository) -> None:
        self._branches = branches

    def list_nearby(self, query: BranchQuery) -> dict[str, Any]:
        """Branches/ATMs within the radius, nearest first.

        The catalog is seeded on first call (idempotent: the unique
        ``(provider, name, city)`` index absorbs replays).
        """
        self.ensure_seeded()

        results: list[tuple[float, dict[str, Any]]] = []
        for document in self._branches.list_all():
            if query.type is not None and document["type"] != query.type:
                continue
            if query.provider is not None and document["provider"] != query.provider:
                continue
            distance = haversine_km(query.lat, query.lng, document["lat"], document["lng"])
            if distance <= query.radius_km:
                results.append((distance, document))

        results.sort(key=lambda pair: (pair[0], pair[1]["name"]))
        items = [branch_public(document, distance) for distance, document in results]
        return {
            "origin": {"lat": query.lat, "lng": query.lng, "radius_km": query.radius_km},
            "items": items[:BRANCH_MAX_RESULTS],
            "total": len(items),
        }

    def providers(self) -> dict[str, Any]:
        """Distinct providers in the catalog (for the mobile filter chips)."""
        self.ensure_seeded()
        seen: dict[str, set[str]] = {}
        for document in self._branches.list_all():
            seen.setdefault(document["provider"], set()).add(document["city"])
        return {
            "items": [
                {"provider": provider, "cities": sorted(cities)}
                for provider, cities in sorted(seen.items())
            ]
        }

    def ensure_seeded(self) -> None:
        """Insert the demo catalog once; a no-op afterwards.

        Duplicate-key errors from concurrent first calls are swallowed:
        whichever request loses the race still sees a complete catalog.
        """
        if self._branches.count() > 0:
            return
        now = utcnow()
        documents = [
            {
                "provider": SANDBOX_PROVIDER_ID,
                "name": name,
                "type": branch_type,
                "city": city,
                "address": address,
                "lat": lat,
                "lng": lng,
                "created_at": now,
            }
            for name, branch_type, city, address, lat, lng in BRANCH_CATALOG
        ]
        with contextlib.suppress(BulkWriteError):
            self._branches.insert_many(documents)
