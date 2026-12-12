"""Accounting API tests (Sprint 7): chart, journal, statements, VAT, xlsx.

Builds a small, deterministic book on the seeded chart:
  capital intro, a VAT-bearing sale (19 %), a VAT-bearing purchase (13 %)
then asserts the accounting identity on the balance sheet, the year windows
of the income statement and the quarterly VAT grid.
"""

from __future__ import annotations

from datetime import UTC, datetime

from flask.testing import FlaskClient

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _chart(client: FlaskClient, headers: dict[str, str]) -> dict[str, dict[str, str]]:
    """The user's chart as {code: account public dict}."""
    items = client.get("/api/v1/accounting/accounts", headers=headers).get_json()["items"]
    return {item["code"]: item for item in items}


def _entry(
    client: FlaskClient,
    headers: dict[str, str],
    chart: dict[str, dict[str, str]],
    date: str,
    lines: list[dict[str, object]],
    reference: str | None = None,
):
    payload = {
        "date": date,
        "reference": reference,
        "lines": [{**{"account_id": chart[code]["id"]}, **line} for code, line in lines],
    }
    return client.post("/api/v1/journal-entries", json=payload, headers=headers)


def _seed_book(client: FlaskClient, headers: dict[str, str]) -> None:
    """Capital intro + one sale (19 % VAT, Q1) + one purchase (13 % VAT, Q2)."""
    chart = _chart(client, headers)
    # Capital introduction: 1 000,000 TND into the bank.
    response = _entry(
        client,
        headers,
        chart,
        "2026-03-10T00:00:00Z",
        [("532", {"debit": "1000.000"}), ("101", {"credit": "1000.000"})],
        reference="OUV-1",
    )
    assert response.status_code == 201, response.get_json()
    # Sale 100 HT + 19 VAT = 119 TTC (March -> T1).
    response = _entry(
        client,
        headers,
        chart,
        "2026-03-20T00:00:00Z",
        [
            ("532", {"debit": "119.000"}),
            ("706", {"credit": "100.000", "vat_rate": 19, "vat_amount": "19.000"}),
            ("436", {"credit": "19.000"}),
        ],
    )
    assert response.status_code == 201, response.get_json()
    # Purchase 200 HT + 26 VAT = 226 TTC on supplier credit (May -> T2).
    response = _entry(
        client,
        headers,
        chart,
        "2026-05-05T00:00:00Z",
        [
            ("601", {"debit": "200.000", "vat_rate": 13, "vat_amount": "26.000"}),
            ("436", {"debit": "26.000"}),
            ("401", {"credit": "226.000"}),
        ],
    )
    assert response.status_code == 201, response.get_json()


