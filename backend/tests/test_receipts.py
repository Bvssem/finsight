"""Receipts API tests: OCR scan, parsed fields, matching, attach, drafts, audit.

The OCR engine is monkeypatched (Tesseract never runs in CI): tests stub
``OcrEngine.available`` / ``OcrEngine.extract`` and feed canned French
receipt text through the real parser, service and API layers. VAT and
confidence heuristics are additionally unit-tested against the pure parser.
"""

from __future__ import annotations

import io
from unittest.mock import patch

import pytest
from flask.testing import FlaskClient

from app.services.ocr_engine import OcrDecodeError, OcrEngine, OcrResult
from app.services.receipt_parser import parse_receipt_text, scan_confidence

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
        "TVA 19% 0.640",
        "TOTAL A PAYER 4.000 TND",
        "Merci de votre visite",
    ]
)

#: Confidence the fake engine reports (Tesseract word-level mean).
FAKE_OCR_CONFIDENCE = 85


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
    monkeypatch.setattr(
        OcrEngine,
        "extract",
        lambda self, data: OcrResult(RECEIPT_TEXT, FAKE_OCR_CONFIDENCE),
    )


@pytest.fixture()
def scanned_document(client: FlaskClient, auth_headers: dict[str, str], fake_ocr: None) -> str:
    """An uploaded receipt that has been OCRed once."""
    document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
    response = client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers)
    assert response.status_code == 200, response.get_json()
    return document_id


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

    def test_scan_extracts_vat_and_confidence(
        self, client: FlaskClient, auth_headers: dict[str, str], fake_ocr: None
    ):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")

        body = client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers).get_json()
        assert body["vat"] == "0.640"
        assert body["vat_rate"] == 19
        # field_score = .95*.35 + .9*.25 + .8*.25 + .8*.15 = .8775
        # confidence = round(.5 * 87.75 + .5 * 85) = 86
        assert body["confidence"] == 86
        assert body["ocr_confidence"] == FAKE_OCR_CONFIDENCE

    def test_confidence_without_ocr_word_data(
        self, client: FlaskClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(OcrEngine, "available", lambda self: True)
        monkeypatch.setattr(OcrEngine, "extract", lambda self, data: OcrResult(RECEIPT_TEXT, None))
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")

        body = client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers).get_json()
        # No word confidence -> the field score alone: round(87.75) = 88.
        assert body["confidence"] == 88
        assert body["ocr_confidence"] is None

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

        def _boom(self: OcrEngine, data: bytes) -> OcrResult:
            raise OcrDecodeError("not an image")

        monkeypatch.setattr(OcrEngine, "extract", _boom)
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
        with patch.object(
            OcrEngine, "extract", lambda self, data: OcrResult(altered, FAKE_OCR_CONFIDENCE)
        ):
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


class TestVatParsing:
    """Unit tests of the pure TVA heuristics (no API, no MongoDB)."""

    def test_single_rate_line(self):
        parsed = parse_receipt_text("MAGASIN\n01/12/2026\nTVA 13% 0.290\nTOTAL 2.500")
        assert str(parsed.vat) == "0.290"
        assert parsed.vat_rate == 13

    def test_total_tva_line_wins_over_breakdown(self):
        parsed = parse_receipt_text(
            "MAGASIN\nTVA 7% 0.100\nTVA 13% 0.200\nTOTAL TVA 0.300\nTOTAL 2.500"
        )
        assert str(parsed.vat) == "0.300"
        assert parsed.vat_rate is None  # mixed rates -> no single rate

    def test_breakdown_lines_are_summed(self):
        parsed = parse_receipt_text("MAGASIN\nTVA 7% 0.100\nTVA 13% 0.200\nTOTAL 2.500")
        assert str(parsed.vat) == "0.300"

    def test_rate_only_line_is_not_an_amount(self):
        # "TVA 7%" without any amount must not produce a VAT of 7.000.
        parsed = parse_receipt_text("MAGASIN\nTVA 7%\nTOTAL 100.000")
        assert parsed.vat is None
        assert parsed.amount is not None
        assert str(parsed.amount) == "100.000"

    def test_vat_larger_than_total_is_rejected(self):
        parsed = parse_receipt_text("MAGASIN\nTOTAL TVA 50.000\nTOTAL 4.000")
        assert parsed.vat is None

    def test_tva_inclusive_line_is_the_grand_total(self):
        parsed = parse_receipt_text("MAGASIN\n01/12/2026\nTOTAL TVA INCLUSE 45.500")
        assert parsed.vat is None
        assert str(parsed.amount) == "45.500"

    def test_no_vat_line(self):
        parsed = parse_receipt_text("MAGASIN\nTOTAL 4.000")
        assert parsed.vat is None
        assert parsed.vat_rate is None
        assert parsed.field_scores["vat"] == 0.0

    def test_french_thousands_separator(self):
        parsed = parse_receipt_text("MAGASIN\nTVA 19% 1 250,500\nTOTAL 8 000,000")
        assert str(parsed.vat) == "1250.500"
        assert str(parsed.amount) == "8000.000"


