"""Text normalization for case- and accent-insensitive search.

Search copies (``note_norm`` on transactions, ``filename_norm`` and
``tags_norm`` on documents) store :func:`normalize_text` output, and queries
normalize the user input the same way: a plain regex on the stored copy then
matches regardless of case or diacritics. MongoDB collations cannot do this
with ``$regex`` (collation is ignored by regex matching), so the normalized
copy is the portable approach.

Honest limitation: a few characters have no NFKD decomposition (e.g. ``ø``,
``ł``) and stay distinct after normalization.
"""

from __future__ import annotations

import re
import unicodedata

_WHITESPACE = re.compile(r"\s+")


def normalize_text(value: str | None) -> str | None:
    """Casefold, strip accents (NFKD, drop combining marks), collapse spaces.

    Returns ``None`` for ``None`` or blank input — a document without text
    stores no search copy, and a blank query means "no filter".
    """
    if value is None:
        return None
    folded = unicodedata.normalize("NFKD", value.casefold())
    without_accents = "".join(char for char in folded if not unicodedata.combining(char))
    collapsed = _WHITESPACE.sub(" ", without_accents).strip()
    return collapsed or None


def contains_pattern(query: str) -> str:
    """A regex literal matching the normalized ``query`` as a substring.

    The pattern is fully escaped, so user input can never inject regex
    operators (``.``, ``*``, ``$``… match themselves).
    """
    return re.escape(normalize_text(query) or "")
