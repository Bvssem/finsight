"""Expense report tests (notes de frais, Phase 7).

Covers the status machine (legal + illegal transitions), ownership on every
resource and every foreign reference (IDOR answered with 404 / 422 with no
existence leak), the one-transaction-one-non-rejected-report rule (including
the database-level unique index), server-side Decimal128 totals, the
transaction deletion guard, the French PDF export, and the account
export/deletion cascade wiring.
"""

from __future__ import annotations

import os
import re
import zlib
from base64 import a85decode
from decimal import Decimal

import pytest
from bson import Decimal128, ObjectId
from flask import Flask
from flask.testing import FlaskClient
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

BASE = "/api/v1/expense-reports"


def _db() -> MongoClient:
    """Direct database handle (operator-style setup/assertions)."""
    return MongoClient(os.environ["MONGO_URI"])[os.environ["MONGO_DB_NAME"]]


def _decode_pdf_text(data: bytes) -> bytes:
    """Decode reportlab's ASCII85+zlib content streams (text operators)."""
    text = b""
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.DOTALL):
        try:
            text += zlib.decompress(a85decode(match.group(1).strip(), adobe=True))
        except (ValueError, zlib.error):
            continue
    return text


def _pdf_needle(needle: str) -> bytes:
    """A French string as reportlab writes it into PDF text operators:
    cp1252 (WinAnsi) bytes with non-ASCII and specials octal-escaped."""
    out = bytearray()
    for byte in needle.encode("cp1252"):
        if 32 <= byte < 127:
            out.append(byte)
        else:
            out += f"\\{byte:03o}".encode("ascii")
    return bytes(out)


def _category_id(client: FlaskClient, headers: dict[str, str], kind: str = "expense") -> str:
    listing = client.get("/api/v1/categories", query_string={"kind": kind}, headers=headers)
    return next(str(item["id"]) for item in listing.get_json()["items"])


