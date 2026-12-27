"""Scope classification tests (task 9).

Three layers:

* the optional ``scope`` field on transactions — validation, create/update,
  list filter, CSV import, offline sync and the data export;
* the per-user classifier endpoints — suggest (user model / cold-start seed
  dataset / keyword rules), retrain (versioned metadata + honest held-out
  metrics) and metrics, with per-user isolation (another user's labels never
  train this user's model);
* the unit contract of the classifier itself — rules, determinism, metrics
  shape and the shipped cold-start seed.
"""

from __future__ import annotations

from typing import Any

from flask import Flask
from flask.testing import FlaskClient

from app.constants import (
    SCOPE_MIN_SAMPLES_PER_CLASS,
    SCOPE_MIN_TRAINING_SAMPLES,
    TRANSACTION_SCOPES,
)
from app.ml.scope_classifier import (
    SCOPE_CLASSES,
    class_counts,
    predict_scope,
    rule_based_scope,
    train_and_evaluate,
)
from app.ml.scope_seed import COLD_START_SAMPLES

# ----------------------------------------------------------------- helpers


def _create(
    client: FlaskClient,
    headers: dict[str, str],
    *,
    note: str,
    scope: str | None,
    day: int = 1,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "type": "expense",
        "amount": "25.000",
        "note": note,
        "date": f"2026-12-{day:02d}T00:00:00Z",
    }
    if scope is not None:
        payload["scope"] = scope
    response = client.post("/api/v1/transactions", json=payload, headers=headers)
    assert response.status_code == 201, response.get_json()
    return response.get_json()  # type: ignore[no-any-return]


def _seed_user_model(client: FlaskClient, headers: dict[str, str], *, swap: bool = False) -> None:
    """Twelve labelled notes (6 personal + 6 professional, optionally swapped)."""
    for index in range(6):
        _create(
            client,
            headers,
            note=f"facture client numero {index}",
            scope="personal" if swap else "professional",
            day=index + 1,
        )
        _create(
            client,
            headers,
            note=f"courses monoprix numero {index}",
            scope="professional" if swap else "personal",
            day=index + 1,
        )


def _suggest(client: FlaskClient, headers: dict[str, str], note: str) -> dict[str, Any]:
    response = client.get("/api/v1/ml/scope/suggest", query_string={"note": note}, headers=headers)
    assert response.status_code == 200, response.get_json()
    return response.get_json()  # type: ignore[no-any-return]


def _retrain(client: FlaskClient, headers: dict[str, str]) -> dict[str, Any]:
    response = client.post("/api/v1/ml/scope/retrain", headers=headers)
    assert response.status_code == 200, response.get_json()
    return response.get_json()  # type: ignore[no-any-return]


def _import_csv(client: FlaskClient, headers: dict[str, str], content: str) -> dict[str, Any]:
    response = client.post(
        "/api/v1/imports",
        json={"filename": "scope.csv", "content": content},
        headers=headers,
    )
    return response  # type: ignore[no-any-return]


_CSV_HEADER = "date,type,amount,category,note,scope\n"


# ------------------------------------------------- the scope field (CRUD)


