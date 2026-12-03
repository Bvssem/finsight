"""Imports API tests: CSV/Excel parsing, row validation, rollback, IDOR, audit."""

from __future__ import annotations

import io

from flask.testing import FlaskClient
from openpyxl import Workbook

CSV_HEADER = "date,type,amount,category,note"


def _csv(content_rows: list[str], header: str = CSV_HEADER) -> bytes:
    return ("\n".join([header, *content_rows]) + "\n").encode("utf-8")


def _post_csv(
    client: FlaskClient,
    headers: dict[str, str],
    rows: list[str],
    *,
    filename: str = "test.csv",
    account_id: str | None = None,
    header: str = CSV_HEADER,
):
    data = {"file": (io.BytesIO(_csv(rows, header)), filename)}
    if account_id:
        data["account_id"] = account_id
    return client.post(
        "/api/v1/imports", data=data, headers=headers, content_type="multipart/form-data"
    )


def _create_account(
    client: FlaskClient, headers: dict[str, str], name: str = "Compte courant"
) -> str:
    response = client.post(
        "/api/v1/accounts",
        json={"name": name, "type": "bank", "opening_balance": "1000.000"},
        headers=headers,
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["id"]


def _count_transactions(client: FlaskClient, headers: dict[str, str]) -> int:
    return client.get("/api/v1/transactions", headers=headers).get_json()["total"]


class TestCsvImport:
    def test_import_valid_csv(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _post_csv(
            client,
            auth_headers,
            [
                "2026-11-03,expense,45.500,Alimentation,Course du mardi",
                "2026-11-05,income,2000.000,Salaire,Salaire novembre",
            ],
        )
        assert response.status_code == 201, response.get_json()
        body = response.get_json()
        assert body["source"] == "csv"
        assert body["filename"] == "test.csv"
        assert body["status"] == "completed"
        assert body["counts"] == {"rows": 2, "imported": 2, "skipped": 0}
        assert body["account"] is None
        assert body["version"] == 1

        listing = client.get("/api/v1/transactions", headers=auth_headers).get_json()
        assert listing["total"] == 2
        notes = {item["note"] for item in listing["items"]}
        assert notes == {"Course du mardi", "Salaire novembre"}

    def test_semicolon_separator_is_rejected_cleanly(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        # Only comma-separated CSV is supported: a semicolon header row has a
        # single column, which is reported as a missing-columns error (415).
        response = _post_csv(
            client,
            auth_headers,
            ["2026-11-03;depense;12.250;Alimentation;Marche"],
            header="date;type;montant;categorie;libelle",
        )
        assert response.status_code == 415
        assert response.get_json()["error"]["code"] == "import_invalid_file"

    def test_french_headers_csv(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _post_csv(
            client,
            auth_headers,
            ["2026-11-03,depense,12.250,Alimentation,Marche"],
            header="date,type,montant,categorie,libelle",
        )
        assert response.status_code == 201, response.get_json()
        body = response.get_json()
        assert body["counts"] == {"rows": 1, "imported": 1, "skipped": 0}
        listing = client.get("/api/v1/transactions", headers=auth_headers).get_json()
        assert listing["items"][0]["amount"] == "12.250"
        assert listing["items"][0]["type"] == "expense"

    def test_import_with_account(self, client: FlaskClient, auth_headers: dict[str, str]):
        account_id = _create_account(client, auth_headers)
        response = _post_csv(
            client,
            auth_headers,
            ["2026-11-03,expense,10.000,Transport,Taxi"],
            account_id=account_id,
        )
        assert response.status_code == 201
        body = response.get_json()
        assert body["account"]["id"] == account_id
        assert body["account"]["name"] == "Compte courant"

        listing = client.get(
            "/api/v1/transactions", query_string={"account_id": account_id}, headers=auth_headers
        )
        assert listing.get_json()["total"] == 1

    def test_import_unknown_account_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _post_csv(
            client,
            auth_headers,
            ["2026-11-03,expense,10.000,Transport,Taxi"],
            account_id="64b64f2f9e3f1a2b3c4d5e6f",
        )
        assert response.status_code == 404
        assert response.get_json()["error"]["code"] == "account_not_found"

    def test_row_errors_are_all_or_nothing(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _post_csv(
            client,
            auth_headers,
            [
                "2026-11-03,expense,45.500,Alimentation,OK",
                "2026-13-99,expense,10.000,Alimentation,bad date",
                "2026-11-04,expense,abc,Alimentation,bad amount",
                "2026-11-05,expense,10.000,Inconnue,unknown category",
            ],
        )
        assert response.status_code == 422
        body = response.get_json()
        assert body["error"]["code"] == "import_row_errors"
        details = body["error"]["details"]
        assert details["import_id"]
        errors = {(error["row"], error["field"]) for error in details["errors"]}
        assert (3, "date") in errors
        assert (4, "amount") in errors
        assert (5, "category") in errors

        # Nothing was imported.
        assert _count_transactions(client, auth_headers) == 0

        # The failed attempt is kept in history with its row errors.
        history = client.get("/api/v1/imports", headers=auth_headers).get_json()
        assert history["total"] == 1
        failed = history["items"][0]
        assert failed["status"] == "failed"
        assert failed["counts"] == {"rows": 4, "imported": 0, "skipped": 0}
        assert len(failed["row_errors"]) == 3

    def test_header_only_file_is_empty(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _post_csv(client, auth_headers, [])
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "import_empty"

    def test_missing_required_columns(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _post_csv(client, auth_headers, ["2026-11-03,45.5"], header="date,amount")
        assert response.status_code == 415
        assert response.get_json()["error"]["code"] == "import_invalid_file"

    def test_bad_extension_is_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        data = {"file": (io.BytesIO(b"\x00\x01\x02binary junk"), "photo.jpg")}
        response = client.post(
            "/api/v1/imports", data=data, headers=auth_headers, content_type="multipart/form-data"
        )
        assert response.status_code == 415
        assert response.get_json()["error"]["code"] == "import_invalid_file"

    def test_file_too_large_413(self, client: FlaskClient, auth_headers: dict[str, str]):
        huge_note = "x" * (2 * 1024 * 1024 + 100)
        response = _post_csv(
            client, auth_headers, [f"2026-11-03,expense,10.000,Alimentation,{huge_note}"]
        )
        assert response.status_code == 413
        assert response.get_json()["error"]["code"] == "import_file_too_large"

    def test_json_csv_variant(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.post(
            "/api/v1/imports",
            json={
                "filename": "export-banque",
                "content": (
                    "date,type,amount,category,note\n" "2026-11-03,expense,9.500,Transport,Bus\n"
                ),
                "account_id": None,
            },
            headers=auth_headers,
        )
        assert response.status_code == 201, response.get_json()
        body = response.get_json()
        assert body["filename"] == "export-banque.csv"  # .csv appended
        assert body["counts"] == {"rows": 1, "imported": 1, "skipped": 0}

    def test_missing_file_part(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.post(
            "/api/v1/imports", data={}, headers=auth_headers, content_type="multipart/form-data"
        )
        assert response.status_code == 400


class TestExcelImport:
    def test_import_xlsx(self, client: FlaskClient, auth_headers: dict[str, str]):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["Date", "Type", "Amount", "Category", "Note"])
        sheet.append(["2026-11-03", "expense", "45.500", "Alimentation", "Semaine"])
        sheet.append(["2026-11-05", "income", "1500.000", "Salaire", "Novembre"])
        buffer = io.BytesIO()
        workbook.save(buffer)
        buffer.seek(0)

        response = client.post(
            "/api/v1/imports",
            data={"file": (buffer, "export.xlsx")},
            headers=auth_headers,
            content_type="multipart/form-data",
        )
        assert response.status_code == 201, response.get_json()
        body = response.get_json()
        assert body["source"] == "excel"
        assert body["counts"] == {"rows": 2, "imported": 2, "skipped": 0}

    def test_xlsx_signature_mismatch(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.post(
            "/api/v1/imports",
            data={"file": (io.BytesIO(b"not a zip at all"), "fake.xlsx")},
            headers=auth_headers,
            content_type="multipart/form-data",
        )
        assert response.status_code == 415


class TestRollback:
    def test_rollback_deletes_imported_transactions(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        response = _post_csv(
            client,
            auth_headers,
            [
                "2026-11-03,expense,45.500,Alimentation,Course",
                "2026-11-04,expense,20.000,Transport,Metro",
            ],
        )
        import_id = response.get_json()["id"]
        assert _count_transactions(client, auth_headers) == 2

        rollback = client.post(f"/api/v1/imports/{import_id}/rollback", headers=auth_headers)
        assert rollback.status_code == 200
        body = rollback.get_json()
        assert body["status"] == "rolled_back"
        assert body["version"] == 2

        assert _count_transactions(client, auth_headers) == 0

        # Double rollback is rejected.
        second = client.post(f"/api/v1/imports/{import_id}/rollback", headers=auth_headers)
        assert second.status_code == 409
        assert second.get_json()["error"]["code"] == "import_already_rolled_back"

    def test_rollback_failed_import_conflict(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _post_csv(client, auth_headers, ["2026-11-03,expense,xx,Alimentation,bad"])
        history = client.get("/api/v1/imports", headers=auth_headers).get_json()
        failed_id = history["items"][0]["id"]

        response = client.post(f"/api/v1/imports/{failed_id}/rollback", headers=auth_headers)
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "import_not_rollable"

    def test_rollback_only_removes_that_import(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        first = _post_csv(client, auth_headers, ["2026-11-03,expense,10.000,Transport,Bus"])
        _post_csv(client, auth_headers, ["2026-11-04,expense,20.000,Transport,Metro"])
        assert _count_transactions(client, auth_headers) == 2

        client.post(f"/api/v1/imports/{first.get_json()['id']}/rollback", headers=auth_headers)
        assert _count_transactions(client, auth_headers) == 1


class TestHistoryAndIdor:
    def test_history_pagination(self, client: FlaskClient, auth_headers: dict[str, str]):
        for day in (3, 4, 5):
            _post_csv(client, auth_headers, [f"2026-11-0{day},expense,10.000,Transport,Bus"])
        page = client.get(
            "/api/v1/imports", query_string={"page": 1, "page_size": 2}, headers=auth_headers
        ).get_json()
        assert page["total"] == 3
        assert len(page["items"]) == 2
        assert page["page"] == 1

        detail = client.get(f"/api/v1/imports/{page['items'][0]['id']}", headers=auth_headers)
        assert detail.status_code == 200

    def test_idor_import_hidden(
        self, client: FlaskClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
    ):
        created = _post_csv(client, auth_headers, ["2026-11-03,expense,10.000,Transport,Bus"])
        import_id = created.get_json()["id"]

        # Another user sees nothing: 404, no existence leak.
        for method, path in (
            ("GET", f"/api/v1/imports/{import_id}"),
            ("POST", f"/api/v1/imports/{import_id}/rollback"),
        ):
            response = getattr(client, method.lower())(path, headers=second_user_headers)
            assert response.status_code == 404

        foreign_history = client.get("/api/v1/imports", headers=second_user_headers).get_json()
        assert foreign_history["total"] == 0

    def test_malformed_id_422(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get("/api/v1/imports/zzz", headers=auth_headers)
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "invalid_id"

    def test_audit_trail(
        self, client: FlaskClient, auth_headers: dict[str, str], registered: dict[str, object]
    ):
        _post_csv(client, auth_headers, ["2026-11-03,expense,10.000,Transport,Bus"])
        from pymongo import MongoClient

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        actions = [entry["action"] for entry in db.audit_logs.find()]
        assert "import.create" in actions
