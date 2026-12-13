"""Cash-flow report tests (Phase 7): net flows of the treasury accounts.

Builds a deterministic book on the seeded chart and asserts the F10 rules:
  * monthly net flows of the cash/bank (class 5) accounts over the last 6
    complete months before the reference month, with opening/closing
    balances;
  * internal transfers between two treasury accounts net to zero and
    non-treasury entries (supplier credit) contribute nothing;
  * entries dated in the reference month are excluded from the window;
  * the forecast for the reference month is the arithmetic mean of the six
    net flows (the method is stated in the payload, the exports and the
    docs/UI);
  * a reversal (extourne) nets its flow in the month of the reversal;
  * user scoping (IDOR), validation, auth and the audited exports.
"""

from __future__ import annotations

from datetime import UTC, datetime

from flask.testing import FlaskClient

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

#: The reference month used by the deterministic book (forecast target).
REFERENCE_MONTH = "2026-12"
#: The six complete months before it, oldest first.
WINDOW = ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]


def _chart(client: FlaskClient, headers: dict[str, str]) -> dict[str, dict[str, str]]:
    """The user's chart as {code: account public dict}."""
    items = client.get("/api/v1/accounting/accounts", headers=headers).get_json()["items"]
    return {item["code"]: item for item in items}


def _entry(
    client: FlaskClient,
    headers: dict[str, str],
    chart: dict[str, dict[str, str]],
    date: str,
    lines: list[tuple[str, dict[str, object]]],
    reference: str | None = None,
):
    payload = {
        "date": date,
        "reference": reference,
        "lines": [{**{"account_id": chart[code]["id"]}, **line} for code, line in lines],
    }
    return client.post("/api/v1/journal-entries", json=payload, headers=headers)


def _seed_book(client: FlaskClient, headers: dict[str, str]) -> str:
    """Seed the deterministic cash-flow book; returns the October sale id.

    Expected treasury state (reference month 2026-12, window 2026-06..11):
      opening 1 000 (May capital intro)
      Jun +119 sale banked / Jul -50 cash purchase / Aug nothing
      Sep 0 internal bank->cash transfer / Oct +238 sale banked
      Nov -75 bank charge (plus a supplier-credit purchase that touches no
      treasury account and a December sale that must stay out of the window)
      total +232 -> closing 1 232, forecast 232 / 6 = 38.667
    """
    chart = _chart(client, headers)
    # Capital introduction (May, before the window): 1 000 into the bank.
    assert (
        _entry(
            client,
            headers,
            chart,
            "2026-05-15T00:00:00Z",
            [("532", {"debit": "1000.000"}), ("101", {"credit": "1000.000"})],
            reference="OUV-1",
        ).status_code
        == 201
    )
    # June: sale 100 HT + 19 VAT banked -> net +119.
    assert (
        _entry(
            client,
            headers,
            chart,
            "2026-06-10T00:00:00Z",
            [
                ("532", {"debit": "119.000"}),
                ("706", {"credit": "100.000", "vat_rate": 19, "vat_amount": "19.000"}),
                ("436", {"credit": "19.000"}),
            ],
        ).status_code
        == 201
    )
    # July: cash purchase -> net -50.
    assert (
        _entry(
            client,
            headers,
            chart,
            "2026-07-05T00:00:00Z",
            [("601", {"debit": "50.000"}), ("531", {"credit": "50.000"})],
        ).status_code
        == 201
    )
    # September: internal transfer bank -> cash -> net 0.
    assert (
        _entry(
            client,
            headers,
            chart,
            "2026-09-12T00:00:00Z",
            [("531", {"debit": "200.000"}), ("532", {"credit": "200.000"})],
        ).status_code
        == 201
    )
    # October: sale 200 HT + 38 VAT banked -> net +238.
    october = _entry(
        client,
        headers,
        chart,
        "2026-10-08T00:00:00Z",
        [
            ("532", {"debit": "238.000"}),
            ("706", {"credit": "200.000", "vat_rate": 19, "vat_amount": "38.000"}),
            ("436", {"credit": "38.000"}),
        ],
    )
    assert october.status_code == 201, october.get_json()
    # November: supplier-credit purchase (no treasury line) + bank charge -75.
    assert (
        _entry(
            client,
            headers,
            chart,
            "2026-11-03T00:00:00Z",
            [("601", {"debit": "100.000"}), ("401", {"credit": "100.000"})],
        ).status_code
        == 201
    )
    assert (
        _entry(
            client,
            headers,
            chart,
            "2026-11-20T00:00:00Z",
            [("622", {"debit": "75.000"}), ("532", {"credit": "75.000"})],
        ).status_code
        == 201
    )
    # December (inside the reference month): must NOT enter the window.
    assert (
        _entry(
            client,
            headers,
            chart,
            "2026-12-02T00:00:00Z",
            [("532", {"debit": "300.000"}), ("706", {"credit": "300.000"})],
        ).status_code
        == 201
    )
    return october.get_json()["id"]


