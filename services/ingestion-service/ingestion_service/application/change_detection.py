"""Deterministic change detection between two versions of a document.

Only text, structure and metadata are compared. No model, no heuristics that
change between runs: the same two versions always produce the same summary.
"""

from __future__ import annotations

from collections.abc import Sequence
from difflib import SequenceMatcher
from typing import Any

from ingestion_service.application.metadata import flatten_metadata


def _content(chunk: Any) -> str:
    return " ".join(str(getattr(chunk, "content", "") or "").split())


def _checksum(chunk: Any) -> str:
    return str(getattr(chunk, "checksum", "") or _content(chunk))


def _section(chunk: Any) -> str:
    value = getattr(chunk, "section_heading", None) or getattr(chunk, "section", None)
    return str(value).strip() if value else ""


def _pages(metadata: dict[str, Any] | None) -> Any:
    if not metadata:
        return None
    extracted = metadata.get("extracted", metadata)
    if isinstance(extracted, dict):
        return extracted.get("page_count")
    return None


def _tables(metadata: dict[str, Any] | None) -> Any:
    if not metadata:
        return None
    extracted = metadata.get("extracted", metadata)
    if isinstance(extracted, dict):
        return extracted.get("table_count")
    return None


def summarize_changes(
    previous_chunks: Sequence[Any],
    current_chunks: Sequence[Any],
    *,
    previous_metadata: dict[str, Any] | None = None,
    current_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare two versions and return a JSON-serialisable summary."""
    previous_signatures = [_checksum(chunk) for chunk in previous_chunks]
    current_signatures = [_checksum(chunk) for chunk in current_chunks]

    added = removed = modified = 0
    matcher = SequenceMatcher(a=previous_signatures, b=current_signatures, autojunk=False)
    for tag, a1, a2, b1, b2 in matcher.get_opcodes():
        if tag == "insert":
            added += b2 - b1
        elif tag == "delete":
            removed += a2 - a1
        elif tag == "replace":
            modified += max(a2 - a1, b2 - b1)

    previous_sections = {_section(chunk) for chunk in previous_chunks if _section(chunk)}
    current_sections = {_section(chunk) for chunk in current_chunks if _section(chunk)}
    added_sections = sorted(current_sections - previous_sections)
    removed_sections = sorted(previous_sections - current_sections)

    previous_headings = {
        _section(chunk) for chunk in previous_chunks if _section(chunk) and chunk.is_parent
    }
    current_headings = {
        _section(chunk) for chunk in current_chunks if _section(chunk) and chunk.is_parent
    }
    modified_sections = sorted(
        section
        for section in previous_sections & current_sections
        if _section_text(previous_chunks, section) != _section_text(current_chunks, section)
    )

    previous_flat = flatten_metadata(previous_metadata or {})
    current_flat = flatten_metadata(current_metadata or {})
    # Volatile system values must not make every version look changed.
    volatile = ("system.processing_timestamp", "system.processing_duration_ms")
    for key in volatile:
        previous_flat.pop(key, None)
        current_flat.pop(key, None)
    metadata_changes = {
        key: {"previous": previous_flat.get(key), "current": current_flat.get(key)}
        for key in sorted(set(previous_flat) | set(current_flat))
        if previous_flat.get(key) != current_flat.get(key)
    }

    page_count = {"previous": _pages(previous_metadata), "current": _pages(current_metadata)}
    tables = {"previous": _tables(previous_metadata), "current": _tables(current_metadata)}

    changed = bool(
        added
        or removed
        or modified
        or added_sections
        or removed_sections
        or modified_sections
    )
    summary = (
        f"{added} added, {removed} removed, {modified} modified chunk(s)"
        if previous_chunks or current_chunks
        else "no chunks to compare"
    )
    return {
        "has_changes": changed,
        "summary": summary,
        "chunks": {
            "previous": len(previous_chunks),
            "current": len(current_chunks),
            "added": added,
            "removed": removed,
            "modified": modified,
        },
        "sections": {
            "added": added_sections,
            "removed": removed_sections,
            "modified": modified_sections,
            "headings_previous": sorted(previous_headings),
            "headings_current": sorted(current_headings),
        },
        "page_count": page_count,
        "tables": tables,
        "metadata_changes": metadata_changes,
    }


def _section_text(chunks: Sequence[Any], section: str) -> str:
    return "\n".join(_content(chunk) for chunk in chunks if _section(chunk) == section)


__all__ = ["summarize_changes"]
