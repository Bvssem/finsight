"""Receipts API tests: OCR scan, parsed fields, matching, attach, IDOR, audit.

The OCR engine is monkeypatched (Tesseract never runs in CI): tests stub
``OcrEngine.available`` / ``OcrEngine.extract_text`` and feed canned French
receipt text through the real parser, service and API layers.
"""

from __future__ import annotations

import io
from unittest.mock import patch

import pytest
from flask.testing import FlaskClient

from app.services.ocr_engine import OcrDecodeError, OcrEngine

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"

#: A typical Tunisian grocery receipt as Tesseract would read it.
RECEIPT_TEXT = "\n".join(
    [
        "MONOPRIX",
        "Avenue Habib Bourguiba, Tunis",
        "03/12/2026 14:25",
        "Croissant 1.200",
        "Lait 2.800",
        "TOTAL A PAYER 4.000 TND",
        "Merci de votre visite",
    ]
)


def _upload(client: FlaskClient, headers: dict[str, str], data: bytes, filename: str) -> str:
    response = client.post(
        "/api/v1/documents",
        data={"file": (io.BytesIO(data), filename)},
        headers=headers,
        content_type="multipart/form-data",
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["id"]


def _create_transaction(
    client: FlaskClient, headers: dict[str, str], amount: str, date: str
) -> str:
    response = client.post(
        "/api/v1/transactions",
        json={"type": "expense", "amount": amount, "date": date},
        headers=headers,
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["id"]


@pytest.fixture()
def fake_ocr(monkeypatch: pytest.MonkeyPatch) -> None:
    """The engine looks installed and returns the canned receipt text."""
    monkeypatch.setattr(OcrEngine, "available", lambda self: True)
    monkeypatch.setattr(OcrEngine, "extract_text", lambda self, data: RECEIPT_TEXT)


class TestScan:
    def test_scan_parses_fields_and_suggests_match(
        self, client: FlaskClient, auth_headers: dict[str, str], fake_ocr: None
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        transaction_id = _create_transaction(client, auth_headers, "4.000", "2026-12-03T14:00:00Z")

        response = client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers)
        assert response.status_code == 200, response.get_json()
        body = response.get_json()
        assert body["status"] == "parsed"
        assert body["merchant"] == "MONOPRIX"
        assert body["amount"] == "4.000"
        assert body["date"] == "2026-12-03T00:00:00Z"
        assert "TOTAL A PAYER" in body["text"]
        assert body["document"]["id"] == document_id
        assert len(body["matches"]) == 1
        assert body["matches"][0]["id"] == transaction_id
        assert body["matches"][0]["amount"] == "4.000"

    def test_matches_sorted_closest_date_first(
        self, client: FlaskClient, auth_headers: dict[str, str], fake_ocr: None
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        far = _create_transaction(client, auth_headers, "4.000", "2026-12-01T10:00:00Z")
        near = _create_transaction(client, auth_headers, "4.000", "2026-12-03T09:00:00Z")

        body = client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers).get_json()
        assert [match["id"] for match in body["matches"]] == [near, far]

    def test_match_window_excludes_distant_dates(
        self, client: FlaskClient, auth_headers: dict[str, str], fake_ocr: None
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        _create_transaction(client, auth_headers, "4.000", "2026-11-20T10:00:00Z")

        body = client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers).get_json()
        assert body["matches"] == []

    def test_income_and_other_amounts_never_match(
        self, client: FlaskClient, auth_headers: dict[str, str], fake_ocr: None
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        client.post(
            "/api/v1/transactions",
            json={"type": "income", "amount": "4.000", "date": "2026-12-03T10:00:00Z"},
            headers=auth_headers,
        )
        _create_transaction(client, auth_headers, "9.500", "2026-12-03T10:00:00Z")

        body = client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers).get_json()
        assert body["matches"] == []

    def test_scan_pdf_415(self, client: FlaskClient, auth_headers: dict[str, str], fake_ocr: None):
        document_id = _upload(client, auth_headers, PDF_BYTES, "facture.pdf")
        response = client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers)
        assert response.status_code == 415
        assert response.get_json()["error"]["code"] == "ocr_unsupported_type"

    def test_scan_undecodable_image_415(
        self, client: FlaskClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(OcrEngine, "available", lambda self: True)

        def _boom(self: OcrEngine, data: bytes) -> str:
            raise OcrDecodeError("not an image")

        monkeypatch.setattr(OcrEngine, "extract_text", _boom)
        document_id = _upload(client, auth_headers, PNG_BYTES, "corrompu.png")

        response = client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers)
        assert response.status_code == 415
        assert response.get_json()["error"]["code"] == "ocr_unsupported_type"

    def test_scan_ocr_unavailable_503(
        self, client: FlaskClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(OcrEngine, "available", lambda self: False)
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")

        response = client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers)
        assert response.status_code == 503
        assert response.get_json()["error"]["code"] == "ocr_unavailable"

    def test_scan_unknown_document_404(
        self, client: FlaskClient, auth_headers: dict[str, str], fake_ocr: None
    ):
        response = client.post(
            "/api/v1/receipts/64b64f2f9e3f1a2b3c4d5e6f/scan", headers=auth_headers
        )
        assert response.status_code == 404

    def test_scan_foreign_document_404_idor(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
        fake_ocr: None,
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        response = client.post(f"/api/v1/receipts/{document_id}/scan", headers=second_user_headers)
        assert response.status_code == 404

    def test_scan_requires_auth(self, client: FlaskClient):
        assert client.post("/api/v1/receipts/zzz/scan").status_code == 401

    def test_scan_malformed_id_422(
        self, client: FlaskClient, auth_headers: dict[str, str], fake_ocr: None
    ):
        response = client.post("/api/v1/receipts/zzz/scan", headers=auth_headers)
        assert response.status_code == 422


class TestLastScan:
    def test_get_scan_returns_stored_fields(
        self, client: FlaskClient, auth_headers: dict[str, str], fake_ocr: None
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        transaction_id = _create_transaction(client, auth_headers, "4.000", "2026-12-03T14:00:00Z")
        assert (
            client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers).status_code
            == 200
        )

        response = client.get(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["merchant"] == "MONOPRIX"
        assert body["amount"] == "4.000"
        # Match suggestions are recomputed live, not stored.
        assert [match["id"] for match in body["matches"]] == [transaction_id]

    def test_rescan_overwrites_previous_result(
        self, client: FlaskClient, auth_headers: dict[str, str], fake_ocr: None
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers)

        altered = RECEIPT_TEXT.replace("4.000", "7.250")
        with patch.object(OcrEngine, "extract_text", lambda self, data: altered):
            body = client.post(
                f"/api/v1/receipts/{document_id}/scan", headers=auth_headers
            ).get_json()
        assert body["amount"] == "7.250"

    def test_get_scan_never_scanned_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        response = client.get(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers)
        assert response.status_code == 404

    def test_get_scan_unknown_document_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.get(
            "/api/v1/receipts/64b64f2f9e3f1a2b3c4d5e6f/scan", headers=auth_headers
        )
        assert response.status_code == 404


class TestAttach:
    def test_attach_links_receipt_to_transaction(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        transaction_id = _create_transaction(client, auth_headers, "4.000", "2026-12-03T14:00:00Z")

        response = client.post(
            f"/api/v1/receipts/{document_id}/attach",
            json={"transaction_id": transaction_id},
            headers=auth_headers,
        )
        assert response.status_code == 200, response.get_json()
        assert response.get_json()["transaction_id"] == transaction_id

        # The link is visible through the documents API too.
        listing = client.get("/api/v1/documents", headers=auth_headers).get_json()
        assert listing["items"][0]["transaction_id"] == transaction_id

    def test_attach_unknown_transaction_404(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        response = client.post(
            f"/api/v1/receipts/{document_id}/attach",
            json={"transaction_id": "64b64f2f9e3f1a2b3c4d5e6f"},
            headers=auth_headers,
        )
        assert response.status_code == 404

    def test_attach_foreign_transaction_404_idor(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        foreign_transaction = client.post(
            "/api/v1/transactions",
            json={"type": "expense", "amount": "4.000", "date": "2026-12-03T10:00:00Z"},
            headers=second_user_headers,
        ).get_json()["id"]

        response = client.post(
            f"/api/v1/receipts/{document_id}/attach",
            json={"transaction_id": foreign_transaction},
            headers=auth_headers,
        )
        assert response.status_code == 404

    def test_attach_foreign_document_404_idor(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        own_transaction = _create_transaction(client, auth_headers, "4.000", "2026-12-03T14:00:00Z")
        response = client.post(
            f"/api/v1/receipts/{document_id}/attach",
            json={"transaction_id": own_transaction},
            headers=second_user_headers,
        )
        assert response.status_code == 404

    def test_attach_malformed_transaction_id_422(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        response = client.post(
            f"/api/v1/receipts/{document_id}/attach",
            json={"transaction_id": "zzz"},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_attach_unknown_document_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        response = client.post(
            "/api/v1/receipts/64b64f2f9e3f1a2b3c4d5e6f/attach",
            json={"transaction_id": "64b64f2f9e3f1a2b3c4d5e6f"},
            headers=auth_headers,
        )
        assert response.status_code == 404

    def test_attach_requires_auth(self, client: FlaskClient):
        assert (
            client.post("/api/v1/receipts/zzz/attach", json={"transaction_id": "zzz"}).status_code
            == 401
        )


class TestRealOcr:
    """End-to-end scan with the REAL Tesseract binary (skipped when absent).

    Renders a receipt with PIL, uploads it through the API and lets the actual
    OpenCV preprocessing + Tesseract run (language fallback fra -> eng kicks
    in when only eng traineddata is installed, as in CI containers).
    """

    def test_real_scan_of_rendered_receipt(self, client: FlaskClient, auth_headers: dict[str, str]):
        engine = OcrEngine()
        if not engine.available():  # pragma: no cover - sandbox/CI without tesseract
            pytest.skip("tesseract is not installed on this host")

        from PIL import Image, ImageDraw, ImageFont

        image = Image.new("RGB", (1100, 520), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 48)
        draw.text((60, 50), "MONOPRIX", fill="black", font=font)
        draw.text((60, 170), "05/12/2026", fill="black", font=font)
        draw.text((60, 330), "TOTAL 45.500", fill="black", font=font)
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")

        document_id = _upload(client, auth_headers, buffer.getvalue(), "photo.png")
        transaction_id = _create_transaction(client, auth_headers, "45.500", "2026-12-05T18:00:00Z")

        response = client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers)
        assert response.status_code == 200, response.get_json()
        body = response.get_json()
        assert body["status"] == "parsed"
        assert body["merchant"] == "MONOPRIX"
        assert body["amount"] == "45.500"
        assert body["date"] == "2026-12-05T00:00:00Z"
        assert [match["id"] for match in body["matches"]] == [transaction_id]


class TestAuditTrail:
    def test_scan_and_attach_are_audited(
        self, client: FlaskClient, auth_headers: dict[str, str], fake_ocr: None
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers)
        transaction_id = _create_transaction(client, auth_headers, "4.000", "2026-12-03T14:00:00Z")
        client.post(
            f"/api/v1/receipts/{document_id}/attach",
            json={"transaction_id": transaction_id},
            headers=auth_headers,
        )

        from pymongo import MongoClient

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        actions = {entry["action"] for entry in db.audit_logs.find()}
        assert "document.scan" in actions
        assert "document.attach" in actions
