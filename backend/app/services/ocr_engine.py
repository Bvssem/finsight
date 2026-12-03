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

import cv2
import numpy as np
import pytesseract
from PIL import Image

#: Upscale receipts smaller than this width — Tesseract needs ~300 dpi.
_MIN_WIDTH = 700
_SCALE_FACTOR = 2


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

    def extract_text(self, data: bytes) -> str:
        """OCR one receipt image (JPEG/PNG bytes) and return the raw text."""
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

        language = self._resolve_language()
        return pytesseract.image_to_string(Image.fromarray(processed), lang=language)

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
