"""Metadata grouping must not invent values and must keep groups apart."""

from __future__ import annotations

from types import SimpleNamespace

from ingestion_service.application.metadata import (
    build_metadata,
    detect_language,
    flatten_metadata,
)


def _section(text: str, page: int, heading: str | None = None):
    return SimpleNamespace(text=text, page_number=page, section=heading)


def test_metadata_groups_are_separate() -> None:
    bundle = build_metadata(
        filename="policy.pdf",
        mime_type="application/pdf",
        extension=".pdf",
        size_bytes=1024,
        sha256="a" * 64,
        extracted_metadata={
            "page_count": 3,
            "row_count": None,
            "file_metadata": {"author": "Ada", "created": "2025-01-02T03:04:05"},
        },
        sections=[_section("Text", 1, "Intro")],
        chunk_count=2,
        strategy="sentence",
        chunk_size=1000,
        chunk_overlap=150,
        duration_ms=12.5,
        language="en",
        version_number=1,
    )
    assert set(bundle) == {"original", "extracted", "system"}
    assert bundle["original"]["author"] == "Ada"
    assert bundle["original"]["created_at"] == "2025-01-02T03:04:05"
    assert bundle["extracted"]["page_count"] == 3
    assert bundle["extracted"]["chunk_count"] == 2
    assert bundle["system"]["chunking_strategy"] == "sentence"
    assert bundle["system"]["version_number"] == 1


def test_metadata_does_not_invent_missing_values() -> None:
    bundle = build_metadata(
        filename="plain.txt",
        mime_type="text/plain",
        extension=".txt",
        size_bytes=10,
        sha256="b" * 64,
        extracted_metadata={},
        sections=[],
        chunk_count=1,
        strategy="fixed",
        chunk_size=1000,
        chunk_overlap=0,
    )
    assert "author" not in bundle["original"]
    assert "title" not in bundle["original"]
    assert "page_count" not in bundle["extracted"]


def test_metadata_flattens_to_dotted_keys() -> None:
    flat = flatten_metadata({"original": {"title": "Doc"}, "extracted": {"page_count": 2}})
    assert flat == {"original.title": "Doc", "extracted.page_count": 2}


def test_language_detection_from_script_and_stopwords() -> None:
    assert detect_language("这是一个用中文写的文档，包含足够多的字符。") == "zh"
    english = "The policy is for the team and it is the same for all of them."
    assert detect_language(english) == "en"
    assert detect_language("short") is None
