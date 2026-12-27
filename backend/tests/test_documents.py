"""Documents API tests: GridFS upload/download/delete, sniffing, IDOR, audit."""

from __future__ import annotations

import base64
import io

from flask import Flask
from flask.testing import FlaskClient

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"


def _upload(
    client: FlaskClient,
    headers: dict[str, str],
    data: bytes,
    filename: str = "recu.png",
    transaction_id: str | None = None,
):
    form = {"file": (io.BytesIO(data), filename)}
    if transaction_id:
        form["transaction_id"] = transaction_id
    return client.post(
        "/api/v1/documents", data=form, headers=headers, content_type="multipart/form-data"
    )


def _create_transaction(client: FlaskClient, headers: dict[str, str]) -> str:
    response = client.post(
        "/api/v1/transactions",
        json={"type": "expense", "amount": "25.000", "date": "2026-11-03T10:00:00Z"},
        headers=headers,
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["id"]


class TestUpload:
    def test_upload_png(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _upload(client, auth_headers, PNG_BYTES)
        assert response.status_code == 201, response.get_json()
        body = response.get_json()
        assert body["filename"] == "recu.png"
        assert body["content_type"] == "image/png"
        assert body["size"] == len(PNG_BYTES)
        assert len(body["sha256"]) == 64
        assert body["transaction_id"] is None

    def test_upload_jpeg_and_pdf(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert _upload(client, auth_headers, JPEG_BYTES, "photo.jpg").status_code == 201
        assert _upload(client, auth_headers, PDF_BYTES, "facture.pdf").status_code == 201

    def test_renamed_exe_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        # "PNG" name but executable content: the sniff decides.
        response = _upload(client, auth_headers, b"MZ\x90\x00" + b"\x00" * 32, "innocent.png")
        assert response.status_code == 415
        assert response.get_json()["error"]["code"] == "document_invalid_type"

    def test_empty_file(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _upload(client, auth_headers, b"")
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "document_invalid_type"

    def test_too_large_413(self, client: FlaskClient, auth_headers: dict[str, str]):
        client.application.config["DOCUMENT_MAX_FILE_BYTES"] = 16
        response = _upload(client, auth_headers, PNG_BYTES + b"\x00" * 100)
        assert response.status_code == 413
        assert response.get_json()["error"]["code"] == "document_too_large"

    def test_filename_is_sanitized(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = _upload(client, auth_headers, PNG_BYTES, filename="../../etc/passwd.png")
        assert response.status_code == 201
        assert response.get_json()["filename"] == "passwd.png"

    def test_attach_to_transaction(self, client: FlaskClient, auth_headers: dict[str, str]):
        transaction_id = _create_transaction(client, auth_headers)
        response = _upload(client, auth_headers, PNG_BYTES, transaction_id=transaction_id)
        assert response.status_code == 201
        assert response.get_json()["transaction_id"] == transaction_id

    def test_attach_to_unknown_transaction_404(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        response = _upload(
            client, auth_headers, PNG_BYTES, transaction_id="64b64f2f9e3f1a2b3c4d5e6f"
        )
        assert response.status_code == 404

    def test_base64_json_variant(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.post(
            "/api/v1/documents",
            json={
                "filename": "recu-app.png",
                "content_base64": base64.b64encode(PNG_BYTES).decode("ascii"),
            },
            headers=auth_headers,
        )
        assert response.status_code == 201, response.get_json()
        assert response.get_json()["content_type"] == "image/png"

    def test_bad_base64_400(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.post(
            "/api/v1/documents",
            json={"filename": "x.png", "content_base64": "!!not base64!!"},
            headers=auth_headers,
        )
        assert response.status_code == 400


class TestReadAndDelete:
    def test_list_get_content_delete(self, client: FlaskClient, auth_headers: dict[str, str]):
        created = _upload(client, auth_headers, PNG_BYTES, "recu.png").get_json()
        document_id = created["id"]

        listing = client.get("/api/v1/documents", headers=auth_headers).get_json()
        assert listing["items"][0]["id"] == document_id

        detail = client.get(f"/api/v1/documents/{document_id}", headers=auth_headers)
        assert detail.status_code == 200
        assert detail.get_json()["sha256"] == created["sha256"]

        content = client.get(f"/api/v1/documents/{document_id}/content", headers=auth_headers)
        assert content.status_code == 200
        assert content.data == PNG_BYTES
        assert content.mimetype == "image/png"
        assert "inline" in content.headers["Content-Disposition"]

        deleted = client.delete(f"/api/v1/documents/{document_id}", headers=auth_headers)
        assert deleted.status_code == 204
        assert (
            client.get(f"/api/v1/documents/{document_id}", headers=auth_headers).status_code == 404
        )

    def test_filter_by_transaction(self, client: FlaskClient, auth_headers: dict[str, str]):
        transaction_id = _create_transaction(client, auth_headers)
        _upload(client, auth_headers, PNG_BYTES, "attache.png", transaction_id=transaction_id)
        _upload(client, auth_headers, JPEG_BYTES, "libre.jpg")

        filtered = client.get(
            "/api/v1/documents",
            query_string={"transaction_id": transaction_id},
            headers=auth_headers,
        ).get_json()
        assert len(filtered["items"]) == 1
        assert filtered["items"][0]["transaction_id"] == transaction_id

        everything = client.get("/api/v1/documents", headers=auth_headers).get_json()
        assert len(everything["items"]) == 2

    def test_idor_documents_hidden(
        self, client: FlaskClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]

        for method, path in (
            ("GET", f"/api/v1/documents/{document_id}"),
            ("GET", f"/api/v1/documents/{document_id}/content"),
            ("DELETE", f"/api/v1/documents/{document_id}"),
        ):
            response = getattr(client, method.lower())(path, headers=second_user_headers)
            assert response.status_code == 404

        foreign = client.get("/api/v1/documents", headers=second_user_headers).get_json()
        assert foreign["items"] == []

    def test_malformed_id_422(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert client.get("/api/v1/documents/zzz", headers=auth_headers).status_code == 422

    def test_audit_trail(self, client: FlaskClient, auth_headers: dict[str, str]):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]
        client.delete(f"/api/v1/documents/{document_id}", headers=auth_headers)

        from pymongo import MongoClient

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        actions = [entry["action"] for entry in db.audit_logs.find()]
        assert "document.upload" in actions
        assert "document.delete" in actions


def _add_tag(client: FlaskClient, headers: dict[str, str], document_id: str, tag: str):
    return client.post(f"/api/v1/documents/{document_id}/tags", json={"tag": tag}, headers=headers)


class TestTags:
    """Task 11: add/remove tags, validation, limits, IDOR, audit."""

    def test_add_and_remove(self, client: FlaskClient, auth_headers: dict[str, str]):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]

        added = _add_tag(client, auth_headers, document_id, "Facture")
        assert added.status_code == 200, added.get_json()
        assert added.get_json()["tags"] == ["Facture"]

        assert _add_tag(client, auth_headers, document_id, "impots-2026").get_json()["tags"] == [
            "Facture",
            "impots-2026",
        ]

        removed = client.delete(
            f"/api/v1/documents/{document_id}/tags/Facture", headers=auth_headers
        )
        assert removed.status_code == 200
        assert removed.get_json()["tags"] == ["impots-2026"]

    def test_add_is_idempotent_across_case_and_accents(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]
        assert _add_tag(client, auth_headers, document_id, "Facture").get_json()["tags"] == [
            "Facture"
        ]
        # Same normalized form: a no-op that returns the unchanged document.
        again = _add_tag(client, auth_headers, document_id, "FACTURÉ")
        assert again.status_code == 200
        assert again.get_json()["tags"] == ["Facture"]

    def test_remove_matches_case_and_accents(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]
        _add_tag(client, auth_headers, document_id, "Impôts")

        removed = client.delete(
            f"/api/v1/documents/{document_id}/tags/impots", headers=auth_headers
        )
        assert removed.status_code == 200
        assert removed.get_json()["tags"] == []

    def test_remove_urlencodes_special_characters(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]
        _add_tag(client, auth_headers, document_id, "2026/Janvier")

        removed = client.delete(
            f"/api/v1/documents/{document_id}/tags/2026%2FJanvier", headers=auth_headers
        )
        assert removed.status_code == 200
        assert removed.get_json()["tags"] == []

    def test_validation_errors(self, client: FlaskClient, auth_headers: dict[str, str]):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]

        blank = client.post(
            f"/api/v1/documents/{document_id}/tags", json={"tag": "   "}, headers=auth_headers
        )
        assert blank.status_code == 422

        too_long = _add_tag(client, auth_headers, document_id, "x" * 41)
        assert too_long.status_code == 422

        missing = client.post(
            f"/api/v1/documents/{document_id}/tags", json={}, headers=auth_headers
        )
        assert missing.status_code == 422

        # A tag made only of combining marks has no searchable text.
        marks = _add_tag(client, auth_headers, document_id, "\u0301")
        assert marks.status_code == 422

    def test_tag_limit_20(self, client: FlaskClient, auth_headers: dict[str, str]):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]
        for index in range(20):
            assert _add_tag(client, auth_headers, document_id, f"tag-{index}").status_code == 200

        limit = _add_tag(client, auth_headers, document_id, "tag-20")
        assert limit.status_code == 422
        assert limit.get_json()["error"]["code"] == "document_tag_limit"

    def test_remove_absent_tag_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]
        response = client.delete(
            f"/api/v1/documents/{document_id}/tags/absent", headers=auth_headers
        )
        assert response.status_code == 404
        assert response.get_json()["error"]["code"] == "document_tag_not_found"

    def test_idor_add_remove_refused(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]

        foreign_add = _add_tag(client, second_user_headers, document_id, "vol")
        assert foreign_add.status_code == 404
        assert foreign_add.get_json()["error"]["code"] == "not_found"

        foreign_remove = client.delete(
            f"/api/v1/documents/{document_id}/tags/vol", headers=second_user_headers
        )
        assert foreign_remove.status_code == 404
        assert foreign_remove.get_json()["error"]["code"] == "not_found"

        # The tags were never applied.
        assert (
            client.get(f"/api/v1/documents/{document_id}", headers=auth_headers).get_json()["tags"]
            == []
        )

    def test_tags_are_audited_without_content(
        self, app: Flask, client: FlaskClient, auth_headers: dict[str, str]
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]
        _add_tag(client, auth_headers, document_id, "Confidentiel")
        client.delete(f"/api/v1/documents/{document_id}/tags/Confidentiel", headers=auth_headers)

        entries = list(
            app.extensions["mongo"]["db"]["audit_logs"].find(
                {"action": {"$in": ["document.tag_add", "document.tag_remove"]}}
            )
        )
        assert len(entries) == 2
        # The audit keeps counts only — the tag text itself is never stored.
        for entry in entries:
            assert entry["details"]["tags_count"] in (1, 0)
            assert "Confidentiel" not in str(entry["details"])


class TestDocumentSearch:
    """Task 11: ``q`` text search over filename AND tags."""

    def test_search_over_filename_case_and_accent_insensitive(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _upload(client, auth_headers, PDF_BYTES, "Facture_Café_2026.pdf")
        _upload(client, auth_headers, JPEG_BYTES, "photo.jpg")

        for query in ("FACTURE", "café"):
            expected = "Facture_Café_2026.pdf"
            body = client.get(
                "/api/v1/documents", query_string={"q": query}, headers=auth_headers
            ).get_json()
            assert [item["filename"] for item in body["items"]] == [expected], query

    def test_search_over_tags(self, client: FlaskClient, auth_headers: dict[str, str]):
        tagged = _upload(client, auth_headers, PNG_BYTES, "recu.png").get_json()["id"]
        _upload(client, auth_headers, JPEG_BYTES, "autre.jpg")
        _add_tag(client, auth_headers, tagged, "Impôts 2026")

        body = client.get(
            "/api/v1/documents", query_string={"q": "IMPOTS"}, headers=auth_headers
        ).get_json()
        assert [item["filename"] for item in body["items"]] == ["recu.png"]

    def test_search_no_match_and_regex_escaping(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        _upload(client, auth_headers, PNG_BYTES, "recu.png")
        empty = client.get(
            "/api/v1/documents", query_string={"q": "zzz"}, headers=auth_headers
        ).get_json()
        assert empty["items"] == []
        assert empty["total"] == 0

        wildcard = client.get(
            "/api/v1/documents", query_string={"q": ".*"}, headers=auth_headers
        ).get_json()
        assert wildcard["total"] == 0

    def test_search_is_user_scoped(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        _upload(client, auth_headers, PNG_BYTES, "secret-recu.png")
        _upload(client, second_user_headers, JPEG_BYTES, "autre.jpg")

        foreign = client.get(
            "/api/v1/documents", query_string={"q": "secret"}, headers=second_user_headers
        ).get_json()
        assert foreign["total"] == 0


class TestDocumentFilters:
    """Task 11: tag / retention / transaction filters and pagination."""

    def _seed_three(self, client: FlaskClient, headers: dict[str, str]) -> dict[str, str]:
        """doc1: [facture, impots], doc2: [facture], doc3 (PDF): no tag."""
        doc1 = _upload(client, headers, PNG_BYTES, "un.png").get_json()["id"]
        doc2 = _upload(client, headers, JPEG_BYTES, "deux.jpg").get_json()["id"]
        doc3 = _upload(client, headers, PDF_BYTES, "trois.pdf").get_json()["id"]
        for tag in ("facture", "impots"):
            assert _add_tag(client, headers, doc1, tag).status_code == 200
        assert _add_tag(client, headers, doc2, "facture").status_code == 200
        return {"doc1": doc1, "doc2": doc2, "doc3": doc3}

    def test_tag_filter_requires_all_tags(self, client: FlaskClient, auth_headers: dict[str, str]):
        ids = self._seed_three(client, auth_headers)

        one = client.get(
            "/api/v1/documents", query_string={"tags": "facture"}, headers=auth_headers
        ).get_json()
        assert {item["id"] for item in one["items"]} == {ids["doc1"], ids["doc2"]}

        both = client.get(
            "/api/v1/documents", query_string={"tags": "facture,impots"}, headers=auth_headers
        ).get_json()
        assert [item["id"] for item in both["items"]] == [ids["doc1"]]

        # Tag filtering is case- and accent-insensitive too.
        accented = client.get(
            "/api/v1/documents", query_string={"tags": "Impôts"}, headers=auth_headers
        ).get_json()
        assert [item["id"] for item in accented["items"]] == [ids["doc1"]]

    def test_retention_filter(self, client: FlaskClient, auth_headers: dict[str, str]):
        ids = self._seed_three(client, auth_headers)
        assert (
            client.patch(
                f"/api/v1/documents/{ids['doc2']}", json={"retention": True}, headers=auth_headers
            ).status_code
            == 200
        )

        flagged = client.get(
            "/api/v1/documents", query_string={"retention": "true"}, headers=auth_headers
        ).get_json()
        assert [item["id"] for item in flagged["items"]] == [ids["doc2"]]

        unflagged = client.get(
            "/api/v1/documents", query_string={"retention": "false"}, headers=auth_headers
        ).get_json()
        assert {item["id"] for item in unflagged["items"]} == {ids["doc1"], ids["doc3"]}

    def test_combined_filters_and_search(self, client: FlaskClient, auth_headers: dict[str, str]):
        ids = self._seed_three(client, auth_headers)
        assert (
            client.patch(
                f"/api/v1/documents/{ids['doc1']}", json={"retention": True}, headers=auth_headers
            ).status_code
            == 200
        )

        body = client.get(
            "/api/v1/documents",
            query_string={"q": "impots", "tags": "facture", "retention": "true"},
            headers=auth_headers,
        ).get_json()
        assert [item["id"] for item in body["items"]] == [ids["doc1"]]

        contradictory = client.get(
            "/api/v1/documents",
            query_string={"q": "impots", "retention": "false"},
            headers=auth_headers,
        ).get_json()
        assert contradictory["total"] == 0

    def test_transaction_id_still_filters(self, client: FlaskClient, auth_headers: dict[str, str]):
        transaction_id = _create_transaction(client, auth_headers)
        _upload(client, auth_headers, PNG_BYTES, "attache.png", transaction_id=transaction_id)
        _upload(client, auth_headers, JPEG_BYTES, "libre.jpg")

        body = client.get(
            "/api/v1/documents",
            query_string={"transaction_id": transaction_id},
            headers=auth_headers,
        ).get_json()
        assert [item["filename"] for item in body["items"]] == ["attache.png"]

    def test_pagination_metadata(self, client: FlaskClient, auth_headers: dict[str, str]):
        files = {"a.png": PNG_BYTES, "b.jpg": JPEG_BYTES, "c.pdf": PDF_BYTES}
        for name, data in files.items():
            _upload(client, auth_headers, data, name)

        page1 = client.get(
            "/api/v1/documents", query_string={"page_size": 2}, headers=auth_headers
        ).get_json()
        assert len(page1["items"]) == 2
        assert page1["total"] == 3
        assert page1["total_pages"] == 2
        assert page1["page"] == 1

        page2 = client.get(
            "/api/v1/documents", query_string={"page_size": 2, "page": 2}, headers=auth_headers
        ).get_json()
        assert len(page2["items"]) == 1

        # Newest first: page 2 carries the oldest upload.
        assert page2["items"][0]["filename"] == "a.png"

    def test_bad_query_rejected(self, client: FlaskClient, auth_headers: dict[str, str]):
        assert (
            client.get(
                "/api/v1/documents", query_string={"page": 0}, headers=auth_headers
            ).status_code
            == 422
        )
        assert (
            client.get(
                "/api/v1/documents",
                query_string={"retention": "peut-etre"},
                headers=auth_headers,
            ).status_code
            == 422
        )


class TestRetention:
    """Task 11: the retention flag endpoint."""

    def test_set_and_clear(self, client: FlaskClient, auth_headers: dict[str, str]):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]

        flagged = client.patch(
            f"/api/v1/documents/{document_id}", json={"retention": True}, headers=auth_headers
        )
        assert flagged.status_code == 200
        assert flagged.get_json()["retention"] is True

        # Setting the current value is a no-op that still returns 200.
        assert (
            client.patch(
                f"/api/v1/documents/{document_id}",
                json={"retention": True},
                headers=auth_headers,
            ).get_json()["retention"]
            is True
        )

        cleared = client.patch(
            f"/api/v1/documents/{document_id}", json={"retention": False}, headers=auth_headers
        )
        assert cleared.get_json()["retention"] is False

    def test_validation(self, client: FlaskClient, auth_headers: dict[str, str]):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]

        null_value = client.patch(
            f"/api/v1/documents/{document_id}", json={"retention": None}, headers=auth_headers
        )
        assert null_value.status_code == 422

        empty = client.patch(f"/api/v1/documents/{document_id}", json={}, headers=auth_headers)
        assert empty.status_code == 422

        assert (
            client.patch(
                "/api/v1/documents/64b64f2f9e3f1a2b3c4d5e6f",
                json={"retention": True},
                headers=auth_headers,
            ).status_code
            == 404
        )
        assert (
            client.patch(
                "/api/v1/documents/zzz", json={"retention": True}, headers=auth_headers
            ).status_code
            == 422
        )

    def test_idor_refused(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]
        response = client.patch(
            f"/api/v1/documents/{document_id}",
            json={"retention": True},
            headers=second_user_headers,
        )
        assert response.status_code == 404
        assert (
            client.get(f"/api/v1/documents/{document_id}", headers=auth_headers).get_json()[
                "retention"
            ]
            is False
        )

    def test_retention_is_audited(
        self, app: Flask, client: FlaskClient, auth_headers: dict[str, str]
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES).get_json()["id"]
        client.patch(
            f"/api/v1/documents/{document_id}", json={"retention": True}, headers=auth_headers
        )
        entries = list(
            app.extensions["mongo"]["db"]["audit_logs"].find(
                {"action": "document.retention_update"}
            )
        )
        assert len(entries) == 1
        assert entries[0]["details"]["retention"] is True


class TestExportAndBackfill:
    """Task 11: tags/retention ride along in the account export; the one-shot
    backfill script repairs rows written before the search fields existed."""

    def test_export_contains_tags_and_retention(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        document_id = _upload(client, auth_headers, PDF_BYTES, "facture.pdf").get_json()["id"]
        _add_tag(client, auth_headers, document_id, "impots")
        client.patch(
            f"/api/v1/documents/{document_id}", json={"retention": True}, headers=auth_headers
        )

        exported = client.get("/api/v1/users/me/export", headers=auth_headers).get_json()
        assert exported["counts"]["documents"] == 1
        metadata = exported["documents"][0]["metadata"]
        assert metadata["tags"] == ["impots"]
        assert metadata["retention"] is True
        assert metadata["filename_norm"] == "facture.pdf"

    def test_backfill_script_repairs_legacy_rows(
        self, app: Flask, client: FlaskClient, auth_headers: dict[str, str]
    ):
        import os
        import subprocess
        import sys
        from pathlib import Path

        # 1. Create one transaction (with a note) and one document through the API…
        transaction = client.post(
            "/api/v1/transactions",
            json={
                "type": "expense",
                "amount": "12.000",
                "note": "Note historique à café",
                "date": "2026-11-03T10:00:00Z",
            },
            headers=auth_headers,
        )
        assert transaction.status_code == 201, transaction.get_json()
        _upload(client, auth_headers, PDF_BYTES, "Facture_Legacy.pdf")

        # 2. …then strip the search fields to simulate pre-Task-11 rows.
        with app.app_context():
            db = app.extensions["mongo"]["db"]
            db.transactions.update_many({}, {"$unset": {"note_norm": ""}})
            db["fs.files"].update_many(
                {},
                {
                    "$unset": {
                        "metadata.filename_norm": "",
                        "metadata.tags": "",
                        "metadata.tags_norm": "",
                        "metadata.retention": "",
                    }
                },
            )

        # Before the backfill, the searches miss the legacy rows.
        assert (
            client.get(
                "/api/v1/transactions", query_string={"q": "historique"}, headers=auth_headers
            ).get_json()["total"]
            == 0
        )
        assert (
            client.get(
                "/api/v1/documents", query_string={"q": "legacy"}, headers=auth_headers
            ).get_json()["total"]
            == 0
        )

        # 3. Run the script against the test database.
        script = Path(__file__).resolve().parent.parent / "scripts" / "backfill_search_fields.py"
        env = {
            **os.environ,
            "MONGO_URI": os.environ["MONGO_URI"],
            "MONGO_DB_NAME": os.environ["MONGO_DB_NAME"],
        }
        completed = subprocess.run(
            [sys.executable, str(script)],
            capture_output=True,
            text=True,
            env=env,
            check=True,
        )
        assert "1 transaction(s)" in completed.stdout
        assert "1 document(s)" in completed.stdout

        # 4. The searches now cover the repaired rows.
        assert (
            client.get(
                "/api/v1/transactions", query_string={"q": "HISTORIQUE à"}, headers=auth_headers
            ).get_json()["total"]
            == 1
        )
        assert (
            client.get(
                "/api/v1/documents", query_string={"q": "facture_legacy"}, headers=auth_headers
            ).get_json()["total"]
            == 1
        )

        # 5. Idempotent: rerunning changes nothing.
        rerun = subprocess.run(
            [sys.executable, str(script)],
            capture_output=True,
            text=True,
            env=env,
            check=True,
        )
        assert "0 transaction(s)" in rerun.stdout
        assert "0 document(s)" in rerun.stdout
