"""Small text helpers (slugs, normalisation, safe snippets)."""

from __future__ import annotations

import re
import unicodedata

_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_COLLAPSE_WS = re.compile(r"\s+")


def slugify(value: str, *, max_length: int = 60, fallback: str = "item") -> str:
    """Return an ASCII, lowercase, dash-separated slug."""
    normalized = unicodedata.normalize("NFKD", value)
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = _NON_ALNUM.sub("-", ascii_only).strip("-")
    if len(slug) > max_length:
        slug = slug[:max_length].rstrip("-")
    return slug or fallback


def normalize_email(email: str) -> str:
    """Lowercase and strip an email address."""
    return email.strip().lower()


def collapse_whitespace(text: str) -> str:
    return _COLLAPSE_WS.sub(" ", text).strip()


def snippet(text: str, *, length: int = 240) -> str:
    """Return a single-line preview of *text*."""
    clean = collapse_whitespace(text)
    if len(clean) <= length:
        return clean
    return clean[: length - 1].rstrip() + "…"


__all__ = ["collapse_whitespace", "normalize_email", "slugify", "snippet"]
