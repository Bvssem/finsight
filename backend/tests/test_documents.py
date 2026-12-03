"""Documents API tests: GridFS upload/download/delete, sniffing, IDOR, audit."""

from __future__ import annotations

import base64
import io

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
