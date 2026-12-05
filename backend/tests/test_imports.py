"""Imports API tests: CSV/Excel parsing, row validation, rollback, IDOR, audit,
duplicate detection and dry-run analysis (Phase 1)."""

from __future__ import annotations

import io
from typing import ClassVar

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
    skip_duplicates: bool | None = None,
):
    data = {"file": (io.BytesIO(_csv(rows, header)), filename)}
    if account_id:
        data["account_id"] = account_id
    if skip_duplicates is not None:
        data["skip_duplicates"] = "true" if skip_duplicates else "false"
    return client.post(
        "/api/v1/imports", data=data, headers=headers, content_type="multipart/form-data"
    )


def _analyze_csv(
    client: FlaskClient,
    headers: dict[str, str],
    rows: list[str],
    *,
    account_id: str | None = None,
    header: str = CSV_HEADER,
):
    data = {"file": (io.BytesIO(_csv(rows, header)), "analyze.csv")}
    if account_id:
        data["account_id"] = account_id
    return client.post(
        "/api/v1/imports/analyze",
        data=data,
        headers=headers,
        content_type="multipart/form-data",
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
        assert body["counts"] == {"rows": 2, "imported": 2, "skipped": 0, "duplicates": 0}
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
        assert body["counts"] == {"rows": 1, "imported": 1, "skipped": 0, "duplicates": 0}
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
        assert failed["counts"] == {"rows": 4, "imported": 0, "skipped": 0, "duplicates": 0}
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
        assert body["counts"] == {"rows": 1, "imported": 1, "skipped": 0, "duplicates": 0}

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
        assert body["counts"] == {"rows": 2, "imported": 2, "skipped": 0, "duplicates": 0}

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


class TestDuplicateDetection:
    """Phase 1: duplicate key = (account, date, type, exact TND amount,
    category); the note is not part of the key. Duplicates are skipped by
    default (skip_duplicates=true) and counted either way."""

    ROWS: ClassVar[list[str]] = [
        "2026-11-03,expense,45.500,Alimentation,Course du mardi",
        "2026-11-05,income,2000.000,Salaire,Salaire novembre",
    ]

    def test_reimport_skips_duplicates_by_default(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        first = _post_csv(client, auth_headers, self.ROWS)
        assert first.status_code == 201
        assert _count_transactions(client, auth_headers) == 2

        second = _post_csv(client, auth_headers, self.ROWS)
        assert second.status_code == 201, second.get_json()
        body = second.get_json()
        assert body["counts"] == {"rows": 2, "imported": 0, "skipped": 2, "duplicates": 2}
        assert _count_transactions(client, auth_headers) == 2  # nothing double-counted

    def test_skip_duplicates_false_imports_everything(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _post_csv(client, auth_headers, self.ROWS)

        second = _post_csv(client, auth_headers, self.ROWS, skip_duplicates=False)
        assert second.status_code == 201, second.get_json()
        body = second.get_json()
        assert body["counts"] == {"rows": 2, "imported": 2, "skipped": 0, "duplicates": 2}
        assert _count_transactions(client, auth_headers) == 4

    def test_skip_duplicates_false_json_variant(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _post_csv(client, auth_headers, self.ROWS)
        response = client.post(
            "/api/v1/imports",
            json={
                "filename": "again.csv",
                "content": "date,type,amount,category,note\n" + "\n".join(self.ROWS) + "\n",
                "account_id": None,
                "skip_duplicates": False,
            },
            headers=auth_headers,
        )
        assert response.status_code == 201, response.get_json()
        assert response.get_json()["counts"]["imported"] == 2
        assert response.get_json()["counts"]["duplicates"] == 2

    def test_in_file_duplicates(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _post_csv(
            client,
            auth_headers,
            [
                "2026-11-03,expense,45.500,Alimentation,Premiere",
                "2026-11-04,expense,12.000,Transport,Metro",
                "2026-11-03,expense,45.500,Alimentation,Repetee",  # in-file duplicate
            ],
        )
        assert response.status_code == 201, response.get_json()
        body = response.get_json()
        assert body["counts"] == {"rows": 3, "imported": 2, "skipped": 1, "duplicates": 1}
        # The FIRST occurrence is kept, the later one skipped.
        listing = client.get("/api/v1/transactions", headers=auth_headers).get_json()
        notes = {item["note"] for item in listing["items"]}
        assert notes == {"Premiere", "Metro"}

    def test_note_is_not_part_of_the_key(self, client: FlaskClient, auth_headers: dict[str, str]):
        _post_csv(client, auth_headers, ["2026-11-03,expense,45.500,Alimentation,Note A"])
        second = _post_csv(client, auth_headers, ["2026-11-03,expense,45.500,Alimentation,Note B"])
        assert second.get_json()["counts"]["duplicates"] == 1

    def test_amount_must_match_exactly(self, client: FlaskClient, auth_headers: dict[str, str]):
        _post_csv(client, auth_headers, ["2026-11-03,expense,45.500,Alimentation,Original"])
        second = _post_csv(
            client, auth_headers, ["2026-11-03,expense,45.501,Alimentation,Un millieme"]
        )
        counts = second.get_json()["counts"]
        assert counts == {"rows": 1, "imported": 1, "skipped": 0, "duplicates": 0}

    def test_other_users_transaction_is_not_a_duplicate(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        _post_csv(client, auth_headers, self.ROWS)

        # The very same file for another user: no duplicates for her.
        response = _post_csv(client, second_user_headers, self.ROWS)
        assert response.status_code == 201, response.get_json()
        assert response.get_json()["counts"]["duplicates"] == 0
        assert response.get_json()["counts"]["imported"] == 2

    def test_different_account_is_not_a_duplicate(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        account_id = _create_account(client, auth_headers)
        _post_csv(client, auth_headers, ["2026-11-03,expense,45.500,Alimentation,Sans compte"])

        # Same key but targeting the account: the account is part of the key.
        response = _post_csv(
            client,
            auth_headers,
            ["2026-11-03,expense,45.500,Alimentation,Avec compte"],
            account_id=account_id,
        )
        assert response.status_code == 201, response.get_json()
        assert response.get_json()["counts"]["duplicates"] == 0

    def test_all_duplicates_import_recorded_with_zero(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _post_csv(client, auth_headers, self.ROWS)
        second = _post_csv(client, auth_headers, self.ROWS)
        import_id = second.get_json()["id"]

        # The empty import is in history and rollable (deletes nothing).
        rollback = client.post(f"/api/v1/imports/{import_id}/rollback", headers=auth_headers)
        assert rollback.status_code == 200
        assert _count_transactions(client, auth_headers) == 2

    def test_audit_trail_counts_duplicates(
        self, client: FlaskClient, auth_headers: dict[str, str], registered: dict[str, object]
    ):
        from pymongo import MongoClient

        _post_csv(client, auth_headers, self.ROWS)
        _post_csv(client, auth_headers, self.ROWS)

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        entries = [e for e in db.audit_logs.find() if e["action"] == "import.create"]
        assert len(entries) == 2
        latest = entries[-1]
        assert latest["details"]["duplicates"] == 2
        assert latest["details"]["skip_duplicates"] is True

    def test_skip_duplicates_bad_value_422(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _post_csv(client, auth_headers, self.ROWS, skip_duplicates=None)
        assert response.status_code == 201  # omitted -> default true
        data = {"file": (io.BytesIO(_csv(self.ROWS)), "bad.csv"), "skip_duplicates": "maybe"}
        response = client.post(
            "/api/v1/imports", data=data, headers=auth_headers, content_type="multipart/form-data"
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "validation_error"


class TestAnalyzeDryRun:
    """POST /imports/analyze: same pipeline, nothing persisted."""

    def test_analyze_reports_duplicates_without_importing(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _post_csv(
            client,
            auth_headers,
            [
                "2026-11-03,expense,45.500,Alimentation,Deja la",
                "2026-11-05,income,2000.000,Salaire,Novembre",
            ],
        )
        analysis = _analyze_csv(
            client,
            auth_headers,
            [
                "2026-11-03,expense,45.500,Alimentation,Deja la",  # existing
                "2026-11-03,expense,45.500,Alimentation,Deja la",  # in_file too
                "2026-11-06,expense,10.000,Transport,Nouveau",
                "2026-13-99,expense,5.000,Transport,date invalide",  # invalid
            ],
        )
        assert analysis.status_code == 200, analysis.get_json()
        body = analysis.get_json()
        assert body["rows"] == 4
        assert body["valid"] == 3
        assert body["fresh"] == 1
        assert len(body["invalid"]) == 1
        assert body["invalid"][0]["row"] == 5
        assert body["invalid"][0]["field"] == "date"
        reasons = {(d["row"], d["reason"]) for d in body["duplicates"]}
        assert reasons == {(3, "in_file"), (2, "existing")}
        duplicate = next(d for d in body["duplicates"] if d["row"] == 2)
        assert duplicate["amount"] == "45.500"
        assert duplicate["category"] == "alimentation"
        assert duplicate["type"] == "expense"

        # Dry run: nothing was created.
        assert _count_transactions(client, auth_headers) == 2
        history = client.get("/api/v1/imports", headers=auth_headers).get_json()
        assert history["total"] == 1  # only the real import above

    def test_analyze_json_variant(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.post(
            "/api/v1/imports/analyze",
            json={
                "filename": "check.csv",
                "content": "date,type,amount,category,note\n"
                "2026-11-03,expense,9.500,Transport,Bus\n",
                "account_id": None,
            },
            headers=auth_headers,
        )
        assert response.status_code == 200, response.get_json()
        body = response.get_json()
        assert body["rows"] == 1
        assert body["valid"] == 1
        assert body["fresh"] == 1
        assert body["duplicates"] == []
        assert _count_transactions(client, auth_headers) == 0

    def test_analyze_requires_auth(self, client: FlaskClient):
        response = client.post(
            "/api/v1/imports/analyze",
            json={"filename": "x.csv", "content": "date,type,amount,category\n"},
        )
        assert response.status_code == 401

    def test_analyze_bad_account_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _analyze_csv(
            client,
            auth_headers,
            ["2026-11-03,expense,10.000,Transport,Taxi"],
            account_id="64b64f2f9e3f1a2b3c4d5e6f",
        )
        assert response.status_code == 404

    def test_analyze_audit_trail(
        self, client: FlaskClient, auth_headers: dict[str, str], registered: dict[str, object]
    ):
        from pymongo import MongoClient

        _analyze_csv(client, auth_headers, ["2026-11-03,expense,10.000,Transport,Bus"])
        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        actions = [entry["action"] for entry in db.audit_logs.find()]
        assert "import.analyze" in actions