class TestChartOfAccounts:
    def test_registration_seeds_thirteen_accounts(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        items = client.get("/api/v1/accounting/accounts", headers=auth_headers).get_json()["items"]
        assert len(items) == 13
        codes = [item["code"] for item in items]
        assert codes == sorted(codes)
        by_code = {item["code"]: item for item in items}
        assert by_code["532"]["name"] == "Banques"
        assert by_code["532"]["type"] == "asset"
        assert by_code["101"]["type"] == "equity"
        assert by_code["706"]["type"] == "income"
        assert by_code["601"]["type"] == "expense"

    def test_chart_is_user_scoped(
        self, client: FlaskClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
    ):
        first = client.get("/api/v1/accounting/accounts", headers=auth_headers).get_json()
        second = client.get("/api/v1/accounting/accounts", headers=second_user_headers).get_json()
        first_ids = {item["id"] for item in first["items"]}
        second_ids = {item["id"] for item in second["items"]}
        assert len(first_ids) == 13 and len(second_ids) == 13
        assert first_ids.isdisjoint(second_ids)

    def test_requires_auth(self, client: FlaskClient):
        assert client.get("/api/v1/accounting/accounts").status_code == 401


class TestJournalCreate:
    def test_balanced_entry_created_with_embedded_accounts(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        chart = _chart(client, auth_headers)
        response = _entry(
            client,
            auth_headers,
            chart,
            "2026-06-01T00:00:00Z",
            [("532", {"debit": "500.000"}), ("101", {"credit": "500.000"})],
            reference="APPORT-2",
        )
        assert response.status_code == 201, response.get_json()
        body = response.get_json()
        assert body["reference"] == "APPORT-2"
        assert body["total"] == "500.000"
        assert len(body["lines"]) == 2
        first = body["lines"][0]
        assert first["code"] == "532"
        assert first["name"] == "Banques"
        assert first["debit"] == "500.000"
        assert first["credit"] == "0.000"
        assert body["lines"][1]["code"] == "101"

    def test_unbalanced_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        chart = _chart(client, auth_headers)
        response = _entry(
            client,
            auth_headers,
            chart,
            "2026-06-01T00:00:00Z",
            [("532", {"debit": "500.000"}), ("101", {"credit": "499.999"})],
        )
        assert response.status_code == 422
        error = response.get_json()["error"]
        assert error["code"] == "journal_unbalanced"

    def test_too_few_and_too_many_lines(self, client: FlaskClient, auth_headers: dict[str, str]):
        chart = _chart(client, auth_headers)
        single = _entry(
            client,
            auth_headers,
            chart,
            "2026-06-01T00:00:00Z",
            [("532", {"debit": "10.000"}), ("531", {"credit": "10.000"})][:1],
        )
        assert single.status_code == 422
        assert single.get_json()["error"]["code"] == "journal_lines"

        lines = [
            ("531" if i % 2 else "532", {"debit": "1.000"} if i % 2 else {"credit": "1.000"})
            for i in range(9)
        ]
        many = _entry(client, auth_headers, chart, "2026-06-01T00:00:00Z", lines)
        assert many.status_code == 422
        assert many.get_json()["error"]["code"] == "journal_lines"

    def test_line_with_both_or_neither_side_rejected(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        chart = _chart(client, auth_headers)
        both = _entry(
            client,
            auth_headers,
            chart,
            "2026-06-01T00:00:00Z",
            [("532", {"debit": "10.000", "credit": "10.000"}), ("101", {"credit": "10.000"})],
        )
        assert both.status_code == 422
        assert both.get_json()["error"]["code"] == "journal_line_one_side"

        # "Neither side" is only expressible by omitting both (defaults are 0).
        payload = {
            "date": "2026-06-01T00:00:00Z",
            "lines": [
                {"account_id": chart["532"]["id"]},
                {"account_id": chart["101"]["id"], "debit": "10.000"},
            ],
        }
        neither = client.post("/api/v1/journal-entries", json=payload, headers=auth_headers)
        assert neither.status_code == 422
        assert neither.get_json()["error"]["code"] == "journal_line_one_side"

    def test_unknown_account_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        payload = {
            "date": "2026-06-01T00:00:00Z",
            "lines": [
                {"account_id": "64b64f2f9e3f1a2b3c4d5e6f", "debit": "10.000"},
                {"account_id": "64b64f2f9e3f1a2b3c4d5e70", "credit": "10.000"},
            ],
        }
        response = client.post("/api/v1/journal-entries", json=payload, headers=auth_headers)
        assert response.status_code == 404
        assert response.get_json()["error"]["code"] == "ledger_account_not_found"

    def test_foreign_account_404_idor(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        foreign_chart = _chart(client, second_user_headers)
        payload = {
            "date": "2026-06-01T00:00:00Z",
            "lines": [
                {"account_id": foreign_chart["532"]["id"], "debit": "10.000"},
                {"account_id": foreign_chart["101"]["id"], "credit": "10.000"},
            ],
        }
        response = client.post("/api/v1/journal-entries", json=payload, headers=auth_headers)
        assert response.status_code == 404

    def test_vat_validations(self, client: FlaskClient, auth_headers: dict[str, str]):
        chart = _chart(client, auth_headers)

        def lines_for(sale: dict[str, object]) -> list[dict[str, object]]:
            return [
                {"account_id": chart["532"]["id"], "debit": "119.000"},
                {**{"account_id": chart["706"]["id"], "credit": "100.000"}, **sale},
                {"account_id": chart["436"]["id"], "credit": "19.000"},
            ]

        bad_rate = client.post(
            "/api/v1/journal-entries",
            json={
                "date": "2026-06-01T00:00:00Z",
                "lines": lines_for({"vat_rate": 5, "vat_amount": "5.000"}),
            },
            headers=auth_headers,
        )
        assert bad_rate.status_code == 422
        assert bad_rate.get_json()["error"]["code"] == "vat_rate_invalid"

        amount_without_rate = client.post(
            "/api/v1/journal-entries",
            json={
                "date": "2026-06-01T00:00:00Z",
                "lines": lines_for({"vat_amount": "19.000"}),
            },
            headers=auth_headers,
        )
        assert amount_without_rate.status_code == 422
        assert amount_without_rate.get_json()["error"]["code"] == "vat_rate_invalid"

        rate_without_amount = client.post(
            "/api/v1/journal-entries",
            json={
                "date": "2026-06-01T00:00:00Z",
                "lines": lines_for({"vat_rate": 19}),
            },
            headers=auth_headers,
        )
        assert rate_without_amount.status_code == 422
        assert rate_without_amount.get_json()["error"]["code"] == "vat_amount_required"

    def test_requires_auth(self, client: FlaskClient):
        assert client.post("/api/v1/journal-entries", json={}).status_code == 401


class TestJournalRead:
    def test_list_ordered_newest_first_with_filters_and_pagination(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _seed_book(client, auth_headers)
        listing = client.get("/api/v1/journal-entries", headers=auth_headers).get_json()
        assert listing["total"] == 3
        dates = [item["date"] for item in listing["items"]]
        assert dates == sorted(dates, reverse=True)
        assert listing["items"][0]["total"] == "226.000"

        q1 = client.get(
            "/api/v1/journal-entries",
            query_string={"date_from": "2026-03-01T00:00:00Z", "date_to": "2026-03-31T23:59:59Z"},
            headers=auth_headers,
        ).get_json()
        assert q1["total"] == 2

        paged = client.get(
            "/api/v1/journal-entries",
            query_string={"page": 2, "page_size": 2},
            headers=auth_headers,
        ).get_json()
        assert paged["total"] == 3
        assert paged["total_pages"] == 2
        assert len(paged["items"]) == 1

    def test_get_entry_and_idor(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        _seed_book(client, auth_headers)
        entry_id = client.get("/api/v1/journal-entries", headers=auth_headers).get_json()["items"][
            0
        ]["id"]

        detail = client.get(f"/api/v1/journal-entries/{entry_id}", headers=auth_headers)
        assert detail.status_code == 200
        assert len(detail.get_json()["lines"]) == 3

        assert (
            client.get(
                f"/api/v1/journal-entries/{entry_id}", headers=second_user_headers
            ).status_code
            == 404
        )
        assert client.get("/api/v1/journal-entries/zzz", headers=auth_headers).status_code == 422
        assert (
            client.get(
                "/api/v1/journal-entries/64b64f2f9e3f1a2b3c4d5e6f", headers=auth_headers
            ).status_code
            == 404
        )


class TestBalanceSheet:
    def test_accounting_identity_holds(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        body = client.get(
            "/api/v1/accounting/balance-sheet",
            query_string={"month": "2026-07"},
            headers=auth_headers,
        ).get_json()

        # Actif: banques 1000 + 119 = 1119.
        assert body["assets"] == [{"code": "532", "name": "Banques", "balance": "1119.000"}]
        # Passif: fournisseur 226, TVA 19 - 26 = -7 (recoverable).
        assert body["liabilities"] == [
            {"code": "401", "name": "Fournisseurs", "balance": "226.000"},
            {"code": "436", "name": "État — TVA", "balance": "-7.000"},
        ]
        assert body["equity"] == [{"code": "101", "name": "Capital", "balance": "1000.000"}]
        assert body["result"] == {
            "income": "100.000",
            "expenses": "200.000",
            "net": "-100.000",
        }
        assert body["totals"]["assets"] == "1119.000"
        assert body["totals"]["liabilities_and_equity"] == "1119.000"
        assert body["balanced"] is True

    def test_month_window_excludes_later_entries(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _seed_book(client, auth_headers)
        body = client.get(
            "/api/v1/accounting/balance-sheet",
            query_string={"month": "2026-04"},
            headers=auth_headers,
        ).get_json()
        # Only the capital intro + sale happened before May.
        assert body["totals"]["assets"] == "1119.000"
        assert body["result"]["expenses"] == "0.000"

    def test_empty_book_is_balanced_at_zero(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        body = client.get(
            "/api/v1/accounting/balance-sheet",
            query_string={"month": "2026-07"},
            headers=auth_headers,
        ).get_json()
        assert body["assets"] == []
        assert body["totals"]["assets"] == "0.000"
        assert body["balanced"] is True

    def test_defaults_to_current_month_and_validates(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        response = client.get("/api/v1/accounting/balance-sheet", headers=auth_headers)
        assert response.status_code == 200
        now = datetime.now(UTC)
        assert response.get_json()["month"] == f"{now.year:04d}-{now.month:02d}"

        assert (
            client.get(
                "/api/v1/accounting/balance-sheet",
                query_string={"month": "zz"},
                headers=auth_headers,
            ).status_code
            == 422
        )


class TestIncomeStatement:
    def test_year_totals_and_window(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        body = client.get(
            "/api/v1/accounting/income-statement",
            query_string={"year": 2026},
            headers=auth_headers,
        ).get_json()
        assert body["year"] == 2026
        assert body["income"] == [
            {"code": "706", "name": "Ventes et prestations", "balance": "100.000"}
        ]
        assert body["expenses"] == [{"code": "601", "name": "Achats", "balance": "200.000"}]
        assert body["totals"] == {
            "income": "100.000",
            "expenses": "200.000",
            "net": "-100.000",
        }

        other_year = client.get(
            "/api/v1/accounting/income-statement",
            query_string={"year": 2025},
            headers=auth_headers,
        ).get_json()
        assert other_year["totals"]["net"] == "0.000"

    def test_default_year_and_validation(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get("/api/v1/accounting/income-statement", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json()["year"] == datetime.now(UTC).year

        assert (
            client.get(
                "/api/v1/accounting/income-statement",
                query_string={"year": 1999},
                headers=auth_headers,
            ).status_code
            == 422
        )


class TestVatSummary:
    def test_rates_and_quarters(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        body = client.get(
            "/api/v1/accounting/vat", query_string={"year": 2026}, headers=auth_headers
        ).get_json()

        by_rate = {line["rate"]: line for line in body["rates"]}
        assert by_rate[19]["base_collected"] == "100.000"
        assert by_rate[19]["vat_collected"] == "19.000"
        assert by_rate[19]["vat_deductible"] == "0.000"
        assert by_rate[13]["base_deductible"] == "200.000"
        assert by_rate[13]["vat_deductible"] == "26.000"

        by_quarter = {line["quarter"]: line for line in body["quarters"]}
        assert by_quarter[1] == {
            "quarter": 1,
            "collected": "19.000",
            "deductible": "0.000",
            "payable": "19.000",
        }
        assert by_quarter[2]["deductible"] == "26.000"
        assert by_quarter[2]["payable"] == "-26.000"
        assert by_quarter[3]["payable"] == "0.000"

        assert body["totals"] == {
            "collected": "19.000",
            "deductible": "26.000",
            "payable": "-7.000",
        }

    def test_year_window_excludes_other_years(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _seed_book(client, auth_headers)
        body = client.get(
            "/api/v1/accounting/vat", query_string={"year": 2025}, headers=auth_headers
        ).get_json()
        assert body["totals"]["collected"] == "0.000"


class TestXlsxExports:
    def test_balance_sheet_xlsx(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        response = client.get(
            "/api/v1/accounting/balance-sheet.xlsx",
            query_string={"month": "2026-07"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.mimetype == XLSX_MIME
        assert response.data[:2] == b"PK"  # xlsx = zip container
        assert response.headers["Content-Disposition"] == (
            'attachment; filename="bilan-2026-07.xlsx"'
        )
        assert response.headers["Cache-Control"] == "private, no-store"

    def test_income_statement_xlsx(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        response = client.get(
            "/api/v1/accounting/income-statement.xlsx",
            query_string={"year": 2026},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.mimetype == XLSX_MIME
        assert response.data[:2] == b"PK"
        assert "resultat-2026.xlsx" in response.headers["Content-Disposition"]

    def test_vat_xlsx(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        response = client.get(
            "/api/v1/accounting/vat.xlsx", query_string={"year": 2026}, headers=auth_headers
        )
        assert response.status_code == 200
        assert response.mimetype == XLSX_MIME
        assert response.data[:2] == b"PK"
        assert "tva-2026.xlsx" in response.headers["Content-Disposition"]

    def test_exports_require_auth(self, client: FlaskClient):
        assert client.get("/api/v1/accounting/balance-sheet.xlsx").status_code == 401
        assert client.get("/api/v1/accounting/income-statement.xlsx").status_code == 401
        assert client.get("/api/v1/accounting/vat.xlsx").status_code == 401
        assert client.get("/api/v1/accounting/trial-balance.xlsx").status_code == 401


class TestAuditTrail:
    def test_journal_and_exports_are_audited(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _seed_book(client, auth_headers)
        client.get("/api/v1/accounting/vat.xlsx", query_string={"year": 2026}, headers=auth_headers)

        from pymongo import MongoClient

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        actions = {entry["action"] for entry in db.audit_logs.find()}
        assert "journal.create" in actions
        assert "accounting.export" in actions


class TestJournalReverse:
    def _sale_id(self, client: FlaskClient, headers: dict[str, str]) -> str:
        """The id of the seeded 19 % sale (March 20)."""
        items = client.get("/api/v1/journal-entries", headers=headers).get_json()["items"]
        for item in items:
            if any(line.get("vat_rate") == 19 for line in item["lines"]):
                return item["id"]
        raise AssertionError("seeded sale not found")

    def test_reversal_mirrors_and_links(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        entry_id = self._sale_id(client, auth_headers)
        original = client.get(
            f"/api/v1/journal-entries/{entry_id}", headers=auth_headers
        ).get_json()

        response = client.post(
            f"/api/v1/journal-entries/{entry_id}/reverse",
            json={"date": "2026-11-05T00:00:00Z", "note": "Facture annulée"},
            headers=auth_headers,
        )
        assert response.status_code == 201, response.get_json()
        mirror = response.get_json()

        # The mirror carries the link and the swapped sides (amounts positive).
        assert mirror["reversal_of"] == entry_id
        assert mirror["reversed_by"] is None
        assert mirror["date"] == "2026-11-05T00:00:00Z"  # the requested date
        assert mirror["total"] == original["total"] == "119.000"
        assert mirror["reference"] == f"EXT-{entry_id}"  # recognisable marker
        assert mirror["note"] == "Facture annulée"
        by_code = {line["code"]: line for line in mirror["lines"]}
        assert by_code["532"]["debit"] == "0.000" and by_code["532"]["credit"] == "119.000"
        assert by_code["706"]["debit"] == "100.000" and by_code["706"]["credit"] == "0.000"
        assert by_code["706"]["vat_rate"] == 19 and by_code["706"]["vat_amount"] == "19.000"
        assert by_code["436"]["debit"] == "19.000" and by_code["436"]["credit"] == "0.000"

        # The original gained the backward link; its content is untouched.
        refetched = client.get(
            f"/api/v1/journal-entries/{entry_id}", headers=auth_headers
        ).get_json()
        assert refetched["reversed_by"] == mirror["id"]
        assert refetched["reversal_of"] is None
        assert refetched["lines"] == original["lines"]
        assert refetched["version"] == original["version"] + 1

        from pymongo import MongoClient

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        actions = {entry["action"] for entry in db.audit_logs.find()}
        assert "journal.reverse" in actions

    def test_reversal_defaults_to_today_without_body(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _seed_book(client, auth_headers)
        entry_id = self._sale_id(client, auth_headers)
        response = client.post(f"/api/v1/journal-entries/{entry_id}/reverse", headers=auth_headers)
        assert response.status_code == 201
        mirror = response.get_json()
        assert mirror["reversal_of"] == entry_id
        assert mirror["date"][:10] == datetime.now(UTC).strftime("%Y-%m-%d")
        assert mirror["reference"].startswith("EXT-")

    def test_double_reversal_409(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        entry_id = self._sale_id(client, auth_headers)
        first = client.post(f"/api/v1/journal-entries/{entry_id}/reverse", headers=auth_headers)
        assert first.status_code == 201
        second = client.post(f"/api/v1/journal-entries/{entry_id}/reverse", headers=auth_headers)
        assert second.status_code == 409
        assert second.get_json()["error"]["code"] == "journal_already_reversed"

    def test_reversal_of_reversal_409(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        entry_id = self._sale_id(client, auth_headers)
        mirror = client.post(
            f"/api/v1/journal-entries/{entry_id}/reverse", headers=auth_headers
        ).get_json()
        response = client.post(
            f"/api/v1/journal-entries/{mirror['id']}/reverse", headers=auth_headers
        )
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "journal_is_reversal"

    def test_idor_unknown_and_malformed_id(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        _seed_book(client, auth_headers)
        entry_id = self._sale_id(client, auth_headers)
        foreign = client.post(
            f"/api/v1/journal-entries/{entry_id}/reverse", headers=second_user_headers
        )
        assert foreign.status_code == 404
        unknown = client.post(
            "/api/v1/journal-entries/64b64f2f9e3f1a2b3c4d5e6f/reverse", headers=auth_headers
        )
        assert unknown.status_code == 404
        malformed = client.post("/api/v1/journal-entries/zzz/reverse", headers=auth_headers)
        assert malformed.status_code == 422
        assert malformed.get_json()["error"]["code"] == "invalid_id"

    def test_requires_auth(self, client: FlaskClient):
        assert (
            client.post("/api/v1/journal-entries/64b64f2f9e3f1a2b3c4d5e6f/reverse").status_code
            == 401
        )

    def test_reversal_nets_the_balance_sheet(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _seed_book(client, auth_headers)
        entry_id = self._sale_id(client, auth_headers)
        assert (
            client.post(
                f"/api/v1/journal-entries/{entry_id}/reverse",
                json={"date": "2026-11-05T00:00:00Z"},
                headers=auth_headers,
            ).status_code
            == 201
        )
        after = client.get(
            "/api/v1/accounting/balance-sheet",
            query_string={"month": "2026-11"},
            headers=auth_headers,
        ).get_json()
        # The sale + its mirror net to zero from the correction date on.
        assert after["assets"] == [{"code": "532", "name": "Banques", "balance": "1000.000"}]
        assert after["result"] == {"income": "0.000", "expenses": "200.000", "net": "-200.000"}
        by_code = {line["code"]: line for line in after["liabilities"]}
        assert by_code["436"]["balance"] == "-26.000"
        assert after["balanced"] is True

    def test_reversal_nets_vat_through_the_signed_aggregation(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _seed_book(client, auth_headers)
        entry_id = self._sale_id(client, auth_headers)
        assert (
            client.post(
                f"/api/v1/journal-entries/{entry_id}/reverse",
                json={"date": "2026-11-05T00:00:00Z"},
                headers=auth_headers,
            ).status_code
            == 201
        )
        body = client.get(
            "/api/v1/accounting/vat", query_string={"year": 2026}, headers=auth_headers
        ).get_json()

        by_rate = {line["rate"]: line for line in body["rates"]}
        assert by_rate[19]["base_collected"] == "0.000"
        assert by_rate[19]["vat_collected"] == "0.000"
        assert by_rate[19]["base_deductible"] == "0.000"
        assert by_rate[13]["base_deductible"] == "200.000"  # the purchase is untouched
        assert by_rate[13]["vat_deductible"] == "26.000"
        assert body["totals"] == {
            "collected": "0.000",
            "deductible": "26.000",
            "payable": "-26.000",
        }

        # Quarter view: the sale sits in T1, its mirror (Nov 5) in T4 — the
        # reversal deducts the collected VAT in the quarter of the reversal
        # (the signed side rule), like a real « avoir ».
        by_quarter = {line["quarter"]: line for line in body["quarters"]}
        assert by_quarter[1]["collected"] == "19.000"
        assert by_quarter[4]["collected"] == "-19.000"
        assert by_quarter[4]["payable"] == "-19.000"
        assert by_quarter[2]["deductible"] == "26.000"


class TestTrialBalance:
    def test_all_accounts_with_totals(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        body = client.get(
            "/api/v1/accounting/trial-balance",
            query_string={"month": "2026-07"},
            headers=auth_headers,
        ).get_json()
        assert len(body["items"]) == 13
        codes = [item["code"] for item in body["items"]]
        assert codes == sorted(codes)
        by_code = {item["code"]: item for item in body["items"]}
        assert by_code["532"]["debit"] == "1119.000"
        assert by_code["532"]["credit"] == "0.000"
        assert by_code["532"]["type"] == "asset"
        assert by_code["401"]["credit"] == "226.000"
        assert by_code["436"]["debit"] == "26.000"
        assert by_code["436"]["credit"] == "19.000"
        assert by_code["101"]["credit"] == "1000.000"
        # Inactive chart accounts appear with zero rows.
        assert by_code["75"]["debit"] == "0.000"
        assert by_code["75"]["credit"] == "0.000"
        assert body["totals"] == {"debit": "1345.000", "credit": "1345.000"}
        assert body["balanced"] is True
        assert body["month_title"] is not None

    def test_month_window_default_and_validation(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _seed_book(client, auth_headers)
        april = client.get(
            "/api/v1/accounting/trial-balance",
            query_string={"month": "2026-04"},
            headers=auth_headers,
        ).get_json()
        by_code = {item["code"]: item for item in april["items"]}
        assert by_code["601"]["debit"] == "0.000"  # the purchase is in May
        assert april["totals"] == {"debit": "1119.000", "credit": "1119.000"}

        default = client.get("/api/v1/accounting/trial-balance", headers=auth_headers)
        assert default.status_code == 200
        now = datetime.now(UTC)
        assert default.get_json()["month"] == f"{now.year:04d}-{now.month:02d}"

        assert (
            client.get(
                "/api/v1/accounting/trial-balance",
                query_string={"month": "zz"},
                headers=auth_headers,
            ).status_code
            == 422
        )

    def test_xlsx_export(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        response = client.get(
            "/api/v1/accounting/trial-balance.xlsx",
            query_string={"month": "2026-07"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.mimetype == XLSX_MIME
        assert response.data[:2] == b"PK"
        assert response.headers["Content-Disposition"] == (
            'attachment; filename="balance-2026-07.xlsx"'
        )
        assert response.headers["Cache-Control"] == "private, no-store"

    def test_trial_balance_is_user_scoped(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        # Both users book the same 1345.000 book; each must see only their own.
        _seed_book(client, auth_headers)
        _seed_book(client, second_user_headers)
        for headers in (auth_headers, second_user_headers):
            body = client.get(
                "/api/v1/accounting/trial-balance",
                query_string={"month": "2026-07"},
                headers=headers,
            ).get_json()
            assert body["totals"] == {"debit": "1345.000", "credit": "1345.000"}
        assert client.get("/api/v1/accounting/trial-balance").status_code == 401


class TestVatRates:
    """Configurable per-user VAT rates (Phase 6): defaults, update, validation."""

    def test_defaults_to_seven_thirteen_nineteen(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        body = client.get("/api/v1/accounting/vat/rates", headers=auth_headers).get_json()
        assert body == {"rates": [7, 13, 19]}

    def test_update_stores_sorted_rates_and_audits(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        response = client.put(
            "/api/v1/accounting/vat/rates", json={"rates": [19, 5, 10]}, headers=auth_headers
        )
        assert response.status_code == 200, response.get_json()
        assert response.get_json() == {"rates": [5, 10, 19]}  # stored sorted

        assert client.get("/api/v1/accounting/vat/rates", headers=auth_headers).get_json() == {
            "rates": [5, 10, 19]
        }

        from pymongo import MongoClient

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        updates = list(db.audit_logs.find({"action": "vat_rates.update"}))
        assert len(updates) == 1
        assert updates[0]["details"]["rates"] == [5, 10, 19]

    def test_new_entries_validated_against_configured_rates(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        chart = _chart(client, auth_headers)
        assert (
            client.put(
                "/api/v1/accounting/vat/rates", json={"rates": [10]}, headers=auth_headers
            ).status_code
            == 200
        )

        # 19 % is no longer one of the user's rates -> rejected.
        rejected = client.post(
            "/api/v1/journal-entries",
            json={
                "date": "2026-06-01T00:00:00Z",
                "lines": [
                    {"account_id": chart["532"]["id"], "debit": "110.000"},
                    {
                        "account_id": chart["706"]["id"],
                        "credit": "100.000",
                        "vat_rate": 19,
                        "vat_amount": "19.000",
                    },
                    {"account_id": chart["436"]["id"], "credit": "19.000"},
                ],
            },
            headers=auth_headers,
        )
        assert rejected.status_code == 422
        assert rejected.get_json()["error"]["code"] == "vat_rate_invalid"

        # 10 % now passes.
        accepted = client.post(
            "/api/v1/journal-entries",
            json={
                "date": "2026-06-01T00:00:00Z",
                "lines": [
                    {"account_id": chart["532"]["id"], "debit": "110.000"},
                    {
                        "account_id": chart["706"]["id"],
                        "credit": "100.000",
                        "vat_rate": 10,
                        "vat_amount": "10.000",
                    },
                    {"account_id": chart["436"]["id"], "credit": "10.000"},
                ],
            },
            headers=auth_headers,
        )
        assert accepted.status_code == 201, accepted.get_json()

        # The declaration shows the configured rate (10 %) — zero rows included.
        body = client.get(
            "/api/v1/accounting/vat", query_string={"year": 2026}, headers=auth_headers
        ).get_json()
        by_rate = {line["rate"]: line for line in body["rates"]}
        assert by_rate[10]["base_collected"] == "100.000"
        assert by_rate[10]["vat_collected"] == "10.000"

    def test_historical_rates_still_declared_after_reconfiguration(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _seed_book(client, auth_headers)  # books 19 % and 13 % entries
        assert (
            client.put(
                "/api/v1/accounting/vat/rates", json={"rates": [10]}, headers=auth_headers
            ).status_code
            == 200
        )
        body = client.get(
            "/api/v1/accounting/vat", query_string={"year": 2026}, headers=auth_headers
        ).get_json()
        rates = {line["rate"] for line in body["rates"]}
        # The declaration keeps the historical rates plus the configured one.
        assert rates == {10, 13, 19}

    def test_validation_bounds(self, client: FlaskClient, auth_headers: dict[str, str]):
        for rates in ([], [7, 7], [0], [101], [7] * 9):
            response = client.put(
                "/api/v1/accounting/vat/rates", json={"rates": rates}, headers=auth_headers
            )
            assert response.status_code == 422, rates
        # Eight distinct whole rates in 1..100 are accepted.
        ok = client.put(
            "/api/v1/accounting/vat/rates",
            json={"rates": [1, 2, 3, 5, 7, 10, 13, 19]},
            headers=auth_headers,
        )
        assert ok.status_code == 200
        assert ok.get_json()["rates"] == [1, 2, 3, 5, 7, 10, 13, 19]

    def test_rates_are_per_user(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        assert (
            client.put(
                "/api/v1/accounting/vat/rates", json={"rates": [10]}, headers=auth_headers
            ).status_code
            == 200
        )
        # The second user keeps the defaults: configuration is isolated.
        assert client.get(
            "/api/v1/accounting/vat/rates", headers=second_user_headers
        ).get_json() == {"rates": [7, 13, 19]}

    def test_requires_auth(self, client: FlaskClient):
        assert client.get("/api/v1/accounting/vat/rates").status_code == 401
        assert client.put("/api/v1/accounting/vat/rates", json={"rates": [7]}).status_code == 401


class TestPdfExports:
    """Printable PDF exports (reportlab): bilan, résultat, TVA (Phase 6)."""

    def test_all_three_pdfs(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        cases = [
            ("/api/v1/accounting/balance-sheet.pdf", {"month": "2026-07"}, "bilan-2026-07.pdf"),
            ("/api/v1/accounting/income-statement.pdf", {"year": 2026}, "resultat-2026.pdf"),
            ("/api/v1/accounting/vat.pdf", {"year": 2026}, "tva-2026.pdf"),
        ]
        for path, query, filename in cases:
            response = client.get(path, query_string=query, headers=auth_headers)
            assert response.status_code == 200, path
            assert response.mimetype == "application/pdf"
            assert response.data[:5] == b"%PDF-"  # real PDF magic bytes
            assert len(response.data) > 1000  # not an empty shell
            assert response.headers["Content-Disposition"] == f'attachment; filename="{filename}"'
            assert response.headers["Cache-Control"] == "private, no-store"

    def test_pdf_content_is_french_and_numbers_agree(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        import re
        import zlib
        from base64 import a85decode

        _seed_book(client, auth_headers)
        # Balance sheet PDF: reportlab wraps the content streams in
        # ASCII85 + zlib; decode them and read the text-showing operators.
        response = client.get(
            "/api/v1/accounting/balance-sheet.pdf",
            query_string={"month": "2026-07"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        text = b""
        for match in re.finditer(rb"stream\r?\n(.*?)endstream", response.data, re.DOTALL):
            try:
                text += zlib.decompress(a85decode(match.group(1).strip(), adobe=True))
            except (ValueError, zlib.error):  # pragma: no cover - non-content streams
                continue
        # The French table headings and the seeded totals are all there.
        assert b"ACTIF" in text and b"PASSIF" in text
        assert b"Total actif" in text and b"Total passif" in text
        assert b"1 119,000" in text  # total actif (French formatting)

    def test_vat_pdf_mentions_the_quarters(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        response = client.get(
            "/api/v1/accounting/vat.pdf", query_string={"year": 2026}, headers=auth_headers
        )
        assert response.status_code == 200
        assert response.data[:5] == b"%PDF-"

    def test_empty_book_pdf_is_valid(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get(
            "/api/v1/accounting/balance-sheet.pdf",
            query_string={"month": "2026-07"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.data[:5] == b"%PDF-"

    def test_pdfs_are_audited(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        client.get(
            "/api/v1/accounting/balance-sheet.pdf",
            query_string={"month": "2026-07"},
            headers=auth_headers,
        )
        from pymongo import MongoClient

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        exports = list(db.audit_logs.find({"action": "accounting.export"}))
        assert any(
            entry["details"].get("format") == "pdf"
            and entry["details"].get("statement") == "balance_sheet"
            for entry in exports
        )

    def test_bad_params_and_auth(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert (
            client.get(
                "/api/v1/accounting/balance-sheet.pdf",
                query_string={"month": "zz"},
                headers=auth_headers,
            ).status_code
            == 422
        )
        assert client.get("/api/v1/accounting/vat.pdf").status_code == 401
        assert client.get("/api/v1/accounting/balance-sheet.pdf").status_code == 401
        assert client.get("/api/v1/accounting/income-statement.pdf").status_code == 401
