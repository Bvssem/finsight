"""Reports API tests: monthly JSON summary, PDF export, validation, audit.

Reports must agree with the statistics aggregations (they reuse them), only
count expenses, and format every amount as a TND string with 3 decimals.
"""

from __future__ import annotations

from datetime import UTC, datetime

from flask.testing import FlaskClient

MONTH = "2026-12"


def _expense(
    client: FlaskClient, headers: dict[str, str], amount: str, date: str, category_id: str | None
) -> None:
    payload: dict[str, str] = {"type": "expense", "amount": amount, "date": date}
    if category_id:
        payload["category_id"] = category_id
    response = client.post("/api/v1/transactions", json=payload, headers=headers)
    assert response.status_code == 201, response.get_json()


def _category_ids(client: FlaskClient, headers: dict[str, str], count: int) -> list[str]:
    listing = client.get(
        "/api/v1/categories", query_string={"kind": "expense"}, headers=headers
    ).get_json()
    return [item["id"] for item in listing["items"][:count]]


def _seed_month(client: FlaskClient, auth_headers: dict[str, str]) -> tuple[str, str]:
    """Two categorized expenses + one uncategorized in December 2026.

    Also creates data that must NOT appear: an income and a November expense.
    """
    first, second = _category_ids(client, auth_headers, 2)
    _expense(client, auth_headers, "80.000", "2026-12-05T10:00:00Z", first)
    _expense(client, auth_headers, "20.500", "2026-12-20T18:30:00Z", first)
    _expense(client, auth_headers, "45.000", "2026-12-10T12:00:00Z", second)
    _expense(client, auth_headers, "30.000", "2026-12-15T09:00:00Z", None)
    return first, second


class TestJsonReport:
    def test_totals_per_category(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_month(client, auth_headers)

        response = client.get(
            "/api/v1/reports/expenses", query_string={"month": MONTH}, headers=auth_headers
        )
        assert response.status_code == 200, response.get_json()
        body = response.get_json()

        assert body["month"] == MONTH
        assert body["month_title"] == "décembre 2026"
        assert body["currency"] == "TND"
        assert body["total"] == "175.500"
        assert body["count"] == 4
        assert body["period"] == {
            "date_from": "2026-12-01T00:00:00Z",
            "date_to": "2027-01-01T00:00:00Z",
        }

        categories = body["categories"]
        # Biggest spend first, uncategorized always last.
        assert [item["name"] for item in categories][-1] == "Sans catégorie"
        assert categories[0]["total"] == "100.500"
        assert categories[0]["count"] == 2
        assert float(categories[0]["share"]) == 0.5726  # 100.500/175.500 = 67/117
        assert categories[1]["total"] == "45.000"
        assert categories[2]["total"] == "30.000"
        assert categories[2]["category_id"] is None

    def test_income_and_other_months_excluded(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _seed_month(client, auth_headers)
        # Income: must never count as an expense.
        client.post(
            "/api/v1/transactions",
            json={"type": "income", "amount": "1800.000", "date": "2026-12-18T09:00:00Z"},
            headers=auth_headers,
        )
        # November expense: outside the window.
        client.post(
            "/api/v1/transactions",
            json={"type": "expense", "amount": "60.000", "date": "2026-11-18T09:00:00Z"},
            headers=auth_headers,
        )

        body = client.get(
            "/api/v1/reports/expenses", query_string={"month": MONTH}, headers=auth_headers
        ).get_json()
        assert body["total"] == "175.500"
        assert body["count"] == 4

    def test_defaults_to_current_month(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get("/api/v1/reports/expenses", headers=auth_headers)
        assert response.status_code == 200
        now = datetime.now(UTC)
        assert response.get_json()["month"] == f"{now.year:04d}-{now.month:02d}"

    def test_empty_month(self, client: FlaskClient, auth_headers: dict[str, str]):
        body = client.get(
            "/api/v1/reports/expenses", query_string={"month": "2026-09"}, headers=auth_headers
        ).get_json()
        assert body["total"] == "0.000"
        assert body["count"] == 0
        assert body["categories"] == []
        assert body["month_title"] == "septembre 2026"

    def test_bad_month_422(self, client: FlaskClient, auth_headers: dict[str, str]):
        for bad in ("2026-13", "zz", "2026-1"):
            response = client.get(
                "/api/v1/reports/expenses", query_string={"month": bad}, headers=auth_headers
            )
            assert response.status_code == 422, bad

    def test_month_out_of_window_422(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get(
            "/api/v1/reports/expenses", query_string={"month": "2020-01"}, headers=auth_headers
        )
        assert response.status_code == 422

    def test_requires_auth(self, client: FlaskClient):
        assert client.get("/api/v1/reports/expenses").status_code == 401


class TestPdfReport:
    def test_pdf_export(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_month(client, auth_headers)

        response = client.get(
            "/api/v1/reports/expenses.pdf", query_string={"month": MONTH}, headers=auth_headers
        )
        assert response.status_code == 200
        assert response.mimetype == "application/pdf"
        assert response.data.startswith(b"%PDF")
        assert response.headers["Content-Disposition"] == (
            'attachment; filename="rapport-depenses-2026-12.pdf"'
        )
        assert response.headers["Cache-Control"] == "private, no-store"

    def test_pdf_empty_month_still_renders(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get(
            "/api/v1/reports/expenses.pdf", query_string={"month": "2026-08"}, headers=auth_headers
        )
        assert response.status_code == 200
        assert response.data.startswith(b"%PDF")

    def test_pdf_bad_month_422(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get(
            "/api/v1/reports/expenses.pdf", query_string={"month": "zz"}, headers=auth_headers
        )
        assert response.status_code == 422

    def test_pdf_requires_auth(self, client: FlaskClient):
        assert client.get("/api/v1/reports/expenses.pdf").status_code == 401

    def test_export_is_audited(self, client: FlaskClient, auth_headers: dict[str, str]):
        _seed_month(client, auth_headers)
        client.get(
            "/api/v1/reports/expenses.pdf", query_string={"month": MONTH}, headers=auth_headers
        )

        from pymongo import MongoClient

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        exports = list(db.audit_logs.find({"action": "report.export"}))
        assert len(exports) == 1
        assert exports[0]["details"]["month"] == MONTH
        assert exports[0]["details"]["format"] == "pdf"
