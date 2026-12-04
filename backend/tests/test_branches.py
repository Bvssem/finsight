"""Branch locator tests: haversine math + the nearby/providers endpoints."""

from __future__ import annotations

from flask.testing import FlaskClient

from app.services.branches_service import haversine_km

#: Approximate straight-line distance Tunis -> Sfax (km).
TUNIS_SFAX_KM = 239.0


class TestHaversine:
    def test_zero_distance(self) -> None:
        assert haversine_km(36.8065, 10.1815, 36.8065, 10.1815) == 0.0

    def test_known_distance_tunis_sfax(self) -> None:
        distance = haversine_km(36.8065, 10.1815, 34.7406, 10.7603)
        assert abs(distance - TUNIS_SFAX_KM) < 5.0

    def test_symmetry(self) -> None:
        assert (
            abs(haversine_km(36.8, 10.2, 35.8, 10.6) - haversine_km(35.8, 10.6, 36.8, 10.2)) < 1e-9
        )


class TestNearbyEndpoint:
    def test_seeds_and_returns_nearest_first(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get(
            "/api/v1/branches",
            query_string={"lat": 36.8065, "lng": 10.1815, "radius_km": 30},
            headers=auth_headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["total"] >= 2
        distances = [item["distance_km"] for item in body["items"]]
        assert distances == sorted(distances)
        # All demo entries belong to the sandbox provider.
        assert {item["provider"] for item in body["items"]} == {"sandbox"}
        assert body["items"][0]["city"] == "Tunis"

    def test_radius_filter(self, client: FlaskClient, auth_headers: dict) -> None:
        wide = client.get(
            "/api/v1/branches",
            query_string={"lat": 36.8065, "lng": 10.1815, "radius_km": 100},
            headers=auth_headers,
        ).get_json()
        narrow = client.get(
            "/api/v1/branches",
            query_string={"lat": 36.8065, "lng": 10.1815, "radius_km": 1},
            headers=auth_headers,
        ).get_json()
        assert 0 < narrow["total"] < wide["total"]
        assert all(item["distance_km"] <= 1.0 for item in narrow["items"])

    def test_type_filter_atm_only(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get(
            "/api/v1/branches",
            query_string={"lat": 36.8065, "lng": 10.1815, "radius_km": 100, "type": "atm"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert {item["type"] for item in response.get_json()["items"]} == {"atm"}

    def test_unknown_provider_is_empty(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get(
            "/api/v1/branches",
            query_string={"lat": 36.8065, "lng": 10.1815, "provider": "nowhere"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["items"] == []

    def test_far_away_position_finds_nothing(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get(
            "/api/v1/branches",
            query_string={"lat": 48.8566, "lng": 2.3522, "radius_km": 10},  # Paris
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["items"] == []

    def test_invalid_latitude_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get(
            "/api/v1/branches", query_string={"lat": 120, "lng": 10}, headers=auth_headers
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "validation_error"

    def test_missing_coordinates_are_422(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get("/api/v1/branches", headers=auth_headers)
        assert response.status_code == 422

    def test_radius_over_cap_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get(
            "/api/v1/branches",
            query_string={"lat": 36.8, "lng": 10.2, "radius_km": 500},
            headers=auth_headers,
        )
        assert response.status_code == 422


class TestProvidersEndpoint:
    def test_lists_the_sandbox_provider(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get("/api/v1/branches/providers", headers=auth_headers)
        assert response.status_code == 200
        items = response.get_json()["items"]
        assert items == [
            {"provider": "sandbox", "cities": sorted(item["cities"])} for item in items
        ]
        assert items[0]["provider"] == "sandbox"
        assert "Tunis" in items[0]["cities"]


class TestAccessControl:
    def test_requires_auth(self, client: FlaskClient) -> None:
        response = client.get("/api/v1/branches", query_string={"lat": 36.8, "lng": 10.2})
        assert response.status_code == 401
