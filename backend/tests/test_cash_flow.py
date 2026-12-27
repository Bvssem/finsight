"""Cash-flow report tests (Phase 7, F10): window, balances, forecast, exports, isolation.

Reference month 2026-07 -> the 6 complete months shown are 2026-01 .. 2026-06.
Cash/bank accounts are the class-5 asset accounts (531 Caisse, 532 Banques).
"""

from __future__ import annotations

from flask.testing import FlaskClient

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
URL = "/api/v1/accounting/cash-flow"


def _chart(client: FlaskClient, headers: dict[str, str]) -> dict[str, dict[str, str]]:
    items = client.get("/api/v1/accounting/accounts", headers=headers).get_json()["items"]
    return {item["code"]: item for item in items}


def _post(client, headers, chart, date, lines):
    payload = {
        "date": date,
        "lines": [{"account_id": chart[code]["id"], **line} for code, line in lines],
    }
    response = client.post("/api/v1/journal-entries", json=payload, headers=headers)
    assert response.status_code == 201, response.get_json()


def _seed(client: FlaskClient, headers: dict[str, str]) -> None:
    """Bank/cash flows: opening 500 (Dec 2025), Jan +1000/-200, Mar +300, Jun -100."""
    chart = _chart(client, headers)
    # before the window: counts in the opening balance only
    _post(
        client,
        headers,
        chart,
        "2025-12-15T00:00:00Z",
        [("532", {"debit": "500.000"}), ("101", {"credit": "500.000"})],
    )
    _post(
        client,
        headers,
        chart,
        "2026-01-10T00:00:00Z",
        [("532", {"debit": "1000.000"}), ("101", {"credit": "1000.000"})],
    )
    _post(
        client,
        headers,
        chart,
        "2026-01-20T00:00:00Z",
        [("601", {"debit": "200.000"}), ("532", {"credit": "200.000"})],
    )
    # cash (531) also counts
    _post(
        client,
        headers,
        chart,
        "2026-03-05T00:00:00Z",
        [("531", {"debit": "300.000"}), ("706", {"credit": "300.000"})],
    )
    _post(
        client,
        headers,
        chart,
        "2026-06-30T23:00:00Z",
        [("622", {"debit": "100.000"}), ("532", {"credit": "100.000"})],
    )
    # outside the window (the reference month itself): must not change the report
    _post(
        client,
        headers,
        chart,
        "2026-07-02T00:00:00Z",
        [("532", {"debit": "9999.000"}), ("101", {"credit": "9999.000"})],
    )
    # a non-cash entry in the window: ignored
    _post(
        client,
        headers,
        chart,
        "2026-02-14T00:00:00Z",
        [("601", {"debit": "50.000"}), ("401", {"credit": "50.000"})],
    )


