"""Content integrity checks for extraction and chunking.

Warnings are recorded in the job stats. Errors stop the run (fatal: a document
that lost its text or produced broken chunk rows must not become current).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from nexus_common.exceptions import ValidationError

_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _normalize(text: str) -> str:
    return " ".join((text or "").split()).lower()


@dataclass
class IntegrityReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checks: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "checks": dict(self.checks),
        }

    def raise_for_errors(self) -> None:
        if self.errors:
            raise ValidationError(
                "Content integrity validation failed: " + "; ".join(self.errors[:5]),
                code="content_integrity_failed",
                details=self.as_dict(),
            )


def _content(chunk: Any) -> str:
    return str(getattr(chunk, "content", "") or "")


def _is_parent(chunk: Any) -> bool:
    return bool(getattr(chunk, "is_parent", False))


def validate_extraction(
    *,
    extracted_text: str,
    chunks: Sequence[Any],
    expected_ordinals: bool = True,
    max_chunk_chars: int | None = None,
) -> IntegrityReport:
    """Check the extraction is non-empty and the chunks are coherent."""
    report = IntegrityReport()
    text = _normalize(extracted_text)
    report.checks["extracted_characters"] = len(text)
    report.checks["chunk_count"] = len(chunks)

    if not text:
        report.errors.append("the extracted text is empty")
    if not chunks:
        report.errors.append("the chunk list is empty")
        return report

    empty = [index for index, chunk in enumerate(chunks) if not _content(chunk).strip()]
    if empty:
        report.errors.append(f"{len(empty)} chunk(s) have no content (indexes {empty[:5]})")

    if expected_ordinals:
        ordinals = [int(getattr(chunk, "ordinal", -1)) for chunk in chunks]
        if ordinals != list(range(len(chunks))):
            report.errors.append("chunk ordinals are not a contiguous sequence from 0")

    checksums = [getattr(chunk, "checksum", None) for chunk in chunks]
    if any(checksums):
        invalid = [
            index
            for index, checksum in enumerate(checksums)
            if checksum is not None and not _HEX64.match(str(checksum))
        ]
        if invalid:
            report.errors.append(f"invalid chunk checksums at indexes {invalid[:5]}")

    chunk_ids = [getattr(chunk, "chunk_id", None) for chunk in chunks]
    present_ids = [str(chunk_id) for chunk_id in chunk_ids if chunk_id]
    if present_ids:
        if len(set(present_ids)) != len(present_ids):
            report.errors.append("chunk identifiers are not unique")
        known = set(present_ids)
        dangling = [
            str(getattr(chunk, "parent_chunk_id", ""))
            for chunk in chunks
            if getattr(chunk, "parent_chunk_id", None)
            and str(chunk.parent_chunk_id) not in known
        ]
        if dangling:
            report.errors.append(f"{len(dangling)} chunk(s) reference a missing parent")

    contents = [_normalize(_content(chunk)) for chunk in chunks if _content(chunk).strip()]
    duplicates = len(contents) - len(set(contents))
    if duplicates:
        report.warnings.append(f"{duplicates} exact duplicate chunk(s) were kept")

    if max_chunk_chars is not None:
        oversized = [
            index
            for index, chunk in enumerate(chunks)
            if len(_content(chunk)) > max_chunk_chars * 2
        ]
        if oversized:
            report.warnings.append(
                f"{len(oversized)} chunk(s) are more than twice the maximum size"
            )

    if text:
        covered = sum(len(_normalize(_content(chunk))) for chunk in chunks if not _is_parent(chunk))
        report.checks["coverage_ratio"] = round(min(covered / max(len(text), 1), 1.0), 4)
        if covered == 0:
            report.errors.append("no text survived chunking")
        elif covered / len(text) < 0.5:
            report.warnings.append("less than half of the extracted text appears in chunks")
    return report


def validate_chunk_ownership(
    rows: Iterable[Any],
    *,
    document_id: Any,
    document_version_id: Any,
    organization_id: Any,
    workspace_id: Any,
) -> IntegrityReport:
    """Every stored chunk must belong to the same document, version and tenant."""
    report = IntegrityReport()
    rows = list(rows)
    report.checks["stored_chunks"] = len(rows)
    for row in rows:
        if getattr(row, "document_id", None) != document_id:
            report.errors.append("a chunk belongs to another document")
            break
        if getattr(row, "document_version_id", None) != document_version_id:
            report.errors.append("a chunk belongs to another version")
            break
        if getattr(row, "organization_id", None) != organization_id:
            report.errors.append("a chunk belongs to another organization")
            break
        if getattr(row, "workspace_id", None) != workspace_id:
            report.errors.append("a chunk belongs to another workspace")
            break
    return report


__all__ = [
    "IntegrityReport",
    "validate_chunk_ownership",
    "validate_extraction",
]