class TestConfidence:
    """Unit tests of the confidence blend (documented formula)."""

    def test_full_blend(self):
        scores = {"amount": 0.95, "date": 0.9, "merchant": 0.8, "vat": 0.8}
        assert scan_confidence(scores, 85) == 86  # round(0.5*87.75 + 42.5)

    def test_without_ocr_confidence(self):
        scores = {"amount": 0.95, "date": 0.9, "merchant": 0.8, "vat": 0.8}
        assert scan_confidence(scores, None) == 88  # round(87.75)

    def test_empty_scores(self):
        assert scan_confidence({}, None) == 0
        assert scan_confidence({}, 90) == 45

    def test_parser_scores_follow_extraction_method(self):
        strong = parse_receipt_text("MONOPRIX\n01/12/2026\nTOTAL A PAYER 4.000\nTVA 19% 0.640")
        assert strong.field_scores["amount"] == 0.95  # TTC / à payer keyword line
        assert strong.field_scores["vat"] == 0.8  # single per-rate line

        weak = parse_receipt_text("MONOPRIX\n4.000")
        assert weak.field_scores["amount"] == 0.5  # fallback max, no keyword
        assert weak.field_scores["date"] == 0.0
        assert weak.field_scores["vat"] == 0.0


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


class TestDrafts:
    """Pending drafts: scan -> draft -> confirm (or discard) -> transaction."""

    def test_full_lifecycle_confirm(
        self, client: FlaskClient, auth_headers: dict[str, str], scanned_document: str
    ):
        # Draft creation freezes the parsed fields on the document.
        response = client.post(f"/api/v1/receipts/{scanned_document}/draft", headers=auth_headers)
        assert response.status_code == 200, response.get_json()
        document = response.get_json()
        assert document["draft"]["status"] == "pending"
        assert document["draft"]["amount"] == "4.000"
        assert document["draft"]["note"] == "MONOPRIX"
        assert document["draft"]["date"] == "2026-12-03T00:00:00Z"

        # The draft is visible through the documents listing (persistence).
        listing = client.get("/api/v1/documents", headers=auth_headers).get_json()
        assert listing["items"][0]["draft"]["status"] == "pending"

        # A pending draft is not a transaction.
        transactions = client.get("/api/v1/transactions", headers=auth_headers).get_json()
        assert transactions["total"] == 0

        # Confirmation creates the expense transaction and links the receipt.
        response = client.post(
            f"/api/v1/receipts/{scanned_document}/draft/confirm", headers=auth_headers
        )
        assert response.status_code == 200, response.get_json()
        body = response.get_json()
        transaction = body["transaction"]
        assert transaction["type"] == "expense"
        assert transaction["amount"] == "4.000"
        assert transaction["note"] == "MONOPRIX"
        assert transaction["date"] == "2026-12-03T00:00:00Z"
        assert body["document"]["draft"]["status"] == "confirmed"
        assert body["document"]["draft"]["transaction_id"] == transaction["id"]
        assert body["document"]["transaction_id"] == transaction["id"]

        # The transaction is now real and listed.
        transactions = client.get("/api/v1/transactions", headers=auth_headers).get_json()
        assert transactions["total"] == 1
        assert transactions["items"][0]["id"] == transaction["id"]

    def test_confirm_with_overrides(
        self, client: FlaskClient, auth_headers: dict[str, str], scanned_document: str
    ):
        category_id = client.post(
            "/api/v1/categories",
            json={"name": "Courses", "kind": "expense"},
            headers=auth_headers,
        ).get_json()["id"]
        client.post(f"/api/v1/receipts/{scanned_document}/draft", headers=auth_headers)

        response = client.post(
            f"/api/v1/receipts/{scanned_document}/draft/confirm",
            json={
                "amount": "5.500",
                "date": "2026-12-04T18:00:00Z",
                "note": "Courses Monoprix",
                "category_id": category_id,
            },
            headers=auth_headers,
        )
        assert response.status_code == 200, response.get_json()
        transaction = response.get_json()["transaction"]
        assert transaction["amount"] == "5.500"
        assert transaction["date"] == "2026-12-04T18:00:00Z"
        assert transaction["note"] == "Courses Monoprix"
        assert transaction["category"]["id"] == category_id

    def test_confirm_requires_a_date_when_scan_has_none(
        self, client: FlaskClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(OcrEngine, "available", lambda self: True)
        monkeypatch.setattr(
            OcrEngine,
            "extract",
            lambda self, data: OcrResult("MONOPRIX\nTOTAL A PAYER 4.000", 80),
        )
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers)
        client.post(f"/api/v1/receipts/{document_id}/draft", headers=auth_headers)

        response = client.post(
            f"/api/v1/receipts/{document_id}/draft/confirm", headers=auth_headers
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "validation_error"

        # Providing the missing date confirms it.
        response = client.post(
            f"/api/v1/receipts/{document_id}/draft/confirm",
            json={"date": "2026-12-06T12:00:00Z"},
            headers=auth_headers,
        )
        assert response.status_code == 200, response.get_json()

    def test_discard_keeps_the_scan(
        self, client: FlaskClient, auth_headers: dict[str, str], scanned_document: str
    ):
        client.post(f"/api/v1/receipts/{scanned_document}/draft", headers=auth_headers)

        response = client.post(
            f"/api/v1/receipts/{scanned_document}/draft/discard", headers=auth_headers
        )
        assert response.status_code == 200, response.get_json()
        assert response.get_json()["draft"] is None

        # The stored scan result is untouched.
        scan = client.get(f"/api/v1/receipts/{scanned_document}/scan", headers=auth_headers)
        assert scan.status_code == 200
        assert scan.get_json()["amount"] == "4.000"
        # And nothing was ever imported as a transaction.
        transactions = client.get("/api/v1/transactions", headers=auth_headers).get_json()
        assert transactions["total"] == 0

    def test_second_confirm_is_rejected(
        self, client: FlaskClient, auth_headers: dict[str, str], scanned_document: str
    ):
        client.post(f"/api/v1/receipts/{scanned_document}/draft", headers=auth_headers)
        first = client.post(
            f"/api/v1/receipts/{scanned_document}/draft/confirm", headers=auth_headers
        )
        assert first.status_code == 200

        second = client.post(
            f"/api/v1/receipts/{scanned_document}/draft/confirm", headers=auth_headers
        )
        assert second.status_code == 409
        # The receipt is already linked by the first confirm (checked first).
        assert second.get_json()["error"]["code"] == "document_already_linked"

        # Exactly one transaction was created.
        transactions = client.get("/api/v1/transactions", headers=auth_headers).get_json()
        assert transactions["total"] == 1

    def test_draft_without_scan_409(self, client: FlaskClient, auth_headers: dict[str, str]):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        response = client.post(f"/api/v1/receipts/{document_id}/draft", headers=auth_headers)
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "receipt_draft_no_scan"

    def test_draft_without_amount_409(
        self, client: FlaskClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(OcrEngine, "available", lambda self: True)
        monkeypatch.setattr(
            OcrEngine, "extract", lambda self, data: OcrResult("MONOPRIX TUNIS", 80)
        )
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        client.post(f"/api/v1/receipts/{document_id}/scan", headers=auth_headers)

        response = client.post(f"/api/v1/receipts/{document_id}/draft", headers=auth_headers)
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "receipt_draft_no_amount"

    def test_double_draft_409(
        self, client: FlaskClient, auth_headers: dict[str, str], scanned_document: str
    ):
        assert (
            client.post(
                f"/api/v1/receipts/{scanned_document}/draft", headers=auth_headers
            ).status_code
            == 200
        )
        response = client.post(f"/api/v1/receipts/{scanned_document}/draft", headers=auth_headers)
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "receipt_draft_exists"

    def test_draft_on_linked_receipt_409(
        self, client: FlaskClient, auth_headers: dict[str, str], scanned_document: str
    ):
        transaction_id = _create_transaction(client, auth_headers, "4.000", "2026-12-03T14:00:00Z")
        client.post(
            f"/api/v1/receipts/{scanned_document}/attach",
            json={"transaction_id": transaction_id},
            headers=auth_headers,
        )

        response = client.post(f"/api/v1/receipts/{scanned_document}/draft", headers=auth_headers)
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "document_already_linked"

    def test_confirm_without_draft_409(self, client: FlaskClient, auth_headers: dict[str, str]):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        response = client.post(
            f"/api/v1/receipts/{document_id}/draft/confirm", headers=auth_headers
        )
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "receipt_draft_not_found"

    def test_discard_without_draft_409(self, client: FlaskClient, auth_headers: dict[str, str]):
        document_id = _upload(client, auth_headers, PNG_BYTES, "recu.png")
        response = client.post(
            f"/api/v1/receipts/{document_id}/draft/discard", headers=auth_headers
        )
        assert response.status_code == 409
        assert response.get_json()["error"]["code"] == "receipt_draft_not_found"

    def test_draft_after_discard_can_be_recreated(
        self, client: FlaskClient, auth_headers: dict[str, str], scanned_document: str
    ):
        client.post(f"/api/v1/receipts/{scanned_document}/draft", headers=auth_headers)
        client.post(f"/api/v1/receipts/{scanned_document}/draft/discard", headers=auth_headers)

        response = client.post(f"/api/v1/receipts/{scanned_document}/draft", headers=auth_headers)
        assert response.status_code == 200
        assert response.get_json()["draft"]["status"] == "pending"

    def test_confirm_unknown_category_422(
        self, client: FlaskClient, auth_headers: dict[str, str], scanned_document: str
    ):
        """The confirm path reuses the transaction validation semantics."""
        client.post(f"/api/v1/receipts/{scanned_document}/draft", headers=auth_headers)
        response = client.post(
            f"/api/v1/receipts/{scanned_document}/draft/confirm",
            json={"category_id": "64b64f2f9e3f1a2b3c4d5e6f"},
            headers=auth_headers,
        )
        assert response.status_code == 422
        assert response.get_json()["error"]["code"] == "category_not_found"
        # Nothing was created: the pending draft is still there.
        listing = client.get("/api/v1/documents", headers=auth_headers).get_json()
        assert listing["items"][0]["draft"]["status"] == "pending"

    def test_confirm_invalid_amount_422(
        self, client: FlaskClient, auth_headers: dict[str, str], scanned_document: str
    ):
        client.post(f"/api/v1/receipts/{scanned_document}/draft", headers=auth_headers)
        response = client.post(
            f"/api/v1/receipts/{scanned_document}/draft/confirm",
            json={"amount": "not-a-number"},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_draft_flow_is_user_scoped_idor(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        second_user_headers: dict[str, str],
        scanned_document: str,
    ):
        client.post(f"/api/v1/receipts/{scanned_document}/draft", headers=auth_headers)

        for action in ("draft", "draft/confirm", "draft/discard"):
            response = client.post(
                f"/api/v1/receipts/{scanned_document}/{action}", headers=second_user_headers
            )
            assert response.status_code == 404, action

        # The owner's draft is untouched by the foreign attempts.
        listing = client.get("/api/v1/documents", headers=auth_headers).get_json()
        assert listing["items"][0]["draft"]["status"] == "pending"

    def test_draft_unknown_document_404(self, client: FlaskClient, auth_headers: dict[str, str]):
        for action in ("draft", "draft/confirm", "draft/discard"):
            response = client.post(
                f"/api/v1/receipts/64b64f2f9e3f1a2b3c4d5e6f/{action}", headers=auth_headers
            )
            assert response.status_code == 404, action

    def test_draft_malformed_id_422(self, client: FlaskClient, auth_headers: dict[str, str]):
        for action in ("draft", "draft/confirm", "draft/discard"):
            response = client.post(f"/api/v1/receipts/zzz/{action}", headers=auth_headers)
            assert response.status_code == 422, action

    def test_draft_requires_auth(self, client: FlaskClient):
        assert client.post("/api/v1/receipts/zzz/draft").status_code == 401
        assert client.post("/api/v1/receipts/zzz/draft/confirm").status_code == 401
        assert client.post("/api/v1/receipts/zzz/draft/discard").status_code == 401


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
        # Phase 3: the real engine reports word-level confidence.
        assert isinstance(body["confidence"], int)
        assert 0 <= body["confidence"] <= 100
        assert body["ocr_confidence"] is not None
        assert 0 <= body["ocr_confidence"] <= 100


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

    def test_draft_flow_is_audited(
        self, client: FlaskClient, auth_headers: dict[str, str], scanned_document: str
    ):
        client.post(f"/api/v1/receipts/{scanned_document}/draft", headers=auth_headers)
        client.post(f"/api/v1/receipts/{scanned_document}/draft/confirm", headers=auth_headers)

        from pymongo import MongoClient

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        entries = list(db.audit_logs.find({"action": {"$regex": r"^receipt\.draft"}}))
        actions = {entry["action"] for entry in entries}
        assert actions == {"receipt.draft.create", "receipt.draft.confirm"}
        # The confirm entry names the transaction it created.
        confirm = next(entry for entry in entries if entry["action"] == "receipt.draft.confirm")
        assert confirm["details"]["transaction_id"]

    def test_draft_discard_is_audited(
        self, client: FlaskClient, auth_headers: dict[str, str], scanned_document: str
    ):
        client.post(f"/api/v1/receipts/{scanned_document}/draft", headers=auth_headers)
        client.post(f"/api/v1/receipts/{scanned_document}/draft/discard", headers=auth_headers)

        from pymongo import MongoClient

        db = MongoClient("mongodb://127.0.0.1:27017").finsight_test
        actions = {entry["action"] for entry in db.audit_logs.find()}
        assert "receipt.draft.discard" in actions