class TestCashFlowReport:
    def test_monthly_net_flows_with_opening_and_closing(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _seed_book(client, auth_headers)
        body = client.get(
            "/api/v1/accounting/cash-flow",
            query_string={"month": REFERENCE_MONTH},
            headers=auth_headers,
        ).get_json()

        assert body["month"] == REFERENCE_MONTH
        assert body["month_title"] == "décembre 2026"
        assert body["currency"] == "TND"
        # The treasury accounts considered: 531 Caisse + 532 Banques.
        assert body["accounts"] == [
            {"code": "531", "name": "Caisse"},
            {"code": "532", "name": "Banques"},
        ]
        assert [row["month"] for row in body["months"]] == WINDOW
        expected_flows = ["119.000", "-50.000", "0.000", "0.000", "238.000", "-75.000"]
        assert [row["net_flow"] for row in body["months"]] == expected_flows
        # Opening/closing chain: 1000 -> 1119 -> 1069 -> ... -> 1232.
        assert [row["opening"] for row in body["months"]] == [
            "1000.000",
            "1119.000",
            "1069.000",
            "1069.000",
            "1069.000",
            "1307.000",
        ]
        assert [row["closing"] for row in body["months"]] == [
            "1119.000",
            "1069.000",
            "1069.000",
            "1069.000",
            "1307.000",
            "1232.000",
        ]
        assert body["opening_balance"] == "1000.000"
        assert body["closing_balance"] == "1232.000"
        assert body["total_net_flow"] == "232.000"

    def test_internal_transfers_and_non_treasury_entries_net_to_zero(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        """A book with ONLY a bank->cash transfer: every month nets to zero."""
        chart = _chart(client, auth_headers)
        response = _entry(
            client,
            auth_headers,
            chart,
            "2026-09-12T00:00:00Z",
            [("531", {"debit": "200.000"}), ("532", {"credit": "200.000"})],
        )
        assert response.status_code == 201
        body = client.get(
            "/api/v1/accounting/cash-flow",
            query_string={"month": REFERENCE_MONTH},
            headers=auth_headers,
        ).get_json()
        assert all(row["net_flow"] == "0.000" for row in body["months"])
        assert body["total_net_flow"] == "0.000"

    def test_forecast_is_the_arithmetic_mean(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _seed_book(client, auth_headers)
        body = client.get(
            "/api/v1/accounting/cash-flow",
            query_string={"month": REFERENCE_MONTH},
            headers=auth_headers,
        ).get_json()

        forecast = body["forecast"]
        assert forecast["month"] == REFERENCE_MONTH
        assert forecast["month_title"] == "décembre 2026"
        assert forecast["method"] == "mean_last_6_complete_months"
        assert forecast["method_label_fr"] == (
            "moyenne arithmétique des flux nets des 6 derniers mois complets"
        )
        # 232.000 / 6 = 38.666... -> 38.667 (3-decimal TND quantization).
        assert forecast["net_flow"] == "38.667"

    def test_empty_book_is_all_zeros(self, client: FlaskClient, auth_headers: dict[str, str]):
        body = client.get(
            "/api/v1/accounting/cash-flow",
            query_string={"month": REFERENCE_MONTH},
            headers=auth_headers,
        ).get_json()
        assert body["opening_balance"] == "0.000"
        assert all(row["net_flow"] == "0.000" for row in body["months"])
        assert body["closing_balance"] == "0.000"
        assert body["total_net_flow"] == "0.000"
        assert body["forecast"]["net_flow"] == "0.000"

    def test_window_crosses_a_year_boundary(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        chart = _chart(client, auth_headers)
        _entry(
            client,
            auth_headers,
            chart,
            "2025-06-15T00:00:00Z",
            [("532", {"debit": "1000.000"}), ("101", {"credit": "1000.000"})],
        )
        _entry(
            client,
            auth_headers,
            chart,
            "2025-12-20T00:00:00Z",
            [("532", {"debit": "119.000"}), ("706", {"credit": "119.000"})],
        )
        # January 2026 entries are outside the 2025-07..2025-12 window.
        _entry(
            client,
            auth_headers,
            chart,
            "2026-01-05T00:00:00Z",
            [("622", {"debit": "50.000"}), ("532", {"credit": "50.000"})],
        )
        body = client.get(
            "/api/v1/accounting/cash-flow",
            query_string={"month": "2026-01"},
            headers=auth_headers,
        ).get_json()
        assert [row["month"] for row in body["months"]] == [
            "2025-07",
            "2025-08",
            "2025-09",
            "2025-10",
            "2025-11",
            "2025-12",
        ]
        assert body["opening_balance"] == "1000.000"
        assert body["months"][-1]["net_flow"] == "119.000"
        assert body["closing_balance"] == "1119.000"
        # 119.000 / 6 = 19.8333... -> 19.833.
        assert body["forecast"]["net_flow"] == "19.833"

    def test_reversal_nets_its_flow_in_the_month_of_the_reversal(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        """An extourne of the October sale, booked in November, moves the
        flow to November (October keeps the original +238)."""
        chart = _chart(client, auth_headers)
        _entry(
            client,
            auth_headers,
            chart,
            "2026-05-15T00:00:00Z",
            [("532", {"debit": "1000.000"}), ("101", {"credit": "1000.000"})],
        )
        october = _entry(
            client,
            auth_headers,
            chart,
            "2026-10-08T00:00:00Z",
            [("532", {"debit": "238.000"}), ("706", {"credit": "238.000"})],
        )
        assert (
            client.post(
                f"/api/v1/journal-entries/{october.get_json()['id']}/reverse",
                json={"date": "2026-11-10T00:00:00Z"},
                headers=auth_headers,
            ).status_code
            == 201
        )
        body = client.get(
            "/api/v1/accounting/cash-flow",
            query_string={"month": REFERENCE_MONTH},
            headers=auth_headers,
        ).get_json()
        flows = {row["month"]: row["net_flow"] for row in body["months"]}
        assert flows["2026-10"] == "238.000"
        assert flows["2026-11"] == "-238.000"
        assert body["total_net_flow"] == "0.000"
        assert body["closing_balance"] == "1000.000"

    def test_is_user_scoped_idor(
        self, client: FlaskClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
    ):
        """Another user's entries never leak into the cash-flow report."""
        _seed_book(client, auth_headers)
        other = client.get(
            "/api/v1/accounting/cash-flow",
            query_string={"month": REFERENCE_MONTH},
            headers=second_user_headers,
        ).get_json()
        assert other["opening_balance"] == "0.000"
        assert all(row["net_flow"] == "0.000" for row in other["months"])
        assert other["total_net_flow"] == "0.000"

    def test_default_reference_month_is_the_current_month(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        response = client.get("/api/v1/accounting/cash-flow", headers=auth_headers)
        assert response.status_code == 200
        body = response.get_json()
        now = datetime.now(UTC)
        assert body["month"] == f"{now.year:04d}-{now.month:02d}"
        # The window is the six months immediately before the current one.
        index = now.year * 12 + (now.month - 1)
        expected = []
        for back in range(6, 0, -1):
            year, month0 = divmod(index - back, 12)
            expected.append(f"{year:04d}-{month0 + 1:02d}")
        assert [row["month"] for row in body["months"]] == expected
        assert len(body["months"]) == 6

    def test_validation(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert (
            client.get(
                "/api/v1/accounting/cash-flow",
                query_string={"month": "zz"},
                headers=auth_headers,
            ).status_code
            == 422
        )
        # The month window rules are shared with budgets/reports (24 months
        # back, 12 ahead) — 2020-01 is far outside.
        assert (
            client.get(
                "/api/v1/accounting/cash-flow",
                query_string={"month": "2020-01"},
                headers=auth_headers,
            ).status_code
            == 422
        )

    def test_requires_auth(self, client: FlaskClient):
        assert client.get("/api/v1/accounting/cash-flow").status_code == 401


class TestCashFlowExports:
    def test_xlsx_export(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        response = client.get(
            "/api/v1/accounting/cash-flow.xlsx",
            query_string={"month": REFERENCE_MONTH},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.mimetype == XLSX_MIME
        assert response.headers["Content-Disposition"] == (
            'attachment; filename="tresorerie-2026-12.xlsx"'
        )
        assert response.data[:2] == b"PK"

        from io import BytesIO

        from openpyxl import load_workbook

        wb = load_workbook(BytesIO(response.data))
        ws = wb["Trésorerie"]
        assert ws["A1"].value.startswith("Flux de trésorerie — 6 derniers mois complets")
        # Header row + the six months + the total + the forecast.
        assert ws["A4"].value == "MOIS"
        assert [ws.cell(row=row, column=1).value for row in range(5, 11)] == [
            "juin 2026",
            "juillet 2026",
            "août 2026",
            "septembre 2026",
            "octobre 2026",
            "novembre 2026",
        ]
        assert ws["E10"].value is None  # nothing spilled past the closing column
        assert ws.cell(row=11, column=1).value == "Flux net total"
        assert ws.cell(row=11, column=3).value == "232.000"
        # The forecast row states the method next to the number.
        assert ws.cell(row=13, column=1).value == "Prévision décembre 2026"
        assert ws.cell(row=14, column=1).value == (
            "Flux net prévu (moyenne arithmétique des flux nets des 6 derniers mois complets)"
        )
        assert ws.cell(row=14, column=2).value == "38.667"

    def test_pdf_export_is_french_and_states_the_method(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        import re
        import zlib
        from base64 import a85decode

        _seed_book(client, auth_headers)
        response = client.get(
            "/api/v1/accounting/cash-flow.pdf",
            query_string={"month": REFERENCE_MONTH},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.headers["Content-Disposition"] == (
            'attachment; filename="tresorerie-2026-12.pdf"'
        )
        assert response.data[:5] == b"%PDF-"

        # reportlab wraps content streams in ASCII85 + zlib; decode them to
        # read the text-showing operators (same technique as the Phase 6
        # PDF tests).
        text = b""
        for match in re.finditer(rb"stream\r?\n(.*?)endstream", response.data, re.DOTALL):
            try:
                text += zlib.decompress(a85decode(match.group(1).strip(), adobe=True))
            except (ValueError, zlib.error):  # pragma: no cover - non-content streams
                continue
        assert b"MOIS" in text and b"FLUX NET" in text
        assert b"novembre 2026" in text
        assert b"1 232,000" in text  # closing balance (French formatting)
        assert b"38,667" in text  # the forecast (French formatting)
        # The method note is printed on the document ("Méthode de…" with its
        # accented bytes, so match the ASCII-safe substrings).
        assert b"thode de pr" in text
        assert b"moyenne arithm" in text

    def test_exports_are_audited(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_book(client, auth_headers)
        client.get(
            "/api/v1/accounting/cash-flow.xlsx",
            query_string={"month": REFERENCE_MONTH},
            headers=auth_headers,
        )
        client.get(
            "/api/v1/accounting/cash-flow.pdf",
            query_string={"month": REFERENCE_MONTH},
            headers=auth_headers,
        )
        from pymongo import MongoClient

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        exports = list(
            db.audit_logs.find({"action": "accounting.export", "details.statement": "cash_flow"})
        )
        formats = {entry["details"]["format"] for entry in exports}
        assert formats == {"xlsx", "pdf"}
        assert all(entry["details"]["month"] == REFERENCE_MONTH for entry in exports)

    def test_exports_require_auth_and_validate(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        assert client.get("/api/v1/accounting/cash-flow.xlsx").status_code == 401
        assert client.get("/api/v1/accounting/cash-flow.pdf").status_code == 401
        assert (
            client.get(
                "/api/v1/accounting/cash-flow.xlsx",
                query_string={"month": "zz"},
                headers=auth_headers,
            ).status_code
            == 422
        )
        assert (
            client.get(
                "/api/v1/accounting/cash-flow.pdf",
                query_string={"month": "zz"},
                headers=auth_headers,
            ).status_code
            == 422
        )
