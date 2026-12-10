"""Cleaning, chunking and extractor unit tests."""

from __future__ import annotations

import io

import pytest
from ingestion_service.application.chunking import ChunkingConfig, chunk_text, clean_text
from ingestion_service.infrastructure.extractors import (
    SUPPORTED_EXTRACT_EXTENSIONS,
    extract_text,
    get_extractor,
)
from nexus_common.exceptions import UnsupportedMediaTypeError, ValidationError


def test_clean_text_removes_page_numbers_and_control_characters() -> None:
    raw = "Heading\n\nPage 3 of 10\n\nReal content\x00 here\n\n\n\nSecond paragraph"
    cleaned = clean_text(raw)
    assert "Page 3 of 10" not in cleaned
    assert "\x00" not in cleaned
    assert "\n\n\n" not in cleaned
    assert cleaned.startswith("Heading")


def test_chunk_text_respects_size_and_preserves_page_numbers() -> None:
    paragraph = "Sentence number %d explains the policy in enough detail to matter. "
    text = "\n\n".join((paragraph % index) * 5 for index in range(6))
    config = ChunkingConfig(chunk_size=400, chunk_overlap=60, min_chunk_chars=20)
    chunks = chunk_text([(text, 7, "Policy")], config)
    assert len(chunks) > 1
    assert all(chunk.page_number == 7 and chunk.section == "Policy" for chunk in chunks)
    assert [chunk.ordinal for chunk in chunks] == list(range(len(chunks)))
    # Allow the overlap merge tolerance (chunk_size + chunk_overlap).
    assert all(len(chunk.content) <= config.chunk_size + config.chunk_overlap for chunk in chunks)
    assert all(chunk.token_count > 0 for chunk in chunks)


def test_chunk_text_overlap_repeats_context() -> None:
    sentences = " ".join(f"Unique sentence {index} about topic {index}." for index in range(40))
    config = ChunkingConfig(chunk_size=300, chunk_overlap=100, min_chunk_chars=10)
    chunks = chunk_text([(sentences, 1, None)], config)
    assert len(chunks) >= 3
    first_words = set(chunks[0].content.split()[-8:])
    second_words = set(chunks[1].content.split()[:14])
    assert first_words & second_words, "consecutive chunks must share overlap text"


def test_small_trailing_chunks_are_merged() -> None:
    config = ChunkingConfig(chunk_size=250, chunk_overlap=0, min_chunk_chars=80)
    text = "A" * 240 + "\n\n" + "Short tail."
    chunks = chunk_text([(text, 1, None)], config)
    assert len(chunks) == 1


def test_invalid_chunking_configuration_is_rejected() -> None:
    with pytest.raises(ValueError):
        ChunkingConfig(chunk_size=100)
    with pytest.raises(ValueError):
        ChunkingConfig(chunk_size=500, chunk_overlap=500)


def test_chunk_limit_is_enforced() -> None:
    config = ChunkingConfig(chunk_size=200, chunk_overlap=0, min_chunk_chars=0, max_chunks_per_document=2)
    text = "\n\n".join(f"Paragraph {index}. " + "word " * 60 for index in range(6))
    with pytest.raises(ValidationError) as error:
        chunk_text([(text, 1, None)], config)
    assert error.value.code == "too_many_chunks"


async def test_txt_and_markdown_extraction() -> None:
    payload = b"# Title\n\nBody text about retention."
    document = await extract_text(".txt", payload, filename="a.txt")
    assert "Body text about retention." in document.text
    markdown = await extract_text(".md", payload, filename="a.md")
    assert document.char_count == markdown.char_count


async def test_csv_extraction_renders_rows() -> None:
    payload = b"policy,days\nretention,365\nbackup,180\n"
    document = await extract_text(".csv", payload, filename="policy.csv")
    assert "policy: retention, days: 365" in document.text
    assert document.metadata["row_count"] == 2


async def test_html_extraction_strips_scripts() -> None:
    payload = (
        b"<html><head><title>Policy</title><script>alert('x')</script></head>"
        b"<body><h1>Retention</h1><p>Documents are kept for 365 days.</p></body></html>"
    )
    document = await extract_text(".html", payload, filename="policy.html")
    assert "Documents are kept for 365 days." in document.text
    assert "alert" not in document.text
    assert document.metadata["title"] == "Policy"


async def test_docx_extraction_reads_paragraphs_and_tables() -> None:
    import docx

    buffer = io.BytesIO()
    created = docx.Document()
    created.add_heading("Retention Policy", level=1)
    created.add_paragraph("Documents are retained for 365 days after upload.")
    table = created.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Control"
    table.cell(0, 1).text = "Owner"
    table.cell(1, 0).text = "Retention"
    table.cell(1, 1).text = "Compliance"
    created.save(buffer)

    document = await extract_text(".docx", buffer.getvalue(), filename="policy.docx")
    assert "365 days" in document.text
    assert "Retention | Compliance" in document.text
    assert any(section.section == "Retention Policy" for section in document.sections)


async def test_pdf_extraction_returns_page_provenance() -> None:
    import pymupdf

    created = pymupdf.open()
    page = created.new_page()
    page.insert_text((72, 72), "Backups run every six hours.")
    payload = created.tobytes()
    created.close()

    document = await extract_text(".pdf", payload, filename="backup.pdf")
    assert "Backups run every six hours." in document.text
    assert document.sections[0].page_number == 1
    assert document.metadata["page_count"] == 1


async def test_unsupported_extension_is_rejected() -> None:
    with pytest.raises(UnsupportedMediaTypeError):
        get_extractor(".exe")
    assert ".pdf" in SUPPORTED_EXTRACT_EXTENSIONS
