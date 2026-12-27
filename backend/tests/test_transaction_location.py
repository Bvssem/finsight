"""Optional latitude/longitude on transactions (Task 10).

Covers the full surface the field touches: create/update validation (WGS84
ranges, the both-or-neither pair rule), serialization, the ``has_location``
list filter, CSV/Excel import (aliases, French decimal comma, row errors),
offline sync push (create, clear, per-item error) and the account data
export. Ownership is unchanged but re-asserted here on the new fields.
"""

from __future__ import annotations

import io
from typing import Any

from flask.testing import FlaskClient
from openpyxl import Workbook

TRANSACTION = {
    "type": "expense",
    "amount": "125.500",
    "date": "2026-12-01T00:00:00Z",
}

TUNIS = {"latitude": 36.8065, "longitude": 10.1815}


def _create(client: FlaskClient, headers: dict[str, str], **overrides: Any):
    return client.post("/api/v1/transactions", json={**TRANSACTION, **overrides}, headers=headers)


def _category_id(client: FlaskClient, headers: dict[str, str], name: str) -> str:
    listing = client.get("/api/v1/categories", headers=headers).get_json()
    return next(str(item["id"]) for item in listing["items"] if item["name"] == name)


class TestCreateLocation:
    def test_create_with_coordinates_roundtrip(self, client, auth_headers):
        response = _create(client, auth_headers, note="Courses Monoprix", **TUNIS)
        assert response.status_code == 201
        body = response.get_json()
        assert body["latitude"] == 36.8065
        assert body["longitude"] == 10.1815

        # GET serializes the pair too.
        fetched = client.get(f"/api/v1/transactions/{body['id']}", headers=auth_headers).get_json()
        assert fetched["latitude"] == 36.8065
        assert fetched["longitude"] == 10.1815

    def test_create_without_coordinates_leaves_them_null(self, client, auth_headers):
        response = _create(client, auth_headers)
        assert response.status_code == 201
        body = response.get_json()
        assert body["latitude"] is None
        assert body["longitude"] is None

    def test_latitude_out_of_range_rejected(self, client, auth_headers):
        assert _create(client, auth_headers, latitude=90.01, longitude=10.0).status_code == 422
        assert _create(client, auth_headers, latitude=-90.01, longitude=10.0).status_code == 422

    def test_longitude_out_of_range_rejected(self, client, auth_headers):
        assert _create(client, auth_headers, latitude=36.8, longitude=180.01).status_code == 422
        assert _create(client, auth_headers, latitude=36.8, longitude=-180.01).status_code == 422

    def test_boundary_values_are_accepted(self, client, auth_headers):
        response = _create(client, auth_headers, latitude=-90.0, longitude=-180.0)
        assert response.status_code == 201
        response = _create(client, auth_headers, latitude=90.0, longitude=180.0)
        assert response.status_code == 201

    def test_half_pair_rejected(self, client, auth_headers):
        only_lat = _create(client, auth_headers, latitude=36.8065)
        assert only_lat.status_code == 422
        assert only_lat.get_json()["error"]["code"] == "validation_error"
        only_lng = _create(client, auth_headers, longitude=10.1815)
        assert only_lng.status_code == 422

    def test_not_a_number_rejected(self, client, auth_headers):
        response = _create(client, auth_headers, latitude="nord", longitude=10.0)
        assert response.status_code == 422

    def test_not_finite_number_rejected(self, client, auth_headers):
        # Flask's JSON codec serializes NaN/Infinity literals; the schema's
        # range constraints must still refuse them.
        response = client.post(
            "/api/v1/transactions",
            json={**TRANSACTION, "latitude": float("nan"), "longitude": 10.0},
            headers=auth_headers,
        )
        assert response.status_code == 422
        response = client.post(
            "/api/v1/transactions",
            json={**TRANSACTION, "latitude": float("inf"), "longitude": 10.0},
            headers=auth_headers,
        )
        assert response.status_code == 422