def _seed_transaction(
    client: FlaskClient,
    headers: dict[str, str],
    *,
    amount: str = "45.505",
    kind: str = "expense",
    date: str = "2026-12-03T00:00:00Z",
    note: str | None = "Déjeuner client",
) -> str:
    response = client.post(
        "/api/v1/transactions",
        json={
            "type": kind,
            "amount": amount,
            "date": date,
            "category_id": _category_id(client, headers, kind),
            **({"note": note} if note is not None else {}),
        },
        headers=headers,
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["id"]


def _create_report(
    client: FlaskClient,
    headers: dict[str, str],
    *,
    title: str = "Déplacements Tunis — décembre",
    transaction_ids: list[str],
    period: str | None = None,
) -> str:
    response = client.post(
        BASE,
        json={"title": title, "transaction_ids": transaction_ids, "period": period},
        headers=headers,
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["id"]


@pytest.fixture()
def admin_headers(client: FlaskClient, second_user_headers: dict[str, str]) -> dict[str, str]:
    """A SECOND user promoted to admin (never the report owner)."""
    _db()["users"].update_one({"email": "sofiane@example.tn"}, {"$set": {"role": "admin"}})
    return second_user_headers


class TestCreate:
    def test_requires_authentication(self, client: FlaskClient) -> None:
        assert (
            client.post(BASE, json={"title": "X", "transaction_ids": ["a" * 24]}).status_code == 401
        )

    def test_creates_draft_with_server_computed_total(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers, amount="45.505")
        second = _seed_transaction(client, auth_headers, amount="10.495", note="Taxi")
        response = client.post(
            BASE,
            json={
                "title": "Déplacements Tunis — décembre",
                "period": "2026-12",
                "transaction_ids": [first, second],
            },
            headers=auth_headers,
        )
        assert response.status_code == 201, response.get_json()
        body = response.get_json()
        assert body["status"] == "draft"
        assert body["title"] == "Déplacements Tunis — décembre"
        assert body["period"] == "2026-12"
        assert body["transaction_count"] == 2
        # Server-side total, exact millimes, wire format with 3 decimals.
        assert body["total"] == "56.000"
        assert body["version"] == 1
        assert body["submitted_at"] is None
        assert body["decided_at"] is None

    def test_total_is_stored_as_decimal128(
        self, app: Flask, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers, amount="45.505")
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        document = _db()["expense_reports"].find_one({"_id": ObjectId(report_id)})
        assert document is not None
        assert isinstance(document["total"], Decimal128)
        assert document["total"].to_decimal() == Decimal("45.505")
        assert document["claimed_transaction_ids"] == document["transaction_ids"]

    def test_detail_embeds_the_transactions(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers, amount="45.505")
        detail = client.get(
            f"{BASE}/{_create_report(client, auth_headers, transaction_ids=[first])}",
            headers=auth_headers,
        )
        assert detail.status_code == 200
        lines = detail.get_json()["transactions"]
        assert len(lines) == 1
        assert lines[0]["id"] == first
        assert lines[0]["amount"] == "45.505"
        assert lines[0]["note"] == "Déjeuner client"
        assert lines[0]["category"] == "Alimentation"  # seeded expense category
        assert lines[0]["missing"] is False

    def test_requires_at_least_one_transaction(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        response = client.post(
            BASE, json={"title": "Vide", "transaction_ids": []}, headers=auth_headers
        )
        assert response.status_code == 422

    def test_rejects_an_income_transaction(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        income = _seed_transaction(client, auth_headers, amount="900.000", kind="income")
        response = client.post(
            BASE, json={"title": "X", "transaction_ids": [income]}, headers=auth_headers
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "expense_report_transaction_invalid"

    def test_rejects_a_foreign_transaction_no_existence_leak(
        self, client: FlaskClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
    ) -> None:
        foreign = _seed_transaction(client, second_user_headers)
        unknown = str(ObjectId())
        for transaction_id in (foreign, unknown):
            response = client.post(
                BASE,
                json={"title": "X", "transaction_ids": [transaction_id]},
                headers=auth_headers,
            )
            assert response.status_code == 422
            assert response.get_json()["error"]["code"] == "expense_report_transaction_invalid"
        # Nothing was persisted.
        assert _db()["expense_reports"].count_documents({}) == 0

    def test_rejects_repeated_transaction_ids(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        response = client.post(
            BASE, json={"title": "X", "transaction_ids": [first, first]}, headers=auth_headers
        )
        assert response.status_code == 422

    def test_rejects_blank_title(self, client: FlaskClient, auth_headers: dict[str, str]) -> None:
        first = _seed_transaction(client, auth_headers)
        response = client.post(
            BASE, json={"title": "   ", "transaction_ids": [first]}, headers=auth_headers
        )
        assert response.status_code == 422

    def test_period_is_optional_and_validated(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        assert (
            client.post(
                BASE,
                json={"title": "Sans période", "transaction_ids": [first], "period": None},
                headers=auth_headers,
            ).get_json()["period"]
            is None
        )
        bad = client.post(
            BASE,
            json={"title": "X", "transaction_ids": [first], "period": "2026-13"},
            headers=auth_headers,
        )
        assert bad.status_code == 422

    def test_creation_is_audited(
        self, app: Flask, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        _create_report(client, auth_headers, transaction_ids=[first])
        entries = list(_db()["audit_logs"].find({"action": "expense_report.create"}))
        assert len(entries) == 1
        assert entries[0]["details"]["total"] == "45.505"
        assert entries[0]["details"]["transactions"] == 1
        # No sensitive markers in the audit payload.
        assert "password" not in str(entries[0]["details"]).lower()

    def test_a_transaction_lives_in_one_non_rejected_report_only(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        second = _seed_transaction(client, auth_headers, amount="5.000", note="Métro")
        _create_report(client, auth_headers, transaction_ids=[first], title="Première note")
        conflict = client.post(
            BASE,
            json={"title": "Deuxième note", "transaction_ids": [second, first]},
            headers=auth_headers,
        )
        assert conflict.status_code == 409
        body = conflict.get_json()["error"]
        assert body["code"] == "expense_report_transaction_in_use"
        assert body["details"]["transaction_id"] == first

    def test_the_unique_index_itself_refuses_a_second_claim(
        self, app: Flask, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        """Bypassing the service pre-check, the DATABASE still refuses:
        two non-rejected documents can never claim one transaction."""
        first = _seed_transaction(client, auth_headers)
        transaction_id = ObjectId(first)
        now = _db()["transactions"].find_one({"_id": transaction_id})["created_at"]
        base = {
            "user_id": ObjectId("64b64f2f9e3f1a2b3c4d5e6f"),
            "title": "A",
            "transaction_ids": [transaction_id],
            "claimed_transaction_ids": [transaction_id],
            "status": "draft",
            "total": Decimal128("1.000"),
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        collection = _db()["expense_reports"]
        collection.insert_one(dict(base))
        with pytest.raises(DuplicateKeyError):
            collection.insert_one({**base, "title": "B"})


class TestList:
    def test_requires_authentication(self, client: FlaskClient) -> None:
        assert client.get(BASE).status_code == 401

    def test_paginates_and_filters_by_status(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        second = _seed_transaction(client, auth_headers, amount="5.000", note="Métro")
        one = _create_report(client, auth_headers, transaction_ids=[first], title="Une")
        _create_report(client, auth_headers, transaction_ids=[second], title="Deux")
        assert client.post(f"{BASE}/{one}/submit", headers=auth_headers).status_code == 200

        page = client.get(BASE, query_string={"page": 1, "page_size": 2}, headers=auth_headers)
        assert page.status_code == 200
        body = page.get_json()
        assert body["total"] == 2
        assert body["page"] == 1
        assert body["page_size"] == 2
        assert body["total_pages"] == 1
        # Newest first.
        assert [item["title"] for item in body["items"]] == ["Deux", "Une"]

        # One report per page: page 2 holds the oldest one.
        second_page = client.get(
            BASE, query_string={"page": 2, "page_size": 1}, headers=auth_headers
        )
        assert [item["title"] for item in second_page.get_json()["items"]] == ["Une"]

        drafts = client.get(BASE, query_string={"status": "draft"}, headers=auth_headers)
        assert drafts.get_json()["total"] == 1
        assert [item["title"] for item in drafts.get_json()["items"]] == ["Deux"]

        submitted = client.get(BASE, query_string={"status": "submitted"}, headers=auth_headers)
        assert submitted.get_json()["total"] == 1
        assert [item["title"] for item in submitted.get_json()["items"]] == ["Une"]

    def test_lists_only_own_reports(
        self, client: FlaskClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        second = _seed_transaction(client, second_user_headers)
        mine = _create_report(client, auth_headers, transaction_ids=[first], title="Mienne")
        _create_report(client, second_user_headers, transaction_ids=[second], title="Autre")
        listing = client.get(BASE, headers=auth_headers).get_json()
        assert listing["total"] == 1
        assert listing["items"][0]["id"] == mine

    def test_bad_status_filter_is_422(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        assert (
            client.get(BASE, query_string={"status": "archived"}, headers=auth_headers).status_code
            == 422
        )


class TestGet:
    def test_foreign_report_is_404(
        self, client: FlaskClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
    ) -> None:
        second = _seed_transaction(client, second_user_headers)
        foreign = _create_report(client, second_user_headers, transaction_ids=[second])
        assert client.get(f"{BASE}/{foreign}", headers=auth_headers).status_code == 404

    def test_unknown_and_malformed_ids(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        assert client.get(f"{BASE}/{ObjectId()!s}", headers=auth_headers).status_code == 404
        assert client.get(f"{BASE}/pas-un-id", headers=auth_headers).status_code == 422
        assert (
            client.get(f"{BASE}/pas-un-id", headers=auth_headers).get_json()["error"]["code"]
            == "invalid_id"
        )


class TestUpdate:
    def test_updates_title_and_recomputes_total(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers, amount="45.505")
        second = _seed_transaction(client, auth_headers, amount="5.000", note="Métro")
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        response = client.patch(
            f"{BASE}/{report_id}",
            json={"title": "Note révisée", "transaction_ids": [second]},
            headers=auth_headers,
        )
        assert response.status_code == 200, response.get_json()
        body = response.get_json()
        assert body["title"] == "Note révisée"
        assert body["total"] == "5.000"
        assert body["transaction_count"] == 1
        assert body["version"] == 2

    def test_clearing_the_period_with_null(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first], period="2026-12")
        response = client.patch(f"{BASE}/{report_id}", json={"period": None}, headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json()["period"] is None

    def test_empty_body_is_422(self, client: FlaskClient, auth_headers: dict[str, str]) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.patch(f"{BASE}/{report_id}", json={}, headers=auth_headers).status_code == 422

    def test_submitted_and_approved_reports_are_immutable(
        self, client: FlaskClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.post(f"{BASE}/{report_id}/submit", headers=auth_headers).status_code == 200
        locked = client.patch(
            f"{BASE}/{report_id}", json={"title": "Interdit"}, headers=auth_headers
        )
        assert locked.status_code == 409
        assert locked.get_json()["error"]["code"] == "expense_report_not_draft"

        assert client.post(f"{BASE}/{report_id}/approve", headers=admin_headers).status_code == 200
        decided = client.patch(
            f"{BASE}/{report_id}", json={"title": "Interdit"}, headers=auth_headers
        )
        assert decided.status_code == 409

    def test_editing_a_rejected_report_reopens_it_as_draft(
        self, client: FlaskClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.post(f"{BASE}/{report_id}/submit", headers=auth_headers).status_code == 200
        rejected = client.post(
            f"{BASE}/{report_id}/reject",
            json={"reason": "Justificatif manquant"},
            headers=admin_headers,
        )
        assert rejected.status_code == 200

        reopened = client.patch(
            f"{BASE}/{report_id}", json={"title": "Note corrigée"}, headers=auth_headers
        )
        assert reopened.status_code == 200, reopened.get_json()
        body = reopened.get_json()
        assert body["status"] == "draft"
        assert body["title"] == "Note corrigée"
        assert body["rejection_reason"] is None
        assert body["decided_at"] is None
        assert body["decided_by"] is None
        # Reopened drafts re-claim their transactions (the rejector freed them).
        document = _db()["expense_reports"].find_one({"_id": ObjectId(report_id)})
        assert document["claimed_transaction_ids"] == document["transaction_ids"]

    def test_reopening_refuses_a_transaction_claimed_elsewhere(
        self, client: FlaskClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.post(f"{BASE}/{report_id}/submit", headers=auth_headers).status_code == 200
        assert client.post(f"{BASE}/{report_id}/reject", headers=admin_headers).status_code == 200
        # While rejected, the transaction is free: another report takes it.
        _create_report(client, auth_headers, transaction_ids=[first], title="Nouvelle note")
        conflict = client.patch(
            f"{BASE}/{report_id}", json={"title": "Réouverture"}, headers=auth_headers
        )
        assert conflict.status_code == 409
        assert conflict.get_json()["error"]["code"] == "expense_report_transaction_in_use"

    def test_reopening_refuses_a_transaction_deleted_while_rejected(
        self, client: FlaskClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.post(f"{BASE}/{report_id}/submit", headers=auth_headers).status_code == 200
        assert client.post(f"{BASE}/{report_id}/reject", headers=admin_headers).status_code == 200
        # Claims were released: the transaction can now be deleted.
        assert (
            client.delete(f"/api/v1/transactions/{first}", headers=auth_headers).status_code == 204
        )
        stale = client.patch(
            f"{BASE}/{report_id}", json={"title": "Réouverture"}, headers=auth_headers
        )
        assert stale.status_code == 422
        assert stale.get_json()["error"]["code"] == "expense_report_transaction_invalid"
        # Replacing the list in the same request heals the report.
        second = _seed_transaction(client, auth_headers, amount="12.000", note="Bus")
        healed = client.patch(
            f"{BASE}/{report_id}",
            json={"title": "Réouverture", "transaction_ids": [second]},
            headers=auth_headers,
        )
        assert healed.status_code == 200
        assert healed.get_json()["total"] == "12.000"

    def test_swapping_in_a_claimed_transaction_is_409(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        second = _seed_transaction(client, auth_headers, amount="5.000", note="Métro")
        report_one = _create_report(client, auth_headers, transaction_ids=[second], title="Une")
        report_two = _create_report(client, auth_headers, transaction_ids=[first], title="Deux")
        conflict = client.patch(
            f"{BASE}/{report_two}", json={"transaction_ids": [second]}, headers=auth_headers
        )
        assert conflict.status_code == 409
        assert conflict.get_json()["error"]["code"] == "expense_report_transaction_in_use"
        assert conflict.get_json()["error"]["details"]["report_id"] == report_one

    def test_update_is_audited(self, client: FlaskClient, auth_headers: dict[str, str]) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        client.patch(f"{BASE}/{report_id}", json={"title": "Audité"}, headers=auth_headers)
        entries = list(_db()["audit_logs"].find({"action": "expense_report.update"}))
        assert len(entries) == 1
        assert entries[0]["details"]["status"] == "draft"

    def test_foreign_update_is_404(
        self, client: FlaskClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
    ) -> None:
        second = _seed_transaction(client, second_user_headers)
        foreign = _create_report(client, second_user_headers, transaction_ids=[second])
        response = client.patch(f"{BASE}/{foreign}", json={"title": "Vol"}, headers=auth_headers)
        assert response.status_code == 404


class TestDelete:
    def test_deletes_a_draft_and_releases_its_claims(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.delete(f"{BASE}/{report_id}", headers=auth_headers).status_code == 204
        assert client.get(f"{BASE}/{report_id}", headers=auth_headers).status_code == 404
        # The transaction is immediately reusable in another report.
        _create_report(client, auth_headers, transaction_ids=[first], title="Réutilisation")

    def test_non_draft_reports_cannot_be_deleted(
        self, client: FlaskClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.post(f"{BASE}/{report_id}/submit", headers=auth_headers).status_code == 200
        assert client.delete(f"{BASE}/{report_id}", headers=auth_headers).status_code == 409
        assert client.post(f"{BASE}/{report_id}/reject", headers=admin_headers).status_code == 200
        # A rejected report must be reopened (edited) before deletion.
        assert client.delete(f"{BASE}/{report_id}", headers=auth_headers).status_code == 409
        assert (
            client.delete(f"{BASE}/{report_id}", headers=auth_headers).get_json()["error"]["code"]
            == "expense_report_not_draft"
        )

    def test_foreign_delete_is_404(
        self, client: FlaskClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
    ) -> None:
        second = _seed_transaction(client, second_user_headers)
        foreign = _create_report(client, second_user_headers, transaction_ids=[second])
        assert client.delete(f"{BASE}/{foreign}", headers=auth_headers).status_code == 404

    def test_deletion_is_audited(self, client: FlaskClient, auth_headers: dict[str, str]) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        client.delete(f"{BASE}/{report_id}", headers=auth_headers)
        assert _db()["audit_logs"].count_documents({"action": "expense_report.delete"}) == 1


class TestSubmit:
    def test_moves_draft_to_submitted(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        response = client.post(f"{BASE}/{report_id}/submit", headers=auth_headers)
        assert response.status_code == 200, response.get_json()
        body = response.get_json()
        assert body["status"] == "submitted"
        assert body["submitted_at"] is not None
        assert _db()["audit_logs"].count_documents({"action": "expense_report.submit"}) == 1

    def test_recomputes_the_total_at_submission(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers, amount="45.505")
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        # The transaction's amount changes after the draft was created.
        edited = client.patch(
            f"/api/v1/transactions/{first}", json={"amount": "50.000"}, headers=auth_headers
        )
        assert edited.status_code == 200
        submitted = client.post(f"{BASE}/{report_id}/submit", headers=auth_headers)
        assert submitted.get_json()["total"] == "50.000"

    def test_a_missing_transaction_blocks_submission(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        # Bypass the API guard (deletion is refused while claimed): an
        # operator-style direct removal, then submit must revalidate.
        _db()["transactions"].delete_one({"_id": ObjectId(first)})
        response = client.post(f"{BASE}/{report_id}/submit", headers=auth_headers)
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "expense_report_transaction_invalid"

    def test_illegal_transitions_are_409(
        self, client: FlaskClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.post(f"{BASE}/{report_id}/submit", headers=auth_headers).status_code == 200
        # submitted -> submitted
        again = client.post(f"{BASE}/{report_id}/submit", headers=auth_headers)
        assert again.status_code == 409
        assert again.get_json()["error"]["code"] == "expense_report_invalid_transition"
        assert client.post(f"{BASE}/{report_id}/approve", headers=admin_headers).status_code == 200
        # approved -> submitted
        resubmit = client.post(f"{BASE}/{report_id}/submit", headers=auth_headers)
        assert resubmit.status_code == 409

    def test_foreign_submit_is_404(
        self, client: FlaskClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
    ) -> None:
        second = _seed_transaction(client, second_user_headers)
        foreign = _create_report(client, second_user_headers, transaction_ids=[second])
        assert client.post(f"{BASE}/{foreign}/submit", headers=auth_headers).status_code == 404


class TestApproveReject:
    def test_regular_users_cannot_decide(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        for action in ("approve", "reject"):
            response = client.post(f"{BASE}/{report_id}/{action}", headers=auth_headers)
            assert response.status_code == 403
            assert response.get_json()["error"]["code"] == "forbidden"

    def test_admin_approves_a_submitted_report(
        self, client: FlaskClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers, amount="45.505")
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.post(f"{BASE}/{report_id}/submit", headers=auth_headers).status_code == 200
        response = client.post(f"{BASE}/{report_id}/approve", headers=admin_headers)
        assert response.status_code == 200, response.get_json()
        body = response.get_json()
        assert body["status"] == "approved"
        assert body["decided_at"] is not None
        # decided_by is the ADMIN (the second user), never the owner.
        assert (
            body["decided_by"]
            != client.get("/api/v1/auth/me", headers=auth_headers).get_json()["id"]
        )
        # Approved reports keep claiming their transactions.
        document = _db()["expense_reports"].find_one({"_id": ObjectId(report_id)})
        assert document["claimed_transaction_ids"] == document["transaction_ids"]
        assert _db()["audit_logs"].count_documents({"action": "expense_report.approve"}) == 1

    def test_admin_rejects_with_a_reason_and_releases_the_claims(
        self, client: FlaskClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.post(f"{BASE}/{report_id}/submit", headers=auth_headers).status_code == 200
        response = client.post(
            f"{BASE}/{report_id}/reject",
            json={"reason": "Justificatif manquant"},
            headers=admin_headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["status"] == "rejected"
        assert body["rejection_reason"] == "Justificatif manquant"
        document = _db()["expense_reports"].find_one({"_id": ObjectId(report_id)})
        assert "claimed_transaction_ids" not in document
        # The freed transaction is immediately reusable in a new report.
        _create_report(client, auth_headers, transaction_ids=[first], title="Après rejet")
        assert _db()["audit_logs"].count_documents({"action": "expense_report.reject"}) == 1

    def test_an_admin_never_decides_their_own_report(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.post(f"{BASE}/{report_id}/submit", headers=auth_headers).status_code == 200
        # The OWNER is promoted to admin — approving still must fail.
        _db()["users"].update_one({"email": "claire@example.tn"}, {"$set": {"role": "admin"}})
        for action in ("approve", "reject"):
            response = client.post(f"{BASE}/{report_id}/{action}", headers=auth_headers)
            assert response.status_code == 403
            assert response.get_json()["error"]["code"] == "expense_report_self_decision"
        # …and the report is untouched.
        assert (
            client.get(f"{BASE}/{report_id}", headers=auth_headers).get_json()["status"]
            == "submitted"
        )

    def test_deciding_a_draft_is_409(
        self, client: FlaskClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        for action in ("approve", "reject"):
            response = client.post(f"{BASE}/{report_id}/{action}", headers=admin_headers)
            assert response.status_code == 409
            assert response.get_json()["error"]["code"] == "expense_report_invalid_transition"

    def test_deciding_twice_is_409(
        self, client: FlaskClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.post(f"{BASE}/{report_id}/submit", headers=auth_headers).status_code == 200
        assert client.post(f"{BASE}/{report_id}/approve", headers=admin_headers).status_code == 200
        second = client.post(f"{BASE}/{report_id}/reject", headers=admin_headers)
        assert second.status_code == 409

    def test_unknown_report_is_404_for_an_admin(
        self, client: FlaskClient, admin_headers: dict[str, str]
    ) -> None:
        assert (
            client.post(f"{BASE}/{ObjectId()!s}/approve", headers=admin_headers).status_code == 404
        )

    def test_reject_without_a_body_stores_no_reason(
        self, client: FlaskClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.post(f"{BASE}/{report_id}/submit", headers=auth_headers).status_code == 200
        rejected = client.post(f"{BASE}/{report_id}/reject", headers=admin_headers)
        assert rejected.status_code == 200
        assert rejected.get_json()["rejection_reason"] is None


class TestTransactionDeletionGuard:
    def test_a_claimed_transaction_cannot_be_deleted(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        response = client.delete(f"/api/v1/transactions/{first}", headers=auth_headers)
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "transaction_in_expense_report"
        assert response.get_json()["error"]["details"]["report_id"] == report_id
        # The transaction is still there.
        assert client.get(f"/api/v1/transactions/{first}", headers=auth_headers).status_code == 200

    def test_after_report_deletion_the_transaction_is_deletable(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.delete(f"{BASE}/{report_id}", headers=auth_headers).status_code == 204
        assert (
            client.delete(f"/api/v1/transactions/{first}", headers=auth_headers).status_code == 204
        )

    def test_an_unrelated_transaction_still_deletes(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        other = _seed_transaction(client, auth_headers, amount="7.250", note="Café")
        _create_report(client, auth_headers, transaction_ids=[first])
        assert (
            client.delete(f"/api/v1/transactions/{other}", headers=auth_headers).status_code == 204
        )

    def test_import_rollback_is_blocked_while_a_report_claims_a_transaction(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        import io

        # One CSV row -> one expense transaction through the import path.
        csv = (
            "date,type,amount,category,note\n"
            "2026-12-03,expense,45.500,Alimentation,Déjeuner importé\n"
        )
        upload = client.post(
            "/api/v1/imports",
            data={"file": (io.BytesIO(csv.encode()), "dejeuner.csv")},
            headers=auth_headers,
            content_type="multipart/form-data",
        )
        assert upload.status_code == 201, upload.get_json()
        import_id = upload.get_json()["id"]
        listing = client.get("/api/v1/transactions", headers=auth_headers).get_json()
        assert listing["total"] == 1
        transaction_id = listing["items"][0]["id"]

        _create_report(client, auth_headers, transaction_ids=[transaction_id])
        rollback = client.post(f"/api/v1/imports/{import_id}/rollback", headers=auth_headers)
        assert rollback.status_code == 409
        assert rollback.get_json()["error"]["code"] == "transaction_in_expense_report"

        # After the report is gone the same rollback succeeds.
        reports = client.get(BASE, headers=auth_headers).get_json()
        report_id = reports["items"][0]["id"]
        assert client.delete(f"{BASE}/{report_id}", headers=auth_headers).status_code == 204
        retry = client.post(f"/api/v1/imports/{import_id}/rollback", headers=auth_headers)
        assert retry.status_code == 200


class TestPdf:
    def test_requires_authentication(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        assert client.get(f"{BASE}/{ObjectId()!s}/pdf").status_code == 401

    def test_foreign_pdf_is_404(
        self, client: FlaskClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
    ) -> None:
        second = _seed_transaction(client, second_user_headers)
        foreign = _create_report(client, second_user_headers, transaction_ids=[second])
        assert client.get(f"{BASE}/{foreign}/pdf", headers=auth_headers).status_code == 404

    def test_pdf_is_a_real_french_pdf(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers, amount="45.505")
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        response = client.get(f"{BASE}/{report_id}/pdf", headers=auth_headers)
        assert response.status_code == 200
        assert response.mimetype == "application/pdf"
        assert response.data[:5] == b"%PDF-"
        assert len(response.data) > 1000
        assert response.headers["Content-Disposition"] == (
            f'attachment; filename="note-de-frais-{report_id}.pdf"'
        )
        assert response.headers["Cache-Control"] == "private, no-store"

        # reportlab wraps content streams in ASCII85 + zlib: decode and read
        # the text-showing operators (same technique as the accounting PDFs).
        # reportlab writes non-ASCII cp1252 bytes octal-escaped.
        text = _decode_pdf_text(response.data)
        assert _pdf_needle("Note de frais") in text
        assert _pdf_needle("Déplacements Tunis") in text  # the title
        assert _pdf_needle("Déjeuner client") in text  # the transaction note
        assert _pdf_needle("Libellé") in text  # French table header
        assert b"45,505" in text  # French-formatted amount
        assert b"Total" in text

    def test_pdf_of_a_rejected_report_shows_the_decision(
        self, client: FlaskClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        assert client.post(f"{BASE}/{report_id}/submit", headers=auth_headers).status_code == 200
        assert (
            client.post(
                f"{BASE}/{report_id}/reject",
                json={"reason": "Justificatif manquant"},
                headers=admin_headers,
            ).status_code
            == 200
        )
        response = client.get(f"{BASE}/{report_id}/pdf", headers=auth_headers)
        assert response.status_code == 200
        text = _decode_pdf_text(response.data)
        assert _pdf_needle("Rejetée") in text  # French status
        assert _pdf_needle("Justificatif") in text and _pdf_needle("manquant") in text

    def test_pdf_is_audited(self, client: FlaskClient, auth_headers: dict[str, str]) -> None:
        first = _seed_transaction(client, auth_headers)
        report_id = _create_report(client, auth_headers, transaction_ids=[first])
        client.get(f"{BASE}/{report_id}/pdf", headers=auth_headers)
        entries = list(_db()["audit_logs"].find({"action": "expense_report.export"}))
        assert len(entries) == 1
        assert entries[0]["details"]["format"] == "pdf"

    def test_malformed_id_is_422(self, client: FlaskClient, auth_headers: dict[str, str]) -> None:
        assert client.get(f"{BASE}/pas-un-id/pdf", headers=auth_headers).status_code == 422


class TestAccountExportAndCascade:
    """Phase 7 wiring of the Phase 2 lifecycle: the new collection joins the
    account export and the deletion cascade (test_users.py asserts the full
    collection list)."""

    def test_export_contains_the_expense_reports_section(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        first = _seed_transaction(client, auth_headers, amount="45.505")
        report_id = _create_report(client, auth_headers, transaction_ids=[first], period="2026-12")
        body = client.get("/api/v1/users/me/export", headers=auth_headers).get_json()
        assert body["counts"]["expense_reports"] == 1
        exported = body["expense_reports"][0]
        assert exported["_id"] == report_id
        assert exported["title"] == "Déplacements Tunis — décembre"
        assert exported["status"] == "draft"
        # Decimal128 total serialized with exactly 3 decimals.
        assert exported["total"] == "45.505"
        assert exported["period"] == "2026-12"
        # ids are strings, not ObjectId blobs.
        assert isinstance(exported["transaction_ids"][0], str)

    def test_export_never_contains_another_users_reports(
        self, client: FlaskClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
    ) -> None:
        second = _seed_transaction(client, second_user_headers)
        _create_report(client, second_user_headers, transaction_ids=[second])
        body = client.get("/api/v1/users/me/export", headers=auth_headers).get_json()
        assert body["counts"]["expense_reports"] == 0

    def test_deletion_cascade_removes_the_reports(
        self, client: FlaskClient, auth_headers: dict[str, str], registered: dict[str, object]
    ) -> None:
        first = _seed_transaction(client, auth_headers)
        _create_report(client, auth_headers, transaction_ids=[first])
        response = client.post(
            "/api/v1/users/me/delete",
            json={"current_password": "MonMotDePasse123"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.get_json()["counts"]["expense_reports"] == 1
        assert _db()["expense_reports"].count_documents({}) == 0
