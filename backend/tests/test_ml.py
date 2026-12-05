"""ML smart categorization tests: classifier unit behavior + the endpoint.

The classifier is exercised directly for its mathematical contract
(tokenization, smoothing, determinism, confidence bounds) and through the
API for the service contract (per-user training, type filtering, graceful
"not enough data" answer).
"""

from __future__ import annotations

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