class TestUpdateLocation:
    def test_set_location_on_existing_transaction(self, client, auth_headers):
        created = _create(client, auth_headers).get_json()
        response = client.patch(
            f"/api/v1/transactions/{created['id']}",
            json=TUNIS,
            headers=auth_headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["latitude"] == 36.8065
        assert body["longitude"] == 10.1815
        assert body["version"] == created["version"] + 1

    def test_clear_location_with_null_pair(self, client, auth_headers):
        created = _create(client, auth_headers, **TUNIS).get_json()
        response = client.patch(
            f"/api/v1/transactions/{created['id']}",
            json={"latitude": None, "longitude": None},
            headers=auth_headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["latitude"] is None
        assert body["longitude"] is None

    def test_update_half_pair_rejected(self, client, auth_headers):
        created = _create(client, auth_headers).get_json()
        response = client.patch(
            f"/api/v1/transactions/{created['id']}",
            json={"latitude": 36.8065},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_update_out_of_range_rejected(self, client, auth_headers):
        created = _create(client, auth_headers).get_json()
        response = client.patch(
            f"/api/v1/transactions/{created['id']}",
            json={"latitude": 91.0, "longitude": 10.0},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_update_moving_the_pin(self, client, auth_headers):
        created = _create(client, auth_headers, **TUNIS).get_json()
        response = client.patch(
            f"/api/v1/transactions/{created['id']}",
            json={"latitude": 35.8256, "longitude": 10.6084},  # Nabeul
            headers=auth_headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["latitude"] == 35.8256
        assert body["longitude"] == 10.6084

    def test_foreign_transaction_is_not_updatable(self, client, auth_headers, second_user_headers):
        # IDOR: the coordinates of another user's transaction stay untouchable.
        foreign = _create(client, second_user_headers, **TUNIS).get_json()
        response = client.patch(
            f"/api/v1/transactions/{foreign['id']}",
            json={"latitude": 0.0, "longitude": 0.0},
            headers=auth_headers,
        )
        assert response.status_code == 404
        assert response.get_json()["error"]["code"] == "not_found"


class TestListLocationFilter:
    def test_has_location_true_returns_only_geolocated(self, client, auth_headers):
        _create(client, auth_headers, note="sans position")
        _create(client, auth_headers, note="avec position", **TUNIS)
        listing = client.get(
            "/api/v1/transactions", query_string={"has_location": "true"}, headers=auth_headers
        ).get_json()
        assert listing["total"] == 1
        assert listing["items"][0]["note"] == "avec position"

    def test_has_location_false_returns_only_unlocated(self, client, auth_headers):
        _create(client, auth_headers, note="sans position")
        _create(client, auth_headers, note="avec position", **TUNIS)
        listing = client.get(
            "/api/v1/transactions", query_string={"has_location": "false"}, headers=auth_headers
        ).get_json()
        assert listing["total"] == 1
        assert listing["items"][0]["note"] == "sans position"

    def test_filter_combines_with_type_and_category(
        self, client, auth_headers, second_user_headers
    ):
        # Another user's geolocated transaction must never leak in.
        food = _category_id(client, auth_headers, "Alimentation")
        _create(client, auth_headers, category_id=food, **TUNIS)
        _create(client, auth_headers, type="income", amount="1800.000", **TUNIS)
        _create(client, second_user_headers, **TUNIS)

        listing = client.get(
            "/api/v1/transactions",
            query_string={"has_location": "true", "type": "expense", "category_id": food},
            headers=auth_headers,
        ).get_json()
        assert listing["total"] == 1
        assert listing["items"][0]["category"]["id"] == food

    def test_invalid_has_location_value_rejected(self, client, auth_headers):
        response = client.get(
            "/api/v1/transactions",
            query_string={"has_location": "peut-etre"},
            headers=auth_headers,
        )
        assert response.status_code == 422


class TestImportLocation:
    HEADER = "date,type,amount,category,note,latitude,longitude"

    def _post_csv(self, client, headers, rows, header=HEADER, filename="geo.csv"):
        content = "\n".join([header, *rows]) + "\n"
        return client.post(
            "/api/v1/imports",
            data={"file": (io.BytesIO(content.encode("utf-8")), filename)},
            headers=headers,
            content_type="multipart/form-data",
        )

    def test_csv_import_with_coordinates(self, client, auth_headers):
        response = self._post_csv(
            client,
            auth_headers,
            ["2026-12-01,expense,45.500,Alimentation,Courses Monoprix,36.8065,10.1815"],
        )
        assert response.status_code == 201
        listing = client.get(
            "/api/v1/transactions", query_string={"has_location": "true"}, headers=auth_headers
        ).get_json()
        assert listing["total"] == 1
        item = listing["items"][0]
        assert item["latitude"] == 36.8065
        assert item["longitude"] == 10.1815
        assert item["note"] == "Courses Monoprix"

    def test_csv_aliases_and_french_decimal_comma(self, client, auth_headers):
        # French decimal commas survive in CSV only inside quoted cells
        # (the comma is the field separator).
        response = self._post_csv(
            client,
            auth_headers,
            ['01/12/2026,depense,45.500,Alimentation,Carrefour,"36,8065","10,1815"'],
            header="date,type,montant,categorie,note,lat,lng",
        )
        assert response.status_code == 201
        listing = client.get(
            "/api/v1/transactions", query_string={"has_location": "true"}, headers=auth_headers
        ).get_json()
        assert listing["items"][0]["latitude"] == 36.8065
        assert listing["items"][0]["longitude"] == 10.1815

    def test_rows_without_coordinates_import_untouched(self, client, auth_headers):
        response = self._post_csv(
            client, auth_headers, ["2026-12-01,expense,45.500,Alimentation,,,"]
        )
        assert response.status_code == 201
        listing = client.get(
            "/api/v1/transactions", query_string={"has_location": "true"}, headers=auth_headers
        ).get_json()
        assert listing["total"] == 0

    def test_out_of_range_latitude_fails_the_whole_file(self, client, auth_headers):
        response = self._post_csv(
            client,
            auth_headers,
            [
                "2026-12-01,expense,45.500,Alimentation,ok,36.8065,10.1815",
                "2026-12-02,expense,10.000,Alimentation,bad,91.5,10.0",
            ],
        )
        assert response.status_code == 422
        details = response.get_json()["error"]["details"]
        assert details["errors"][0]["field"] == "latitude"
        # Nothing was imported (all-or-nothing rule).
        listing = client.get("/api/v1/transactions", headers=auth_headers).get_json()
        assert listing["total"] == 0

    def test_half_pair_row_fails_with_field_detail(self, client, auth_headers):
        response = self._post_csv(
            client,
            auth_headers,
            ["2026-12-01,expense,45.500,Alimentation,only lat,36.8065,"],
        )
        assert response.status_code == 422
        details = response.get_json()["error"]["details"]
        assert details["errors"][0]["field"] == "longitude"
        assert "together" in details["errors"][0]["message"]

    def test_not_a_number_coordinates_fail(self, client, auth_headers):
        response = self._post_csv(
            client,
            auth_headers,
            ["2026-12-01,expense,45.500,Alimentation,nord,north,10.0"],
        )
        assert response.status_code == 422
        details = response.get_json()["error"]["details"]
        assert details["errors"][0]["field"] == "coordinates"

    def test_half_mapped_header_rejected_as_file_error(self, client, auth_headers):
        response = self._post_csv(
            client,
            auth_headers,
            ["2026-12-01,expense,45.500,Alimentation,orphan lat,36.8065"],
            header="date,type,amount,category,note,latitude",
        )
        assert response.status_code == 415
        assert response.get_json()["error"]["code"] == "import_invalid_file"

    def test_analyze_dry_run_reports_coordinate_rows(self, client, auth_headers):
        content = (
            "date,type,amount,category,note,latitude,longitude\n"
            "2026-12-01,expense,45.500,Alimentation,ok,36.8065,10.1815\n"
            "2026-12-02,expense,10.000,Alimentation,bad,95.0,10.0\n"
        )
        response = client.post(
            "/api/v1/imports/analyze",
            data={"file": (io.BytesIO(content.encode("utf-8")), "analyze.csv")},
            headers=auth_headers,
            content_type="multipart/form-data",
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["valid"] == 1
        assert body["invalid"][0]["field"] == "latitude"

    def test_excel_import_with_coordinates(self, client, auth_headers):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["date", "type", "amount", "category", "note", "latitude", "longitude"])
        sheet.append(["2026-12-01", "expense", 45.5, "Alimentation", "Courses", 36.8065, 10.1815])
        buffer = io.BytesIO()
        workbook.save(buffer)
        buffer.seek(0)
        response = client.post(
            "/api/v1/imports",
            data={"file": (buffer, "geo.xlsx")},
            headers=auth_headers,
            content_type="multipart/form-data",
        )
        assert response.status_code == 201
        listing = client.get(
            "/api/v1/transactions", query_string={"has_location": "true"}, headers=auth_headers
        ).get_json()
        assert listing["items"][0]["latitude"] == 36.8065
        assert listing["items"][0]["longitude"] == 10.1815


class TestSyncLocation:
    def test_offline_create_carries_coordinates(self, client, auth_headers):
        items = [
            {
                "op": "create",
                "client_id": "device1-geo-0001",
                "data": {**TRANSACTION, "note": "offline geo", **TUNIS},
            }
        ]
        response = client.post("/api/v1/sync/push", json={"items": items}, headers=auth_headers)
        assert response.status_code == 200
        result = response.get_json()["results"][0]
        assert result["status"] == "applied"
        assert result["transaction"]["latitude"] == 36.8065
        assert result["transaction"]["longitude"] == 10.1815

    def test_offline_update_clears_and_replays_idempotently(self, client, auth_headers):
        items = [
            {
                "op": "create",
                "client_id": "device1-geo-0002",
                "data": {**TRANSACTION, **TUNIS},
            }
        ]
        created = client.post(
            "/api/v1/sync/push", json={"items": items}, headers=auth_headers
        ).get_json()
        transaction_id = created["results"][0]["transaction"]["id"]

        updates = [
            {
                "op": "update",
                "client_id": "device1-geo-0003",
                "transaction_id": transaction_id,
                "data": {"latitude": None, "longitude": None},
            }
        ]
        response = client.post("/api/v1/sync/push", json={"items": updates}, headers=auth_headers)
        assert response.status_code == 200
        result = response.get_json()["results"][0]
        assert result["status"] == "applied"
        assert result["transaction"]["latitude"] is None
        assert result["transaction"]["longitude"] is None

    def test_offline_invalid_coordinates_are_a_per_item_error(self, client, auth_headers):
        items = [
            {
                "op": "create",
                "client_id": "device1-geo-0004",
                "data": {**TRANSACTION, "latitude": 120.0, "longitude": 10.0},
            }
        ]
        response = client.post("/api/v1/sync/push", json={"items": items}, headers=auth_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["failed"] == 1
        assert body["results"][0]["status"] == "error"
        assert body["results"][0]["error"]["code"] == "validation_error"

    def test_pull_serializes_coordinates(self, client, auth_headers):
        _create(client, auth_headers, **TUNIS)
        pulled = client.get("/api/v1/sync/pull", headers=auth_headers).get_json()
        assert pulled["items"][0]["latitude"] == 36.8065
        assert pulled["items"][0]["longitude"] == 10.1815


class TestExportLocation:
    def test_account_export_contains_coordinates(self, client, auth_headers):
        _create(client, auth_headers, note="exported pin", **TUNIS)
        export = client.get("/api/v1/users/me/export", headers=auth_headers).get_json()
        transactions = export["transactions"]
        assert len(transactions) == 1
        assert transactions[0]["latitude"] == 36.8065
        assert transactions[0]["longitude"] == 10.1815
