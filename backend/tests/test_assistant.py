"""Financial assistant tests (Task 8): the five structured questions.

Every question is asked through the public API. Months are computed from
the clock (not hard-coded) so the current-month questions — budget_status
and month_over_month — stay valid whenever the suite runs.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from flask.testing import FlaskClient

ASK = "/api/v1/assistant/ask"


def _month(offset: int = 0) -> str:
    """The current UTC month ("YYYY-MM") shifted by ``offset`` months."""
    now = datetime.now(UTC)
    total = now.year * 12 + (now.month - 1) + offset
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def _month_date(offset: int = 0, day: int = 10) -> str:
    """A date inside the month ``offset`` months from now."""
    month = _month(offset)
    return f"{month[:4]}-{month[5:7]}-{day:02d}T12:00:00Z"


def _category_id(client: FlaskClient, headers: dict[str, str], name: str) -> str:
    response = client.get("/api/v1/categories", headers=headers)
    assert response.status_code == 200
    return next(str(item["id"]) for item in response.get_json()["items"] if item["name"] == name)


def _expense(
    client: FlaskClient,
    headers: dict[str, str],
    amount: str,
    *,
    date: str,
    category_id: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"type": "expense", "amount": amount, "date": date}
    if category_id is not None:
        payload["category_id"] = category_id
    if note is not None:
        payload["note"] = note
    response = client.post("/api/v1/transactions", json=payload, headers=headers)
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def _ask(client: FlaskClient, headers: dict[str, str], payload: dict[str, Any]) -> dict[str, Any]:
    response = client.post(ASK, json=payload, headers=headers)
    assert response.status_code == 200, response.get_json()
    return response.get_json()


class TestTotalByCategory:
    def test_totals_per_category_with_figures(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        transport = _category_id(client, auth_headers, "Transport")
        _expense(client, auth_headers, "100.000", date=_month_date(0, 5), category_id=food)
        _expense(client, auth_headers, "50.500", date=_month_date(0, 6), category_id=food)
        _expense(client, auth_headers, "25.000", date=_month_date(0, 7), category_id=transport)
        # Another month: excluded.
        _expense(client, auth_headers, "999.000", date=_month_date(-1, 5), category_id=food)

        body = _ask(client, auth_headers, {"type": "total_by_category", "period": _month(0)})
        assert body["type"] == "total_by_category"
        assert body["period"] == _month(0)
        assert "175.500 TND" in body["answer"]
        assert "Alimentation 150.500 TND" in body["answer"]
        assert "Transport 25.000 TND" in body["answer"]
        assert "999.000" not in body["answer"]

        figures = body["figures"]
        assert figures["period"] == _month(0)
        assert figures["total"] == "175.500"
        by_name = {item["name"]: item for item in figures["categories"]}
        assert by_name["Alimentation"]["total"] == "150.500"
        assert by_name["Alimentation"]["count"] == 2
        assert by_name["Transport"]["total"] == "25.000"

    def test_uncategorized_bucket(self, client: FlaskClient, auth_headers: dict) -> None:
        _expense(client, auth_headers, "10.000", date=_month_date(0, 3), note="divers")
        body = _ask(client, auth_headers, {"type": "total_by_category", "period": _month(0)})
        assert body["figures"]["categories"][0]["name"] == "Sans catégorie"
        assert body["figures"]["categories"][0]["category_id"] is None
        assert "Sans catégorie 10.000 TND" in body["answer"]

    def test_default_period_is_current_month(self, client: FlaskClient, auth_headers: dict) -> None:
        _expense(client, auth_headers, "12.000", date=_month_date(0, 2))
        body = _ask(client, auth_headers, {"type": "total_by_category"})
        assert body["period"] == _month(0)
        assert body["figures"]["total"] == "12.000"

    def test_empty_month_answer(self, client: FlaskClient, auth_headers: dict) -> None:
        body = _ask(client, auth_headers, {"type": "total_by_category", "period": _month(-3)})
        assert "Aucune dépense enregistrée" in body["answer"]
        assert body["figures"]["total"] == "0.000"
        assert body["figures"]["categories"] == []


class TestBiggestExpense:
    def test_returns_the_largest_expense(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        _expense(
            client, auth_headers, "30.000", date=_month_date(0, 2), category_id=food, note="petit"
        )
        biggest = _expense(
            client,
            auth_headers,
            "480.250",
            date=_month_date(0, 15),
            category_id=food,
            note="réparation voiture",
        )
        _expense(
            client,
            auth_headers,
            "60.000",
            date=_month_date(0, 20),
            category_id=food,
            note="essence",
        )
        # Previous month, bigger: still excluded.
        _expense(client, auth_headers, "900.000", date=_month_date(-1, 4))

        body = _ask(client, auth_headers, {"type": "biggest_expense", "period": _month(0)})
        assert "480.250 TND" in body["answer"]
        assert "réparation voiture" in body["answer"]
        assert "Alimentation" in body["answer"]
        transaction = body["figures"]["transaction"]
        assert transaction["transaction_id"] == biggest["id"]
        assert transaction["amount"] == "480.250"
        assert transaction["note"] == "réparation voiture"
        assert transaction["category_name"] == "Alimentation"
        assert transaction["date"].startswith(_month(0))

    def test_empty_month_answer(self, client: FlaskClient, auth_headers: dict) -> None:
        body = _ask(client, auth_headers, {"type": "biggest_expense", "period": _month(-2)})
        assert "Aucune dépense enregistrée" in body["answer"]
        assert body["figures"]["transaction"] is None


class TestBudgetStatus:
    def test_states_of_every_budget(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        transport = _category_id(client, auth_headers, "Transport")
        month = _month(0)
        created = client.post(
            "/api/v1/budgets",
            json={"month": month, "amount_limit": "100.000", "category_id": food},
            headers=auth_headers,
        )
        assert created.status_code == 201
        created = client.post(
            "/api/v1/budgets",
            json={"month": month, "amount_limit": "80.000", "category_id": transport},
            headers=auth_headers,
        )
        assert created.status_code == 201

        _expense(client, auth_headers, "120.000", date=_month_date(0, 4), category_id=food)
        _expense(client, auth_headers, "20.000", date=_month_date(0, 5), category_id=transport)

        body = _ask(client, auth_headers, {"type": "budget_status"})
        assert body["period"] == month
        assert "1 budget sur 2 est dépassé" in body["answer"]
        assert "Alimentation : 120.000 TND sur 100.000 TND (dépassé)" in body["answer"]
        assert "Transport : 20.000 TND sur 80.000 TND" in body["answer"]

        budgets = {item["name"]: item for item in body["figures"]["budgets"]}
        assert budgets["Alimentation"]["state"] == "exceeded"
        assert budgets["Transport"]["state"] == "ok"
        assert budgets["Alimentation"]["spent"] == "120.000"
        assert budgets["Transport"]["limit"] == "80.000"

    def test_global_budget_counts_every_expense(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        month = _month(0)
        created = client.post(
            "/api/v1/budgets",
            json={"month": month, "amount_limit": "50.000"},
            headers=auth_headers,
        )
        assert created.status_code == 201
        _expense(client, auth_headers, "60.000", date=_month_date(0, 6), category_id=food)

        body = _ask(client, auth_headers, {"type": "budget_status"})
        entry = body["figures"]["budgets"][0]
        assert entry["name"] == "Toutes les dépenses"
        assert entry["spent"] == "60.000"
        assert entry["state"] == "exceeded"

    def test_no_budgets_answer(self, client: FlaskClient, auth_headers: dict) -> None:
        body = _ask(client, auth_headers, {"type": "budget_status"})
        assert "aucun budget" in body["answer"]
        assert body["figures"]["budgets"] == []


class TestMonthOverMonth:
    def test_decrease_with_percentage(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        _expense(client, auth_headers, "400.000", date=_month_date(-1, 5), category_id=food)
        _expense(client, auth_headers, "350.000", date=_month_date(0, 5), category_id=food)

        body = _ask(client, auth_headers, {"type": "month_over_month"})
        assert body["figures"]["period"] == _month(0)
        assert body["figures"]["previous_month"] == _month(-1)
        assert body["figures"]["current_total"] == "350.000"
        assert body["figures"]["previous_total"] == "400.000"
        assert body["figures"]["difference"] == "-50.000"
        assert body["figures"]["difference_percent"] == "-12,5"
        assert "une baisse de 50.000 TND (-12,5 %)" in body["answer"]

    def test_increase_with_percentage(self, client: FlaskClient, auth_headers: dict) -> None:
        _expense(client, auth_headers, "100.000", date=_month_date(-1, 5))
        _expense(client, auth_headers, "125.000", date=_month_date(0, 5))
        body = _ask(client, auth_headers, {"type": "month_over_month"})
        assert body["figures"]["difference_percent"] == "25,0"
        assert "une hausse de 25.000 TND (+25,0 %)" in body["answer"]

    def test_previous_month_without_spend_has_no_percentage(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        _expense(client, auth_headers, "80.000", date=_month_date(0, 5))
        body = _ask(client, auth_headers, {"type": "month_over_month"})
        assert body["figures"]["previous_total"] == "0.000"
        assert body["figures"]["difference_percent"] is None
        assert "0.000 TND" in body["answer"]
        assert "%" not in body["answer"]

    def test_stable_totals(self, client: FlaskClient, auth_headers: dict) -> None:
        _expense(client, auth_headers, "80.000", date=_month_date(-1, 5))
        _expense(client, auth_headers, "80.000", date=_month_date(0, 5))
        body = _ask(client, auth_headers, {"type": "month_over_month"})
        assert "un montant stable" in body["answer"]
        assert body["figures"]["difference"] == "0.000"

    def test_both_months_empty(self, client: FlaskClient, auth_headers: dict) -> None:
        body = _ask(client, auth_headers, {"type": "month_over_month"})
        assert "Aucune dépense enregistrée" in body["answer"]


class TestTopMerchants:
    def test_notes_grouped_case_and_whitespace_insensitive(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        _expense(client, auth_headers, "40.000", date=_month_date(0, 2), note="Monoprix")
        _expense(client, auth_headers, "35.000", date=_month_date(0, 3), note="monoprix ")
        _expense(client, auth_headers, "25.000", date=_month_date(0, 4), note="  MONOPRIX ")
        _expense(client, auth_headers, "50.000", date=_month_date(0, 5), note="Uber")
        # No note: not a merchant.
        _expense(client, auth_headers, "10.000", date=_month_date(0, 6))
        # Another month: excluded.
        _expense(client, auth_headers, "500.000", date=_month_date(-1, 5), note="Monoprix")

        body = _ask(client, auth_headers, {"type": "top_merchants", "period": _month(0)})
        merchants = body["figures"]["merchants"]
        assert [item["label"] for item in merchants] == ["Monoprix", "Uber"]
        assert merchants[0]["total"] == "100.000"
        assert merchants[0]["count"] == 3
        assert merchants[1]["total"] == "50.000"
        assert merchants[1]["count"] == 1
        assert "Monoprix (100.000 TND sur 3 dépenses)" in body["answer"]
        assert "Uber (50.000 TND sur 1 dépense)" in body["answer"]

    def test_ranking_and_cap(self, client: FlaskClient, auth_headers: dict) -> None:
        for index in range(7):
            _expense(
                client,
                auth_headers,
                f"{(index + 1) * 10}.000",
                date=_month_date(0, index + 1),
                note=f"commercant {index}",
            )
        body = _ask(client, auth_headers, {"type": "top_merchants", "period": _month(0)})
        labels = [item["label"] for item in body["figures"]["merchants"]]
        assert len(labels) == 5
        assert labels[0] == "commercant 6"  # 70.000 TND, the largest
        assert labels[-1] == "commercant 2"  # cap at 5 merchants

    def test_empty_answer_without_notes(self, client: FlaskClient, auth_headers: dict) -> None:
        _expense(client, auth_headers, "10.000", date=_month_date(0, 3))
        body = _ask(client, auth_headers, {"type": "top_merchants", "period": _month(0)})
        assert "impossible d'identifier des commerçants" in body["answer"]
        assert body["figures"]["merchants"] == []


class TestIsolation:
    def test_answers_never_mix_users(
        self, client: FlaskClient, auth_headers: dict, second_user_headers: dict
    ) -> None:
        food_a = _category_id(client, auth_headers, "Alimentation")
        _expense(client, auth_headers, "111.000", date=_month_date(0, 5), category_id=food_a)

        food_b = _category_id(client, second_user_headers, "Alimentation")
        _expense(client, second_user_headers, "222.000", date=_month_date(0, 5), category_id=food_b)

        body_a = _ask(client, auth_headers, {"type": "total_by_category", "period": _month(0)})
        assert body_a["figures"]["total"] == "111.000"
        assert "222.000" not in body_a["answer"]

        body_b = _ask(
            client, second_user_headers, {"type": "total_by_category", "period": _month(0)}
        )
        assert body_b["figures"]["total"] == "222.000"
        assert "111.000" not in body_b["answer"]

        biggest_b = _ask(client, second_user_headers, {"type": "biggest_expense"})
        assert biggest_b["figures"]["transaction"]["amount"] == "222.000"


class TestInvalidQuestions:
    def test_unknown_type_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.post(ASK, json={"type": "meaning_of_life"}, headers=auth_headers)
        assert response.status_code == 422
        body = response.get_json()
        assert body["error"]["code"] == "validation_error"

    def test_missing_type_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.post(ASK, json={}, headers=auth_headers)
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "validation_error"

    def test_malformed_period_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        for period in ("2026-13", "2026-1", "not-a-month", "2026/12"):
            response = client.post(
                ASK, json={"type": "total_by_category", "period": period}, headers=auth_headers
            )
            assert response.status_code == 422, period
            assert response.get_json()["error"]["code"] == "validation_error"

    def test_period_rejected_for_current_month_questions(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        for question_type in ("budget_status", "month_over_month"):
            response = client.post(
                ASK,
                json={"type": question_type, "period": _month(0)},
                headers=auth_headers,
            )
            assert response.status_code == 422, question_type
            assert response.get_json()["error"]["code"] == "validation_error"

    def test_missing_body_is_400(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.post(ASK, headers=auth_headers)
        assert response.status_code == 400
        assert response.get_json()["error"]["code"] == "bad_json"

    def test_requires_authentication(self, client: FlaskClient) -> None:
        response = client.post(ASK, json={"type": "budget_status"})
        assert response.status_code == 401
