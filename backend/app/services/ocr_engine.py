"""OCR engine: OpenCV preprocessing + Tesseract, fully local (no network).

The engine is a thin, side-effect-free adapter around pytesseract so the
receipt service stays testable: tests monkeypatch :meth:`OcrEngine.extract_text`
(or check :meth:`available`) and never need the binary. Language handling is
forgiving by design: the requested language (default ``fra`` for French
receipts) falls back to ``eng`` when its traineddata file is not installed —
a deployment detail, not a user error.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass

import cv2
import numpy as np
import pytesseract
from PIL import Image

#: Upscale receipts smaller than this width — Tesseract needs ~300 dpi.
_MIN_WIDTH = 700
_SCALE_FACTOR = 2


@dataclass(frozen=True, slots=True)
class OcrResult:
    """One OCR run: the raw text plus Tesseract's mean word confidence.

    ``confidence`` is the arithmetic mean of the per-word confidences
    (0-100, as reported by Tesseract's ``image_to_data``); it measures how
    well the engine read the *image* and is ``None`` when no word was
    recognized at all. Extraction quality of the *fields* is scored
    separately by the receipt parser (see ``scan_confidence``).
    """

    text: str
    confidence: int | None


class OcrUnavailableError(Exception):
    """Tesseract (binary or python bindings) is not usable on this host."""


class OcrDecodeError(Exception):
    """The stored document is not a decodable raster image."""


class OcrEngine:
    """Preprocesses receipt images and runs Tesseract on them."""

    def __init__(self, language: str = "fra") -> None:
        self._language = language

    # ------------------------------------------------------------- capability

    def available(self) -> bool:
        """True when the tesseract binary and its Python bindings work."""
        if shutil.which("tesseract") is None:
            return False
        try:
            pytesseract.get_tesseract_version()
        except Exception:  # pragma: no cover - broken installations vary
            return False
        return True

    def languages(self) -> set[str]:
        """Installed traineddata language codes (empty when unusable)."""
        try:
            return set(pytesseract.get_languages(config=""))
        except Exception:  # pragma: no cover - broken installations vary
            return set()

    # ------------------------------------------------------------------- run

    def _preprocess(self, data: bytes) -> np.ndarray:
        """Decode and threshold a receipt image (shared by both readers)."""
        buffer = np.frombuffer(data, dtype=np.uint8)
        image = cv2.imdecode(buffer, cv2.IMREAD_GRAYSCALE)
        if image is None:
            raise OcrDecodeError("the document is not a decodable image")

        if image.shape[1] < _MIN_WIDTH:
            image = cv2.resize(
                image, None, fx=_SCALE_FACTOR, fy=_SCALE_FACTOR, interpolation=cv2.INTER_CUBIC
            )
        # Otsu threshold: high-contrast black-on-white text, robust to the
        # greyish paper tones phone photos produce.
        _, processed = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        return processed

    def extract_text(self, data: bytes) -> str:
        """OCR one receipt image (JPEG/PNG bytes) and return the raw text."""
        return self.extract(data).text

    def extract(self, data: bytes) -> OcrResult:
        """OCR one receipt image and return its text and word confidence.

        A single ``image_to_data`` pass produces both: the text is
        reconstructed from the per-word boxes (grouped by block/paragraph/
        line), and the confidence is the mean of the word confidences
        (structural entries carry ``-1`` and are ignored; words are kept in
        the text regardless so a low-confidence scan stays reviewable).
        """
        processed = self._preprocess(data)
        language = self._resolve_language()
        result = pytesseract.image_to_data(
            Image.fromarray(processed), lang=language, output_type=pytesseract.Output.DICT
        )

        lines: dict[tuple[int, int, int], list[str]] = {}
        confidences: list[float] = []
        zipped = zip(
            result["text"],
            result["conf"],
            result["block_num"],
            result["par_num"],
            result["line_num"],
            strict=True,
        )
        for word, conf, block_num, par_num, line_num in zipped:
            cleaned = word.strip()
            if not cleaned:
                continue
            lines.setdefault((block_num, par_num, line_num), []).append(cleaned)
            try:
                value = float(conf)
            except (TypeError, ValueError):  # pragma: no cover - defensive
                continue
            if value >= 0:
                confidences.append(value)

        text = "\n".join(" ".join(words) for _, words in sorted(lines.items()))
        confidence = round(sum(confidences) / len(confidences)) if confidences else None
        return OcrResult(text=text, confidence=confidence)

    # -------------------------------------------------------------- helpers

    def _resolve_language(self) -> str:
        """Requested language when installed, else eng, else anything."""
        installed = self.languages()
        if not installed:
            raise OcrUnavailableError("no tesseract language data is installed")
        if self._language in installed:
            return self._language
        if "eng" in installed:
            return "eng"
        return sorted(installed)[0]