class TestCashFlow:
    def test_window_balances_and_forecast(self, client: FlaskClient, auth_headers):
        _seed(client, auth_headers)
        response = client.get(URL, query_string={"month": "2026-07"}, headers=auth_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["month"] == "2026-07"
        assert body["currency"] == "TND"
        assert [m["month"] for m in body["months"]] == [
            "2026-01",
            "2026-02",
            "2026-03",
            "2026-04",
            "2026-05",
            "2026-06",
        ]
        by_month = {m["month"]: m for m in body["months"]}
        assert body["opening_balance"] == "500.000"
        assert by_month["2026-01"]["inflow"] == "1000.000"
        assert by_month["2026-01"]["outflow"] == "200.000"
        assert by_month["2026-01"]["net"] == "800.000"
        assert by_month["2026-01"]["closing"] == "1300.000"
        assert by_month["2026-02"]["net"] == "0.000"  # non-cash entry ignored
        assert by_month["2026-02"]["closing"] == "1300.000"
        assert by_month["2026-03"]["net"] == "300.000"  # cash account 531
        assert by_month["2026-06"]["net"] == "-100.000"
        assert by_month["2026-06"]["closing"] == "1500.000"
        assert body["closing_balance"] == "1500.000"
        # forecast = arithmetic mean of the six net flows = (800+0+300+0+0-100)/6
        assert body["forecast"]["method"] == "mean_net_flow_6m"
        assert body["forecast"]["month"] == "2026-07"
        assert body["forecast"]["net_flow"] == "166.667"
        assert body["forecast"]["expected_closing"] == "1666.667"
        assert {a["code"] for a in body["accounts"]} == {"531", "532"}

    def test_empty_book_is_all_zero(self, client: FlaskClient, auth_headers):
        body = client.get(URL, query_string={"month": "2026-07"}, headers=auth_headers).get_json()
        assert len(body["months"]) == 6
        assert body["opening_balance"] == "0.000"
        assert body["closing_balance"] == "0.000"
        assert body["forecast"]["net_flow"] == "0.000"
        assert all(m["net"] == "0.000" for m in body["months"])

    def test_negative_opening_and_year_boundary(self, client: FlaskClient, auth_headers):
        chart = _chart(client, auth_headers)
        _post(
            client,
            auth_headers,
            chart,
            "2025-11-30T00:00:00Z",
            [("101", {"debit": "400.000"}), ("532", {"credit": "400.000"})],
        )
        body = client.get(URL, query_string={"month": "2026-02"}, headers=auth_headers).get_json()
        months = [m["month"] for m in body["months"]]
        assert months[0] == "2025-08"
        assert months[-1] == "2026-01"
        assert body["opening_balance"] == "0.000"
        by_month = {m["month"]: m for m in body["months"]}
        assert by_month["2025-11"]["net"] == "-400.000"
        assert body["closing_balance"] == "-400.000"

    def test_default_month_is_current(self, client: FlaskClient, auth_headers):
        body = client.get(URL, headers=auth_headers).get_json()
        assert body["forecast"]["month"] == body["month"]

    def test_bad_month_is_422(self, client: FlaskClient, auth_headers):
        response = client.get(URL, query_string={"month": "2026-13"}, headers=auth_headers)
        assert response.status_code == 422

    def test_requires_auth(self, client: FlaskClient):
        for suffix in ("", ".xlsx", ".pdf"):
            assert client.get(URL + suffix).status_code == 401

    def test_other_user_sees_nothing(self, client: FlaskClient, auth_headers, second_user_headers):
        _seed(client, auth_headers)
        body = client.get(
            URL, query_string={"month": "2026-07"}, headers=second_user_headers
        ).get_json()
        assert body["opening_balance"] == "0.000"
        assert body["closing_balance"] == "0.000"
        assert all(m["inflow"] == "0.000" for m in body["months"])


class TestCashFlowExports:
    def test_xlsx(self, client: FlaskClient, auth_headers):
        _seed(client, auth_headers)
        response = client.get(
            URL + ".xlsx", query_string={"month": "2026-07"}, headers=auth_headers
        )
        assert response.status_code == 200
        assert response.mimetype == XLSX_MIME
        assert response.data[:2] == b"PK"
        assert "tresorerie-2026-07.xlsx" in response.headers["Content-Disposition"]
        assert response.headers["Cache-Control"] == "private, no-store"

    def test_pdf(self, client: FlaskClient, auth_headers):
        _seed(client, auth_headers)
        response = client.get(URL + ".pdf", query_string={"month": "2026-07"}, headers=auth_headers)
        assert response.status_code == 200
        assert response.mimetype == "application/pdf"
        assert response.data[:5] == b"%PDF-"
        assert "tresorerie-2026-07.pdf" in response.headers["Content-Disposition"]

    def test_exports_are_audited_without_amounts(self, client: FlaskClient, auth_headers):
        client.get(URL + ".xlsx", query_string={"month": "2026-07"}, headers=auth_headers)
        client.get(URL + ".pdf", query_string={"month": "2026-07"}, headers=auth_headers)

        from pymongo import MongoClient

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        entries = list(db.audit_logs.find({"details.statement": "cash_flow"}))
        assert {e["details"]["format"] for e in entries} == {"xlsx", "pdf"}
        assert all("1000.000" not in str(e["details"]) for e in entries)
