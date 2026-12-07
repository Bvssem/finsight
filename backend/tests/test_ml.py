"""ML smart categorization tests: classifier unit behavior + the endpoint.

The classifier is exercised directly for its mathematical contract
(tokenization, smoothing, determinism, confidence bounds) and through the
API for the service contract (per-user training, type filtering, graceful
"not enough data" answer).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from flask.testing import FlaskClient

from app.ml.categorizer import NaiveBayesClassifier, tokenize

# --------------------------------------------------------------------- unit


class TestTokenizer:
    def test_lowercase_and_split(self) -> None:
        assert tokenize("Carrefour Market") == ["carrefour", "market"]

    def test_french_accents_preserved(self) -> None:
        assert tokenize("Boulangerie Amina — café") == ["boulangerie", "amina", "caf\u00e9"]

    def test_digits_kept_as_tokens(self) -> None:
        assert tokenize("Facture 12/03/2026") == ["facture", "12", "03", "2026"]

    def test_short_tokens_dropped(self) -> None:
        # Single characters ("a", "je" is 2 chars — KEPT) are the noise floor.
        assert tokenize("a b c 12 abc") == ["12", "abc"]
        assert tokenize("je tu 12 abc") == ["je", "tu", "12", "abc"]

    def test_token_cap(self) -> None:
        tokens = tokenize(" ".join(f"w{index}" for index in range(100)))
        assert len(tokens) == 60

    def test_empty(self) -> None:
        assert tokenize("... !!! ;;;") == []


class TestClassifier:
    def test_untrained_predicts_nothing(self) -> None:
        assert NaiveBayesClassifier().predict("courses", limit=3) == []

    def test_predicts_the_trained_class(self) -> None:
        model = NaiveBayesClassifier()
        model.train(
            [
                ("courses carrefour market", "food"),
                ("courses monoprix", "food"),
                ("essence total", "fuel"),
                ("essence shell", "fuel"),
            ]
        )
        ranked = model.predict("courses carrefour", limit=3)
        assert ranked[0][0] == "food"
        assert all(0.0 <= confidence <= 1.0 for _, confidence in ranked)

    def test_confidences_sum_to_one(self) -> None:
        model = NaiveBayesClassifier()
        model.train(
            [
                ("aa bb", "x"),
                ("aa bb", "x"),
                ("cc dd", "y"),
                ("cc dd", "y"),
            ]
        )
        ranked = model.predict("aa bb cc dd", limit=5)
        assert len(ranked) == 2
        assert abs(sum(confidence for _, confidence in ranked) - 1.0) < 1e-9

    def test_single_sample_class_is_skipped(self) -> None:
        model = NaiveBayesClassifier()
        model.train(
            [
                ("aa bb", "x"),
                ("aa bb", "x"),
                ("lonely", "z"),  # only one document: not enough evidence
            ]
        )
        ranked = model.predict("lonely aa bb", limit=3)
        assert [label for label, _ in ranked] == ["x"]

    def test_unseen_token_still_scores(self) -> None:
        model = NaiveBayesClassifier()
        model.train(
            [
                ("aa bb", "x"),
                ("aa bb", "x"),
                ("cc dd", "y"),
                ("cc dd", "y"),
            ]
        )
        ranked = model.predict("zzz", limit=2)
        assert len(ranked) == 2  # Laplace smoothing: no zero probabilities

    def test_deterministic(self) -> None:
        samples = [("aa bb", "x"), ("aa bb", "x"), ("cc dd", "y"), ("cc dd", "y")]
        first = NaiveBayesClassifier()
        first.train(samples)
        second = NaiveBayesClassifier()
        second.train(samples)
        assert first.predict("aa", limit=2) == second.predict("aa", limit=2)
        assert first.predict("aa", limit=2) != []

    def test_limit_truncates(self) -> None:
        model = NaiveBayesClassifier()
        model.train(
            [
                ("aa", "x"),
                ("aa", "x"),
                ("bb", "y"),
                ("bb", "y"),
                ("cc", "z"),
                ("cc", "z"),
            ]
        )
        assert len(model.predict("aa bb cc", limit=2)) == 2


# ------------------------------------------------------------------ endpoint


def _create_transaction(
    client: FlaskClient,
    headers: dict[str, str],
    *,
    note: str,
    category_id: str,
) -> None:
    response = client.post(
        "/api/v1/transactions",
        json={
            "type": "expense",
            "amount": "25.000",
            "category_id": category_id,
            "note": note,
            "date": "2026-12-01T00:00:00Z",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.get_json()


def _category_id(client: FlaskClient, headers: dict[str, str], name: str) -> str:
    response = client.get("/api/v1/categories", headers=headers)
    assert response.status_code == 200
    items = response.get_json()["items"]
    return next(str(item["id"]) for item in items if item["name"] == name)


class TestSuggestEndpoint:
    def test_no_history_returns_untrained(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get(
            "/api/v1/ml/suggest", query_string={"note": "courses carrefour"}, headers=auth_headers
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body == {"trained": False, "samples": 0, "items": []}

    def test_suggests_the_matching_category(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        transport = _category_id(client, auth_headers, "Transport")

        for note in ("courses carrefour", "courses monoprix", "carrefour market"):
            _create_transaction(client, auth_headers, note=note, category_id=food)
        for note in ("essence total", "essence shell"):
            _create_transaction(client, auth_headers, note=note, category_id=transport)

        response = client.get(
            "/api/v1/ml/suggest",
            query_string={"note": "courses carrefour"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["trained"] is True
        assert body["samples"] == 5
        assert body["items"][0]["category_id"] == food
        assert body["items"][0]["name"] == "Alimentation"
        assert 0.0 < body["items"][0]["confidence"] <= 1.0
        # Every hydrated suggestion belongs to the user's own categories.
        assert {item["category_id"] for item in body["items"]} <= {food, transport}

    def test_type_filter_restricts_training(self, client: FlaskClient, auth_headers: dict) -> None:
        food = _category_id(client, auth_headers, "Alimentation")
        salary = _category_id(client, auth_headers, "Salaire")

        for note in ("courses carrefour", "courses monoprix"):
            _create_transaction(client, auth_headers, note=note, category_id=food)
        for note in ("salaire employeur", "virement salaire"):
            response = client.post(
                "/api/v1/transactions",
                json={
                    "type": "income",
                    "amount": "2000.000",
                    "category_id": salary,
                    "note": note,
                    "date": "2026-12-01T00:00:00Z",
                },
                headers=auth_headers,
            )
            assert response.status_code == 201

        # Only income samples: too few for a model.
        response = client.get(
            "/api/v1/ml/suggest",
            query_string={"note": "salaire", "type": "income"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["trained"] is False

    def test_too_short_note_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get(
            "/api/v1/ml/suggest", query_string={"note": "ab"}, headers=auth_headers
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "validation_error"

    def test_requires_auth(self, client: FlaskClient) -> None:
        response = client.get("/api/v1/ml/suggest", query_string={"note": "courses"})
        assert response.status_code == 401


# --------------------------------------------------- Phase 4: anomaly detector


class TestModifiedZScore:
    def test_no_priors_is_no_verdict(self) -> None:
        from app.ml.anomaly import modified_z_score

        assert modified_z_score(Decimal("10.000"), []) is None

    def test_zero_mad_same_amount_is_no_anomaly(self) -> None:
        from app.ml.anomaly import modified_z_score

        priors = [Decimal("25.000")] * 8
        assert modified_z_score(Decimal("25.000"), priors) is None

    def test_zero_mad_floored_at_five_percent_of_median(self) -> None:
        from app.ml.anomaly import MAD_FLOOR_RATIO, modified_z_score

        # Constant baseline (a subscription): MAD 0 -> floor 5% of median.
        priors = [Decimal("25.000")] * 8
        score = modified_z_score(Decimal("90.000"), priors)
        assert score == Decimal("0.6745") * Decimal(65) / (Decimal("25.000") * MAD_FLOOR_RATIO)
        assert score >= 3.5  # a real price jump still flags

    def test_zero_mad_tiny_drift_is_not_an_anomaly(self) -> None:
        from app.ml.anomaly import modified_z_score

        # The outlier contaminates the MAD to zero; a later 2-unit drift
        # must not fire the "infinite" score the raw sentinel would give.
        priors = [Decimal("30")] * 8 + [Decimal("500")]
        assert modified_z_score(Decimal("32"), priors) < Decimal("3.5")

    def test_degenerate_zero_baseline_is_no_verdict(self) -> None:
        from app.ml.anomaly import modified_z_score

        assert modified_z_score(Decimal("10"), [Decimal("0")] * 8) is None

    def test_known_value(self) -> None:
        from app.ml.anomaly import modified_z_score

        # median 30, deviations [20,10,10,0,0,0,10,10] -> MAD 10
        priors = [Decimal(value) for value in ("10", "20", "20", "30", "30", "30", "40", "40")]
        score = modified_z_score(Decimal("35"), priors)
        assert score == Decimal("0.6745") * Decimal(5) / Decimal(10)

        # 0.6745 * 470 / 10 = 31.7015 for the outlier
        outlier = modified_z_score(Decimal("500"), priors)
        assert outlier == Decimal("0.6745") * Decimal(470) / Decimal(10)


class TestDetectAnomalies:
    @staticmethod
    def _row(index: int, amount: str, category: str, note: str = "dépense") -> dict[str, object]:
        return {
            "_id": f"t{index}",
            "amount": Decimal(amount),
            "date": datetime(2026, 7, 1) + timedelta(hours=index),
            "category_id": category,
            "note": note,
        }

    def test_flags_high_severity_outlier(self) -> None:
        from app.ml.anomaly import detect_anomalies

        rows = [self._row(index, "30", "food") for index in range(8)]
        rows.append(self._row(8, "500", "food", "grosse courses"))
        rows.append(self._row(9, "32", "food"))  # normal tail, not flagged

        anomalies = detect_anomalies(rows)
        assert len(anomalies) == 1
        anomaly = anomalies[0]
        assert anomaly["transaction_id"] == "t8"
        assert anomaly["amount"] == Decimal("500")
        assert anomaly["median"] == Decimal("30")
        assert anomaly["sample_size"] == 8
        assert anomaly["z_score"] >= 3.5
        assert anomaly["severity"] == "high"

    def test_min_samples_guard(self) -> None:
        from app.ml.anomaly import detect_anomalies

        # 7 priors only: even an absurd amount is NOT scored.
        rows = [self._row(index, "30", "food") for index in range(7)]
        rows.append(self._row(7, "9999", "food"))
        assert detect_anomalies(rows) == []

    def test_newest_first(self) -> None:
        from app.ml.anomaly import detect_anomalies

        rows = [self._row(index, "30", "food") for index in range(8)]
        rows.append(self._row(8, "800", "food"))
        rows.append(self._row(9, "25", "food"))
        rows.append(self._row(10, "900", "food"))

        anomalies = detect_anomalies(rows)
        assert [anomaly["transaction_id"] for anomaly in anomalies] == ["t10", "t8"]

    def test_categories_are_independent_buckets(self) -> None:
        from app.ml.anomaly import detect_anomalies

        rows = [self._row(index, "30", "food") for index in range(8)]
        # An outlier for "transport" whose own history is tiny: not scored.
        rows.append(self._row(8, "900", "transport"))
        assert detect_anomalies(rows) == []

    def test_uncategorized_share_a_bucket(self) -> None:
        from app.ml.anomaly import detect_anomalies

        rows = [self._row(index, "30", None) for index in range(8)]
        rows.append(self._row(8, "700", None))
        anomalies = detect_anomalies(rows)
        assert len(anomalies) == 1
        assert anomalies[0]["category_id"] is None

    def test_deterministic(self) -> None:
        from app.ml.anomaly import detect_anomalies

        rows = [self._row(index, "30", "food") for index in range(8)]
        rows.append(self._row(8, "800", "food"))
        assert detect_anomalies(rows) == detect_anomalies(rows)


# ------------------------------------------------- Phase 4: recommendation rules


class TestMonthKeys:
    def test_last_three_months(self) -> None:
        from app.ml.recommendations import month_keys

        assert month_keys(datetime(2026, 12, 6), 3) == ["2026-10", "2026-11", "2026-12"]

    def test_year_rollover(self) -> None:
        from app.ml.recommendations import month_keys

        assert month_keys(datetime(2027, 1, 15), 3) == ["2026-11", "2026-12", "2027-01"]


class TestOverrunRisks:
    def test_projection_exceeding_budget_is_a_risk(self) -> None:
        from app.ml.recommendations import overrun_risks

        risks = overrun_risks(
            {"food": Decimal("100")},
            {"food": Decimal("50")},
            now=datetime(2026, 12, 6, 12),
        )
        assert len(risks) == 1
        assert risks[0]["kind"] == "budget_overrun_risk"
        assert risks[0]["budget"] == Decimal("50")
        assert risks[0]["spent"] == Decimal("100")
        # 100 * 31 / 6 = 516.667 (rounded to 3 decimals)
        assert risks[0]["projection"] == Decimal("516.667")

    def test_on_pace_budget_is_no_risk(self) -> None:
        from app.ml.recommendations import overrun_risks

        assert (
            overrun_risks(
                {"food": Decimal("10")},
                {"food": Decimal("5000")},
                now=datetime(2026, 12, 6, 12),
            )
            == []
        )

    def test_last_day_does_not_extrapolate(self) -> None:
        from app.ml.recommendations import overrun_risks

        risks = overrun_risks(
            {"food": Decimal("40")},
            {"food": Decimal("50")},
            now=datetime(2026, 12, 31, 23),
        )
        assert risks == []  # 40 <= 50: no risk even on the last day

    def test_global_budget_key_none(self) -> None:
        from app.ml.recommendations import overrun_risks

        risks = overrun_risks(
            {None: Decimal("100")},
            {None: Decimal("50")},
            now=datetime(2026, 12, 6, 12),
        )
        assert len(risks) == 1
        assert risks[0]["category_id"] is None


class TestRecurringExpenses:
    @staticmethod
    def _row(day: int, amount: str, note: str = "Netflix abonnement") -> dict[str, object]:
        return {
            "note": note,
            "amount": Decimal(amount),
            "date": datetime(2026, 9, 1) + timedelta(days=day),
        }

    def test_monthly_cadence_detected(self) -> None:
        from app.ml.recommendations import recurring_expenses

        rows = [
            self._row(0, "45.000"),
            self._row(30, "45.500"),
            self._row(60, "44.900"),
        ]
        found = recurring_expenses(rows)
        assert len(found) == 1
        assert found[0]["kind"] == "recurring_expense"
        assert found[0]["note"] == "Netflix abonnement"
        assert found[0]["amount"] == Decimal("45.000")
        assert found[0]["occurrences"] == 3

    def test_irregular_gaps_rejected(self) -> None:
        from app.ml.recommendations import recurring_expenses

        rows = [self._row(0, "45.000"), self._row(10, "45.000"), self._row(40, "45.000")]
        assert recurring_expenses(rows) == []

    def test_unstable_amount_rejected(self) -> None:
        from app.ml.recommendations import recurring_expenses

        rows = [self._row(0, "45.000"), self._row(30, "45.000"), self._row(60, "200.000")]
        assert recurring_expenses(rows) == []

    def test_too_few_occurrences_rejected(self) -> None:
        from app.ml.recommendations import recurring_expenses

        rows = [self._row(0, "45.000"), self._row(30, "45.000")]
        assert recurring_expenses(rows) == []

    def test_note_normalization_ignores_case_and_spacing(self) -> None:
        from app.ml.recommendations import recurring_expenses

        rows = [
            {"note": "Netflix  Abonnement", "amount": Decimal("45"), "date": datetime(2026, 9, 1)},
            {"note": "netflix abonnement ", "amount": Decimal("45"), "date": datetime(2026, 10, 1)},
            {"note": "NETFLIX ABONNEMENT", "amount": Decimal("45"), "date": datetime(2026, 11, 1)},
        ]
        assert len(recurring_expenses(rows)) == 1


class TestBudgetSuggestions:
    def test_median_of_recent_months(self) -> None:
        from app.ml.recommendations import budget_suggestions

        monthly = {"transport": {"2026-10": Decimal("100"), "2026-11": Decimal("120")}}
        suggestions = budget_suggestions(monthly, set(), now=datetime(2026, 12, 6))
        assert len(suggestions) == 1
        assert suggestions[0]["kind"] == "budget_suggestion"
        assert suggestions[0]["category_id"] == "transport"
        assert suggestions[0]["amount"] == Decimal("110.000")
        assert suggestions[0]["months_present"] == 2

    def test_budgeted_category_skipped(self) -> None:
        from app.ml.recommendations import budget_suggestions

        monthly = {"transport": {"2026-10": Decimal("100"), "2026-11": Decimal("120")}}
        assert budget_suggestions(monthly, {"transport"}, now=datetime(2026, 12, 6)) == []

    def test_single_month_is_not_stable(self) -> None:
        from app.ml.recommendations import budget_suggestions

        monthly = {"transport": {"2026-11": Decimal("100")}}
        assert budget_suggestions(monthly, set(), now=datetime(2026, 12, 6)) == []

    def test_uncategorized_bucket_skipped(self) -> None:
        from app.ml.recommendations import budget_suggestions

        monthly = {None: {"2026-10": Decimal("100"), "2026-11": Decimal("120")}}
        assert budget_suggestions(monthly, set(), now=datetime(2026, 12, 6)) == []


class TestSavingsHint:
    def test_top_category_twenty_percent(self) -> None:
        from app.ml.recommendations import savings_hint

        monthly = {
            "food": {
                "2026-10": Decimal("300"),
                "2026-11": Decimal("300"),
                "2026-12": Decimal("300"),
            },
            "transport": {"2026-10": Decimal("100"), "2026-11": Decimal("100")},
        }
        hints = savings_hint(monthly, now=datetime(2026, 12, 15))
        assert len(hints) == 1
        assert hints[0]["kind"] == "savings_hint"
        assert hints[0]["category_id"] == "food"
        assert hints[0]["monthly_total"] == Decimal("300.000")
        assert hints[0]["amount"] == Decimal("60.000")

    def test_no_expenses_no_hint(self) -> None:
        from app.ml.recommendations import savings_hint

        assert savings_hint({}, now=datetime(2026, 12, 15)) == []


class TestBuildRecommendations:
    def test_risk_first_and_cap(self) -> None:
        from app.constants import ML_MAX_RECOMMENDATIONS
        from app.ml.recommendations import build_recommendations

        month_to_date = {f"cat{index}": Decimal("100") for index in range(8)}
        budgets = {f"cat{index}": Decimal("10") for index in range(8)}
        monthly = {f"cat{index}": {"2026-11": Decimal("100")} for index in range(8)}

        items = build_recommendations(
            month_to_date=month_to_date,
            budgets=budgets,
            transactions=[],
            monthly_totals=monthly,  # type: ignore[arg-type]
            budgeted_keys=set(),
            now=datetime(2026, 12, 6, 12),
        )
        assert len(items) == ML_MAX_RECOMMENDATIONS
        assert all(item["kind"] == "budget_overrun_risk" for item in items)
