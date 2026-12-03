"""File content helpers: magic-byte sniffing for uploads.

Client-declared MIME types are never trusted: the first bytes of the payload
decide the type (defense against renamed executables and polyglot files).
"""

from __future__ import annotations

#: Magic signatures (prefix) -> canonical content type.
_MAGIC_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"%PDF-", "application/pdf"),
    (b"PK\x03\x04", "application/zip"),
)


def sniff_content_type(data: bytes) -> str | None:
    """Return the canonical content type detected from the payload bytes.

    ``None`` when no known signature matches (e.g. plain text such as CSV).
    """
    for signature, content_type in _MAGIC_SIGNATURES:
        if data.startswith(signature):
            return content_type
    return None


def looks_like_text(data: bytes) -> bool:
    """True when the payload decodes as UTF-8 without NUL bytes (CSV text)."""
    if b"\x00" in data:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True
