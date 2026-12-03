"""Assets API tests (Sprint 7): CRUD + linear depreciation math.

Depreciation uses the French "linéaire" method with day-based prorata
(365-day years): a 1000/100/5-year asset bought exactly 730 days ago has
accumulated 900 x 730 / 1825 = 360,000 TND.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from flask.testing import FlaskClient

ASSET = {
    "name": "Ordinateur portable",
    "description": "MacBook pour le développement",
    "purchase_value": "1000.000",
    "salvage_value": "100.000",
    "purchase_date": None,  # filled per test (relative to now)
    "useful_years": 5,
}


def _payload(**overrides: object) -> dict[str, object]:
    purchase_date = overrides.pop(
        "purchase_date", (datetime.now(UTC) - timedelta(days=730)).isoformat()
    )
    return {**ASSET, "purchase_date": purchase_date, **overrides}


class TestCreateAsset:
    def test_create_with_computed_depreciation(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        response = client.post("/api/v1/assets", json=_payload(), headers=auth_headers)
        assert response.status_code == 201, response.get_json()
        body = response.get_json()
        assert body["name"] == "Ordinateur portable"
        # (1000 - 100) / 5 = 180 per year; 730 days -> 900*730/1825 = 360.
        assert body["annual_depreciation"] == "180.000"
        assert body["accumulated_depreciation"] == "360.000"
        assert body["book_value"] == "640.000"

    def test_salvage_defaults_to_zero(self, client: FlaskClient, auth_headers: dict[str, str]):
        payload = _payload()
        payload.pop("salvage_value")
        response = client.post("/api/v1/assets", json=payload, headers=auth_headers)
        assert response.status_code == 201
        assert response.get_json()["salvage_value"] == "0.000"

    def test_name_taken_409(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert (
            client.post("/api/v1/assets", json=_payload(), headers=auth_headers).status_code == 201
        )
        response = client.post(
            "/api/v1/assets", json=_payload(description="Autre"), headers=auth_headers
        )
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "asset_name_taken"

    def test_value_and_salvage_validation(self, client: FlaskClient, auth_headers: dict[str, str]):
        # Zero/negative amounts are rejected by the shared money validator.
        zero = client.post(
            "/api/v1/assets", json=_payload(purchase_value="0.000"), headers=auth_headers
        )
        assert zero.status_code == 422
        assert zero.get_json()["error"]["code"] == "validation_error"

        # A salvage value not below the purchase value is a domain error.
        too_much_salvage = client.post(
            "/api/v1/assets", json=_payload(salvage_value="1000.000"), headers=auth_headers
        )
        assert too_much_salvage.status_code == 422
        assert too_much_salvage.get_json()["error"]["code"] == "asset_value_invalid"

    def test_payload_validation(self, client: FlaskClient, auth_headers: dict[str, str]):
        no_name = client.post(
            "/api/v1/assets",
            json={k: v for k, v in _payload().items() if k != "name"},
            headers=auth_headers,
        )
        assert no_name.status_code == 422

        bad_years = client.post(
            "/api/v1/assets", json=_payload(useful_years=0), headers=auth_headers
        )
        assert bad_years.status_code == 422

        bad_amount = client.post(
            "/api/v1/assets", json=_payload(purchase_value="10.5"), headers=auth_headers
        )
        assert bad_amount.status_code == 422

    def test_requires_auth(self, client: FlaskClient):
        assert client.post("/api/v1/assets", json=_payload()).status_code == 401


class TestListAndGetAssets:
    def test_list_newest_purchase_first(self, client: FlaskClient, auth_headers: dict[str, str]):
        client.post(
            "/api/v1/assets",
            json=_payload(name="Serveur", purchase_date="2026-01-15T00:00:00Z"),
            headers=auth_headers,
        )
        client.post(
            "/api/v1/assets",
            json=_payload(name="Imprimante", purchase_date="2026-11-15T00:00:00Z"),
            headers=auth_headers,
        )
        listing = client.get("/api/v1/assets", headers=auth_headers).get_json()
        assert [item["name"] for item in listing["items"]] == ["Imprimante", "Serveur"]

    def test_get_with_schedule_ends_at_salvage(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        created = client.post(
            "/api/v1/assets",
            json=_payload(purchase_date="2024-01-15T00:00:00Z", useful_years=3),
            headers=auth_headers,
        ).get_json()
        detail = client.get(f"/api/v1/assets/{created['id']}", headers=auth_headers).get_json()

        schedule = detail["schedule"]
        assert len(schedule) == 3
        # 900 / 3 = 300 per year; the last row absorbs rounding exactly.
        assert [row["depreciation"] for row in schedule] == [
            "300.000",
            "300.000",
            "300.000",
        ]
        assert schedule[-1]["cumulative"] == "900.000"
        assert schedule[-1]["book_value"] == "100.000"
        assert detail["annual_depreciation"] == "300.000"

    def test_fully_depreciated_asset_clamps_at_salvage(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        created = client.post(
            "/api/v1/assets",
            json=_payload(purchase_date="2015-01-15T00:00:00Z", useful_years=5),
            headers=auth_headers,
        ).get_json()
        assert created["accumulated_depreciation"] == "900.000"
        assert created["book_value"] == "100.000"

    def test_future_purchase_has_zero_depreciation(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        created = client.post(
            "/api/v1/assets",
            json=_payload(purchase_date="2027-01-15T00:00:00Z"),
            headers=auth_headers,
        ).get_json()
        assert created["accumulated_depreciation"] == "0.000"
        assert created["book_value"] == "1000.000"

    def test_get_unknown_and_idor(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        created = client.post("/api/v1/assets", json=_payload(), headers=auth_headers).get_json()
        assert (
            client.get(f"/api/v1/assets/{created['id']}", headers=second_user_headers).status_code
            == 404
        )
        assert client.get("/api/v1/assets/zzz", headers=auth_headers).status_code == 422
        assert (
            client.get("/api/v1/assets/64b64f2f9e3f1a2b3c4d5e6f", headers=auth_headers).status_code
            == 404
        )


class TestDeleteAsset:
    def test_delete_then_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = client.post("/api/v1/assets", json=_payload(), headers=auth_headers).get_json()
        assert (
            client.delete(f"/api/v1/assets/{created['id']}", headers=auth_headers).status_code
            == 204
        )
        assert (
            client.get(f"/api/v1/assets/{created['id']}", headers=auth_headers).status_code == 404
        )

    def test_delete_foreign_404(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        created = client.post("/api/v1/assets", json=_payload(), headers=auth_headers).get_json()
        assert (
            client.delete(
                f"/api/v1/assets/{created['id']}", headers=second_user_headers
            ).status_code
            == 404
        )

    def test_audit_trail(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = client.post("/api/v1/assets", json=_payload(), headers=auth_headers).get_json()
        client.delete(f"/api/v1/assets/{created['id']}", headers=auth_headers)

        from pymongo import MongoClient

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        actions = {entry["action"] for entry in db.audit_logs.find()}
        assert "asset.create" in actions
        assert "asset.delete" in actions
