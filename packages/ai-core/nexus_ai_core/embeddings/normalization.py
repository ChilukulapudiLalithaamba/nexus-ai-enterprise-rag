"""Text normalization applied before an embedding request.

Normalization has one job: make the same text produce the same vector. Unicode
forms are unified (NFKC), control characters are dropped and whitespace runs
collapse to one space so trailing newlines or a tab-indented copy do not change
the checksum.

The checksum identifies the embedded content. Changing this module changes the
checksum for every chunk, which is why it is versioned with the provider version
in the embedding records.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

#: Upper bound for one embedding input. Longer text is truncated so a single
#: oversized chunk cannot exhaust the model context; the caller still owns
#: chunk sizing.
MAX_EMBEDDING_CHARS = 32_000

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHITESPACE = re.compile(r"\s+")


def normalize_text(text: str, *, max_chars: int = MAX_EMBEDDING_CHARS) -> str:
    """Return the canonical form of *text* that is sent to the model."""
    if not isinstance(text, str):
        raise TypeError("Embedding input must be a string.")
    normalized = unicodedata.normalize("NFKC", text)
    normalized = _CONTROL_CHARS.sub(" ", normalized)
    normalized = _WHITESPACE.sub(" ", normalized).strip()
    if max_chars > 0:
        normalized = normalized[:max_chars].strip()
    return normalized


def is_blank(text: str) -> bool:
    """Return ``True`` when *text* has no embeddable content."""
    return not normalize_text(text)


def content_checksum(text: str) -> str:
    """Return the SHA-256 checksum of the normalized text."""
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


__all__ = ["MAX_EMBEDDING_CHARS", "content_checksum", "is_blank", "normalize_text"]
