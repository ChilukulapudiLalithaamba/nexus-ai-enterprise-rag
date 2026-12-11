"""Document metadata assembly.

Three groups are kept apart so a client can tell where a value came from:

* ``original``  — properties stored inside the uploaded file (title, author,
  subject, dates, language). Only values that really exist are copied; a missing
  property is absent, never invented.
* ``extracted`` — facts the extractor produced from the content (page/sheet/
  slide counts, tables, sections, characters, language).
* ``system``    — the platform's own bookkeeping (parser version, timings,
  chunking settings, processing timestamp).

The bundle is stored on ``document_versions.extracted_metadata`` and copied to
``documents.doc_metadata`` so both the version history and document detail show
the same values.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date, datetime
from typing import Any

#: Bumped whenever extraction or chunking output can change for the same file.
PARSER_VERSION = "3.0.0"

_SCRIPT_RANGES = (
    ("zh", re.compile(r"[\u4e00-\u9fff]")),
    ("ja", re.compile(r"[\u3040-\u30ff]")),
    ("ko", re.compile(r"[\uac00-\ud7af]")),
    ("ru", re.compile(r"[\u0400-\u04ff]")),
    ("ar", re.compile(r"[\u0600-\u06ff]")),
    ("he", re.compile(r"[\u0590-\u05ff]")),
)

_STOPWORDS: dict[str, tuple[str, ...]] = {
    "en": ("the", "and", "of", "to", "in", "is", "that", "for", "with", "this"),
    "es": ("el", "la", "de", "que", "y", "en", "los", "para", "con", "una"),
    "fr": ("le", "la", "de", "et", "les", "des", "que", "pour", "dans", "une"),
    "de": ("der", "die", "und", "das", "ist", "von", "mit", "für", "den", "nicht"),
    "it": ("il", "la", "di", "che", "e", "per", "con", "una", "dei", "non"),
    "pt": ("o", "a", "de", "que", "e", "para", "com", "uma", "dos", "não"),
    "nl": ("de", "het", "een", "van", "en", "dat", "voor", "met", "niet", "zijn"),
}


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    text = str(value).strip()
    return text or None


def _compact(values: dict[str, Any]) -> dict[str, Any]:
    """Drop empty values so absent metadata stays absent."""
    result: dict[str, Any] = {}
    for key, value in values.items():
        if value is None:
            continue
        if isinstance(value, str):
            value = value.strip()
            if not value:
                continue
        elif isinstance(value, (list, tuple, dict)) and not value:
            continue
        result[key] = value
    return result


def detect_language(text: str, *, fallback: str | None = None) -> str | None:
    """Best-effort language tag from character script and common words.

    This is deliberately simple (no ML, no network). It returns ``None`` when
    there is too little text to decide, instead of guessing.
    """
    sample = (text or "").strip()
    if len(sample) < 20:
        return fallback
    for language, pattern in _SCRIPT_RANGES:
        matches = len(pattern.findall(sample))
        if matches / max(len(sample), 1) > 0.15:
            return language
    words = re.findall(r"[a-zà-ÿ]+", sample.lower())
    if len(words) < 5:
        return fallback
    scores = {
        language: sum(1 for word in words if word in markers)
        for language, markers in _STOPWORDS.items()
    }
    best_language, best_score = max(scores.items(), key=lambda item: item[1])
    if best_score == 0:
        # No marker matched: do not guess a language.
        return fallback
    return best_language


def build_metadata(
    *,
    filename: str,
    mime_type: str,
    extension: str,
    size_bytes: int,
    sha256: str,
    extracted_metadata: dict[str, Any] | None = None,
    sections: Sequence[Any] = (),
    chunk_count: int,
    strategy: str,
    chunk_size: int,
    chunk_overlap: int,
    duration_ms: float | None = None,
    language: str | None = None,
    parser_version: str = PARSER_VERSION,
    version_number: int | None = None,
) -> dict[str, dict[str, Any]]:
    """Build the original / extracted / system metadata bundle."""
    extracted_metadata = dict(extracted_metadata or {})
    file_metadata = dict(extracted_metadata.pop("file_metadata", {}) or {})

    section_count = len(sections)
    headings = [
        str(getattr(section, "section", "") or "").strip()
        for section in sections
        if str(getattr(section, "section", "") or "").strip()
    ]
    page_numbers = {
        int(page)
        for page in (getattr(section, "page_number", None) for section in sections)
        if isinstance(page, int)
    }

    original = _compact(
        {
            "filename": filename,
            "mime_type": mime_type,
            "extension": extension,
            "size_bytes": size_bytes,
            "sha256": sha256,
            "title": file_metadata.get("title"),
            "author": file_metadata.get("author"),
            "subject": file_metadata.get("subject"),
            "keywords": file_metadata.get("keywords"),
            "language": file_metadata.get("language"),
            "created_at": _iso(file_metadata.get("created")),
            "modified_at": _iso(file_metadata.get("modified")),
        }
    )

    extracted = _compact(
        {
            "page_count": extracted_metadata.get("page_count")
            or (max(page_numbers) if page_numbers else None),
            "section_count": section_count,
            "headings": headings[:100],
            "table_count": extracted_metadata.get("table_count"),
            "row_count": extracted_metadata.get("row_count"),
            "paragraph_count": extracted_metadata.get("paragraph_count"),
            "sheet_count": extracted_metadata.get("sheet_count"),
            "slide_count": extracted_metadata.get("slide_count"),
            "language": language or file_metadata.get("language"),
            "chunk_count": chunk_count,
            "characters": extracted_metadata.get("char_count"),
            "ocr_engine": extracted_metadata.get("ocr_engine"),
            "pages_without_text": extracted_metadata.get("pages_without_text"),
        }
    )
    # Keep extractor-specific detail (columns, slide names, links) but never the
    # raw file properties that belong to ``original``.
    extracted["details"] = _compact(extracted_metadata)

    system = _compact(
        {
            "parser_version": parser_version,
            "processing_timestamp": datetime.now().astimezone().isoformat(),
            "processing_duration_ms": duration_ms,
            "chunking_strategy": strategy,
            "chunk_size": chunk_size,
            "chunk_overlap": chunk_overlap,
            "version_number": version_number,
        }
    )
    return {"original": original, "extracted": extracted, "system": system}


def flatten_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    """Flatten a metadata bundle to dotted keys, for change comparison."""
    flat: dict[str, Any] = {}

    def walk(value: Any, prefix: str) -> None:
        if isinstance(value, dict):
            for key in sorted(value):
                walk(value[key], f"{prefix}.{key}" if prefix else str(key))
        elif isinstance(value, (list, tuple)):
            flat[prefix] = list(value)
        else:
            flat[prefix] = value

    walk(metadata, "")
    return flat


__all__ = [
    "PARSER_VERSION",
    "build_metadata",
    "detect_language",
    "flatten_metadata",
]
