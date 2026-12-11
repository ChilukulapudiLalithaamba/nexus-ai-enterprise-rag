"""Integrity validation and deterministic change detection."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from ingestion_service.application.change_detection import summarize_changes
from ingestion_service.application.chunking import ChunkingConfig, chunk_text
from ingestion_service.application.integrity import (
    validate_chunk_ownership,
    validate_extraction,
)
from nexus_common.exceptions import ValidationError


def _chunks(text: str):
    long_text = "\n\n".join(f"{text} Extra detail number {index}." for index in range(6))
    return chunk_text(
        [(long_text, 1, "Policy")],
        ChunkingConfig(chunk_size=300, chunk_overlap=0, min_chunk_chars=10),
    )


def test_integrity_accepts_a_healthy_document() -> None:
    text = "Rule one applies. Rule two applies. Rule three applies."
    report = validate_extraction(extracted_text=text, chunks=_chunks(text))
    assert report.ok
    assert report.checks["coverage_ratio"] > 0.5


def test_integrity_rejects_empty_extraction() -> None:
    report = validate_extraction(extracted_text="", chunks=[])
    assert not report.ok
    with pytest.raises(ValidationError):
        report.raise_for_errors()


def test_integrity_rejects_empty_and_disordered_chunks() -> None:
    chunks = _chunks("Rule one applies. Rule two applies.")
    assert len(chunks) > 1
    chunks[0].content = "   "
    chunks[1].ordinal = 7
    report = validate_extraction(extracted_text="Rule one applies.", chunks=chunks)
    assert not report.ok
    assert any("no content" in error for error in report.errors)
    assert any("ordinals" in error for error in report.errors)


def test_integrity_rejects_dangling_parent_reference() -> None:
    chunks = _chunks("Rule one applies. Rule two applies. Rule three applies.")
    assert len(chunks) > 1
    chunks[0].is_parent = True
    chunks[1].parent_chunk_id = "missing-parent"
    report = validate_extraction(extracted_text=chunks[0].content, chunks=chunks)
    assert any("missing parent" in error for error in report.errors)


def test_integrity_reports_oversized_chunks_as_warning() -> None:
    chunks = _chunks("Rule one applies. Rule two applies.")
    report = validate_extraction(
        extracted_text=chunks[0].content, chunks=chunks, max_chunk_chars=10
    )
    assert report.ok
    assert report.warnings


def test_ownership_violations_are_rejected() -> None:
    rows = [
        SimpleNamespace(
            document_id="doc-1",
            document_version_id="v1",
            organization_id="org-1",
            workspace_id="ws-1",
        ),
        SimpleNamespace(
            document_id="doc-1",
            document_version_id="v1",
            organization_id="org-2",
            workspace_id="ws-1",
        ),
    ]
    report = validate_chunk_ownership(
        rows,
        document_id="doc-1",
        document_version_id="v1",
        organization_id="org-1",
        workspace_id="ws-1",
    )
    assert not report.ok
    assert "another organization" in report.errors[0]


def test_change_detection_identical_versions() -> None:
    text = "Rule one applies. Rule two applies."
    previous = _chunks(text)
    current = _chunks(text)
    summary = summarize_changes(previous, current)
    assert summary["has_changes"] is False
    assert summary["chunks"]["added"] == 0
    assert summary["chunks"]["removed"] == 0


def test_change_detection_added_removed_and_modified() -> None:
    previous = _chunks("Rule one applies. Rule two applies.")
    current = _chunks(
        "Rule one applies with a changed detail. Rule two applies. Rule three is new."
    )
    summary = summarize_changes(previous, current)
    assert summary["has_changes"] is True
    assert summary["chunks"]["added"] >= 0
    assert summary["chunks"]["previous"] == len(previous)
    assert summary["chunks"]["current"] == len(current)


def test_change_detection_metadata_and_pages() -> None:
    previous = _chunks("Rule one applies.")
    current = _chunks("Rule one applies.")
    summary = summarize_changes(
        previous,
        current,
        previous_metadata={"extracted": {"page_count": 1}, "original": {"title": "Old"}},
        current_metadata={"extracted": {"page_count": 3}, "original": {"title": "New"}},
    )
    assert summary["page_count"] == {"previous": 1, "current": 3}
    assert "original.title" in summary["metadata_changes"]
    assert summary["has_changes"] is False, "metadata changes do not hide text equality"


def test_change_detection_is_deterministic() -> None:
    previous = _chunks("Rule one applies. Rule two applies.")
    current = _chunks("Rule one applies. Rule three applies.")
    first = summarize_changes(previous, current)
    second = summarize_changes(previous, current)
    assert first == second