class TestScopeField:
    def test_create_with_scope_roundtrip(self, client: FlaskClient, auth_headers: dict) -> None:
        created = _create(client, auth_headers, note="Courses Monoprix", scope="personal")
        assert created["scope"] == "personal"

        fetched = client.get(f"/api/v1/transactions/{created['id']}", headers=auth_headers)
        assert fetched.status_code == 200
        assert fetched.get_json()["scope"] == "personal"

    def test_create_without_scope_defaults_to_none(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        created = _create(client, auth_headers, note="Courses Monoprix", scope=None)
        assert created["scope"] is None

    def test_invalid_scope_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.post(
            "/api/v1/transactions",
            json={
                "type": "expense",
                "amount": "25.000",
                "date": "2026-12-01T00:00:00Z",
                "scope": "entreprise",
            },
            headers=auth_headers,
        )
        assert response.status_code == 422
        body = response.get_json()
        assert body["error"]["code"] == "validation_error"
        assert "message" in body["error"]

    def test_update_sets_and_clears_the_scope(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        created = _create(client, auth_headers, note="Facture client", scope="professional")
        transaction_id = created["id"]

        updated = client.patch(
            f"/api/v1/transactions/{transaction_id}",
            json={"scope": "personal"},
            headers=auth_headers,
        )
        assert updated.status_code == 200, updated.get_json()
        assert updated.get_json()["scope"] == "personal"

        cleared = client.patch(
            f"/api/v1/transactions/{transaction_id}",
            json={"scope": ""},
            headers=auth_headers,
        )
        assert cleared.status_code == 200, cleared.get_json()
        assert cleared.get_json()["scope"] is None

    def test_update_invalid_scope_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        created = _create(client, auth_headers, note="Facture client", scope=None)
        response = client.patch(
            f"/api/v1/transactions/{created['id']}",
            json={"scope": "perso pro"},
            headers=auth_headers,
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "validation_error"

    def test_list_filter_by_scope(self, client: FlaskClient, auth_headers: dict) -> None:
        _create(client, auth_headers, note="Courses Monoprix", scope="personal", day=1)
        _create(client, auth_headers, note="Cinéma famille", scope="personal", day=2)
        _create(client, auth_headers, note="Facture client", scope="professional", day=3)
        _create(client, auth_headers, note="Achat divers", scope=None, day=4)

        listing = client.get(
            "/api/v1/transactions", query_string={"scope": "professional"}, headers=auth_headers
        )
        assert listing.status_code == 200
        items = listing.get_json()["items"]
        assert [item["note"] for item in items] == ["Facture client"]
        assert listing.get_json()["total"] == 1

        personal = client.get(
            "/api/v1/transactions", query_string={"scope": "personal"}, headers=auth_headers
        )
        assert personal.get_json()["total"] == 2

        everything = client.get("/api/v1/transactions", headers=auth_headers)
        assert everything.get_json()["total"] == 4  # unscoped included by default

        invalid = client.get(
            "/api/v1/transactions", query_string={"scope": "mixed"}, headers=auth_headers
        )
        assert invalid.status_code == 422
        assert invalid.get_json()["error"]["code"] == "validation_error"

    def test_filter_lists_are_user_scoped(
        self, client: FlaskClient, auth_headers: dict, second_user_headers: dict
    ) -> None:
        """IDOR: the other user's scoped transactions never appear in my list."""
        _create(client, auth_headers, note="Facture client", scope="professional")
        _create(client, second_user_headers, note="Courses Monoprix", scope="personal")

        mine = client.get(
            "/api/v1/transactions", query_string={"scope": "personal"}, headers=auth_headers
        )
        assert mine.status_code == 200
        assert mine.get_json()["total"] == 0  # the other user's row is invisible

        theirs = client.get(
            "/api/v1/transactions",
            query_string={"scope": "personal"},
            headers=second_user_headers,
        )
        assert theirs.get_json()["total"] == 1


class TestScopeImport:
    def test_csv_scope_column_imports_both_values(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        content = (
            _CSV_HEADER
            + "2026-12-01,expense,25.000,Alimentation,Courses Monoprix,personnel\n"
            + "2026-12-02,expense,80.000,Transport,Mission client Gabès,professionnel\n"
            + "2026-12-03,expense,12.500,Loisirs,Café entre amis,\n"
        )
        response = _import_csv(client, auth_headers, content)
        assert response.status_code == 201, response.get_json()

        listing = client.get("/api/v1/transactions", headers=auth_headers)
        scopes = {item["note"]: item["scope"] for item in listing.get_json()["items"]}
        assert scopes["Courses Monoprix"] == "personal"  # French alias accepted
        assert scopes["Mission client Gabès"] == "professional"
        assert scopes["Café entre amis"] is None  # empty cell = no scope

    def test_csv_without_scope_column_still_imports(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        content = (
            "date,type,amount,category,note\n"
            "2026-12-01,expense,25.000,Alimentation,Courses Monoprix\n"
        )
        response = _import_csv(client, auth_headers, content)
        assert response.status_code == 201, response.get_json()
        listing = client.get("/api/v1/transactions", headers=auth_headers)
        assert listing.get_json()["items"][0]["scope"] is None

    def test_csv_invalid_scope_fails_the_whole_import(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        content = (
            _CSV_HEADER
            + "2026-12-01,expense,25.000,Alimentation,Courses Monoprix,personnel\n"
            + "2026-12-02,expense,80.000,Transport,Mission client,mixte\n"
        )
        response = _import_csv(client, auth_headers, content)
        assert response.status_code == 422
        body = response.get_json()
        assert body["error"]["code"] == "import_row_errors"
        assert body["error"]["details"]["errors"][0]["field"] == "scope"

        # All-or-nothing: the valid first row was NOT imported.
        listing = client.get("/api/v1/transactions", headers=auth_headers)
        assert listing.get_json()["total"] == 0


class TestScopeSync:
    def test_push_create_and_update_carry_the_scope(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        pushed = client.post(
            "/api/v1/sync/push",
            json={
                "items": [
                    {
                        "op": "create",
                        "client_id": "scope-create-0001",
                        "data": {
                            "type": "expense",
                            "amount": "25.000",
                            "note": "Facture client ABC",
                            "date": "2026-12-01T00:00:00Z",
                            "scope": "professional",
                        },
                    }
                ]
            },
            headers=auth_headers,
        )
        assert pushed.status_code == 200, pushed.get_json()
        created = pushed.get_json()["results"][0]
        assert created["status"] == "applied"
        assert created["transaction"]["scope"] == "professional"

        transaction_id = created["transaction"]["id"]
        updated = client.post(
            "/api/v1/sync/push",
            json={
                "items": [
                    {
                        "op": "update",
                        "client_id": "scope-update-0001",
                        "transaction_id": transaction_id,
                        "data": {"scope": "personal"},
                    }
                ]
            },
            headers=auth_headers,
        )
        assert updated.status_code == 200, updated.get_json()
        assert updated.get_json()["results"][0]["transaction"]["scope"] == "personal"

    def test_pull_returns_the_scope(self, client: FlaskClient, auth_headers: dict) -> None:
        _create(client, auth_headers, note="Courses Monoprix", scope="personal")
        pulled = client.get("/api/v1/sync/pull", headers=auth_headers)
        assert pulled.status_code == 200
        assert pulled.get_json()["items"][0]["scope"] == "personal"


# ------------------------------------------------- suggest / retrain / metrics


class TestScopeSuggest:
    def test_requires_auth(self, client: FlaskClient) -> None:
        assert (
            client.get("/api/v1/ml/scope/suggest", query_string={"note": "courses"}).status_code
            == 401
        )

    def test_short_note_is_422(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get(
            "/api/v1/ml/scope/suggest", query_string={"note": "ab"}, headers=auth_headers
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "validation_error"

    def test_cold_start_answers_with_no_history(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        """Below the minimum (10 labelled), the shipped seed dataset answers."""
        body = _suggest(client, auth_headers, "Facture client ABC Sarl")
        assert body["source"] in {"cold_start", "rules"}
        assert body["scope"] == "professional"
        assert body["labelled"] == 0
        assert body["minimum_samples"] == SCOPE_MIN_TRAINING_SAMPLES
        assert body["minimum_per_class"] == SCOPE_MIN_SAMPLES_PER_CLASS

    def test_cold_start_personal_note(self, client: FlaskClient, auth_headers: dict) -> None:
        body = _suggest(client, auth_headers, "Courses Monoprix famille")
        assert body["scope"] == "personal"

    def test_no_confident_answer_is_null(self, client: FlaskClient, auth_headers: dict) -> None:
        """Gibberish: the model is unsure AND the rules find no keyword."""
        body = _suggest(client, auth_headers, "xyz abc def ghi")
        assert body["scope"] is None
        assert body["source"] in {"cold_start", "user_model"}

    def test_user_model_takes_over_at_the_minimum(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        _seed_user_model(client, auth_headers)
        body = _suggest(client, auth_headers, "facture client numero 9")
        assert body["source"] == "user_model"
        assert body["scope"] == "professional"
        assert body["labelled"] == 12  # 6 + 6 seeded labels
        assert body["minimum_samples"] == SCOPE_MIN_TRAINING_SAMPLES

    def test_user_model_learns_this_users_labels_not_the_seed_semantics(
        self, client: FlaskClient, auth_headers: dict
    ) -> None:
        """The same notes labelled the OTHER way must flip the suggestion:
        the model trains on the user's corrections, not on the seed's meaning
        of "facture client" (professional).
        """
        _seed_user_model(client, auth_headers, swap=True)
        body = _suggest(client, auth_headers, "facture client numero 9")
        assert body["source"] == "user_model"
        assert body["scope"] == "personal"

    def test_another_users_labels_never_train_my_model(
        self, client: FlaskClient, auth_headers: dict, second_user_headers: dict
    ) -> None:
        """IDOR: user A labels "facture client" professional; user B labels the
        same notes personal. A's suggestion must stay professional — B's
        labels never enter A's model.
        """
        _seed_user_model(client, auth_headers)  # A: facture client = professional
        _seed_user_model(client, second_user_headers, swap=True)  # B: swapped

        body = _suggest(client, auth_headers, "facture client numero 9")
        assert body["source"] == "user_model"
        assert body["scope"] == "professional"

    def test_unlabelled_notes_do_not_train(self, client: FlaskClient, auth_headers: dict) -> None:
        """Notes without a scope are not training data (labelled stays 0)."""
        for index in range(12):
            _create(client, auth_headers, note=f"note sans portee {index}", scope=None)
        body = _suggest(client, auth_headers, "Courses Monoprix")
        assert body["labelled"] == 0
        assert body["source"] in {"cold_start", "rules"}


class TestScopeRetrain:
    def test_requires_auth(self, client: FlaskClient) -> None:
        assert client.post("/api/v1/ml/scope/retrain").status_code == 401

    def test_cold_start_retrain_without_data(self, client: FlaskClient, auth_headers: dict) -> None:
        body = _retrain(client, auth_headers)
        assert body["version"] == 1
        assert body["source"] == "cold_start"
        assert body["labelled"] == 0
        assert body["class_counts"] == {"personal": 0, "professional": 0}
        metrics = body["metrics"]
        assert metrics["train_size"] + metrics["test_size"] == len(COLD_START_SAMPLES)
        assert set(metrics["per_class"]) == set(TRANSACTION_SCOPES)
        for row in metrics["per_class"].values():
            assert 0.0 <= row["precision"] <= 1.0
            assert 0.0 <= row["recall"] <= 1.0
            assert 0.0 <= row["f1"] <= 1.0
        assert len(metrics["confusion_matrix"]) == 2
        assert all(len(row) == 2 for row in metrics["confusion_matrix"])
        assert metrics["split"]["stratified"] is True
        assert metrics["split"]["random_state"] == 42

    def test_user_retrain_with_data(self, client: FlaskClient, auth_headers: dict) -> None:
        _seed_user_model(client, auth_headers)
        body = _retrain(client, auth_headers)
        assert body["version"] == 1
        assert body["source"] == "user"
        assert body["labelled"] == 12
        assert body["class_counts"] == {"personal": 6, "professional": 6}
        metrics = body["metrics"]
        assert metrics["train_size"] + metrics["test_size"] == 12
        assert metrics["test_size"] == 3  # ceil(20% of 12), both classes kept (stratified)
        # Confusion matrix support sums to the held-out size.
        support = (
            metrics["per_class"]["personal"]["support"]
            + metrics["per_class"]["professional"]["support"]
        )
        assert support == metrics["test_size"]

    def test_versions_increment(self, app: Flask, client: FlaskClient, auth_headers: dict) -> None:
        _seed_user_model(client, auth_headers)
        first = _retrain(client, auth_headers)
        second = _retrain(client, auth_headers)
        assert first["version"] == 1
        assert second["version"] == 2

        with app.app_context():
            db = app.extensions["mongo"]["db"]
            assert db["scope_models"].count_documents({}) == 2  # history is kept

    def test_corrections_feed_retraining(self, client: FlaskClient, auth_headers: dict) -> None:
        """A scope correction (PATCH) changes the next version's class counts."""
        _seed_user_model(client, auth_headers)
        first = _retrain(client, auth_headers)
        assert first["class_counts"] == {"personal": 6, "professional": 6}

        listing = client.get("/api/v1/transactions", headers=auth_headers)
        personal_ids = [
            item["id"] for item in listing.get_json()["items"] if item["scope"] == "personal"
        ]
        corrected = client.patch(
            f"/api/v1/transactions/{personal_ids[0]}",
            json={"scope": "professional"},
            headers=auth_headers,
        )
        assert corrected.status_code == 200, corrected.get_json()

        second = _retrain(client, auth_headers)
        assert second["version"] == first["version"] + 1
        assert second["class_counts"] == {"personal": 5, "professional": 7}

    def test_retrain_is_audited(self, app: Flask, client: FlaskClient, auth_headers: dict) -> None:
        from bson import ObjectId

        registered = client.post(
            "/api/v1/auth/register",
            json={
                "email": "audit-scope@example.tn",
                "password": "MotDePasse789",
                "full_name": "Audit Scope",
            },
        )
        assert registered.status_code == 201
        headers = {"Authorization": f"Bearer {registered.get_json()['access_token']}"}
        _retrain(client, headers)

        with app.app_context():
            db = app.extensions["mongo"]["db"]
            entry = db["audit_logs"].find_one({"action": "ml.scope_retrain"})
            assert entry is not None
            assert entry["details"]["version"] == 1
            assert entry["details"]["source"] == "cold_start"
            assert ObjectId.is_valid(str(entry["user_id"]))
            # No sensitive data in the audit entry.
            assert set(entry["details"]) <= {
                "version",
                "source",
                "labelled",
                "accuracy",
            }

    def test_retrain_is_per_user(
        self, client: FlaskClient, auth_headers: dict, second_user_headers: dict
    ) -> None:
        """IDOR: each user retrains their own model; counts never mix."""
        _seed_user_model(client, auth_headers)  # A: 12 labelled
        _retrain(client, auth_headers)  # A stores version 1 (source user)
        _retrain(client, second_user_headers)  # B: 0 labelled, cold_start

        mine = client.get("/api/v1/ml/scope/metrics", headers=auth_headers)
        assert mine.status_code == 200
        assert mine.get_json()["labelled"] == 12
        assert mine.get_json()["source"] == "user"

        theirs = client.get("/api/v1/ml/scope/metrics", headers=second_user_headers)
        assert theirs.get_json()["labelled"] == 0
        assert theirs.get_json()["source"] == "cold_start"
        assert theirs.get_json()["version"] == 1


class TestScopeMetrics:
    def test_requires_auth(self, client: FlaskClient) -> None:
        assert client.get("/api/v1/ml/scope/metrics").status_code == 401

    def test_untrained_is_200_false(self, client: FlaskClient, auth_headers: dict) -> None:
        response = client.get("/api/v1/ml/scope/metrics", headers=auth_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body == {
            "trained": False,
            "version": None,
            "source": None,
            "labelled": 0,
            "class_counts": {"personal": 0, "professional": 0},
            "minimum_samples": SCOPE_MIN_TRAINING_SAMPLES,
            "minimum_per_class": SCOPE_MIN_SAMPLES_PER_CLASS,
        }

    def test_returns_the_latest_version(self, client: FlaskClient, auth_headers: dict) -> None:
        _seed_user_model(client, auth_headers)
        _retrain(client, auth_headers)
        second = _retrain(client, auth_headers)

        response = client.get("/api/v1/ml/scope/metrics", headers=auth_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["trained"] is True
        assert body["version"] == second["version"] == 2
        assert body["metrics"] == second["metrics"]
        assert body["source"] == "user"

    def test_metrics_are_user_scoped(
        self, client: FlaskClient, auth_headers: dict, second_user_headers: dict
    ) -> None:
        _seed_user_model(client, auth_headers)
        _retrain(client, auth_headers)  # A trained

        # B never retrained: B sees trained: false regardless of A's model.
        response = client.get("/api/v1/ml/scope/metrics", headers=second_user_headers)
        assert response.get_json()["trained"] is False


# ------------------------------------------------- export & deletion cascade


class TestScopeLifecycle:
    def test_export_contains_the_scope_field(self, client: FlaskClient, auth_headers: dict) -> None:
        _create(client, auth_headers, note="Courses Monoprix", scope="personal")
        exported = client.get("/api/v1/users/me/export", headers=auth_headers)
        assert exported.status_code == 200
        transactions = exported.get_json()["transactions"]
        assert len(transactions) == 1
        assert transactions[0]["scope"] == "personal"

    def test_export_contains_scope_models(self, client: FlaskClient, auth_headers: dict) -> None:
        _seed_user_model(client, auth_headers)
        retrained = _retrain(client, auth_headers)
        exported = client.get("/api/v1/users/me/export", headers=auth_headers)
        assert exported.status_code == 200
        body = exported.get_json()
        assert body["counts"]["scope_models"] == 1
        models = body["scope_models"]
        assert len(models) == 1
        assert models[0]["version"] == retrained["version"]
        assert models[0]["source"] == "user"
        assert "metrics" in models[0]

    def test_deletion_cascade_removes_scope_models(
        self, app: Flask, client: FlaskClient, auth_headers: dict, registered: dict
    ) -> None:
        from bson import ObjectId

        user_id = ObjectId(registered["user"]["id"])
        _seed_user_model(client, auth_headers)
        _retrain(client, auth_headers)
        _retrain(client, auth_headers)

        with app.app_context():
            db = app.extensions["mongo"]["db"]
            assert db["scope_models"].count_documents({"user_id": user_id}) == 2

        response = client.post(
            "/api/v1/users/me/delete",
            json={"current_password": "MonMotDePasse123"},
            headers=auth_headers,
        )
        assert response.status_code == 200, response.get_json()
        assert response.get_json()["counts"]["scope_models"] == 2

        with app.app_context():
            db = app.extensions["mongo"]["db"]
            assert db["scope_models"].count_documents({"user_id": user_id}) == 0


# ------------------------------------------------- classifier unit contract


class TestScopeRules:
    def test_personal_keyword(self) -> None:
        assert rule_based_scope("Courses Monoprix du samedi") == "personal"

    def test_professional_keyword(self) -> None:
        assert rule_based_scope("Réunion client de suivi") == "professional"

    def test_dominant_side_wins(self) -> None:
        # "bureau" (professional) + "courses" + "cinéma" (personal): 2 > 1.
        assert rule_based_scope("courses cinéma et achat bureau") == "personal"

    def test_tie_is_none(self) -> None:
        assert rule_based_scope("courses facture") is None

    def test_no_keyword_is_none(self) -> None:
        assert rule_based_scope("achat divers") is None

    def test_accent_insensitive(self) -> None:
        assert rule_based_scope("reunion fournisseur") == "professional"
        assert rule_based_scope("pharmacie médicaments") == "personal"

    def test_phrase_keyword(self) -> None:
        assert rule_based_scope("paiement du loyer bureau de décembre") == "professional"
        assert rule_based_scope("loyer appartement décembre") == "personal"


class TestScopeClassifierUnit:
    def test_class_counts_always_lists_both_classes(self) -> None:
        assert class_counts(["personal"]) == {"personal": 1, "professional": 0}

    def test_train_and_evaluate_metrics_shape(self) -> None:
        samples = list(COLD_START_SAMPLES)
        _, metrics = train_and_evaluate(samples)
        assert 0.0 <= metrics["accuracy"] <= 1.0
        assert set(metrics["per_class"]) == set(SCOPE_CLASSES)
        matrix_total = sum(sum(row) for row in metrics["confusion_matrix"])
        assert matrix_total == metrics["test_size"]
        assert metrics["train_size"] + metrics["test_size"] == len(samples)

    def test_train_and_evaluate_is_deterministic(self) -> None:
        samples = list(COLD_START_SAMPLES)
        _, first = train_and_evaluate(samples)
        _, second = train_and_evaluate(samples)
        assert first == second

    def test_serving_pipeline_predicts_both_classes(self) -> None:
        pipeline, _ = train_and_evaluate(list(COLD_START_SAMPLES))
        scope, confidence = predict_scope(pipeline, "Facture client ABC Sarl")
        assert scope == "professional"
        assert 0.0 <= confidence <= 1.0
        personal_scope, _ = predict_scope(pipeline, "Courses Monoprix")
        assert personal_scope == "personal"

    def test_cold_start_seed_is_balanced_and_valid(self) -> None:
        assert len(COLD_START_SAMPLES) >= 40
        counts = class_counts(scope for _, scope in COLD_START_SAMPLES)
        assert counts["personal"] >= 20
        assert counts["professional"] >= 20
        assert all(scope in TRANSACTION_SCOPES for _, scope in COLD_START_SAMPLES)
