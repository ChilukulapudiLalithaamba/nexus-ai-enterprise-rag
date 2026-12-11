"""Phase 3 chunking strategies, identities and parent-child structure."""

from __future__ import annotations

import pytest
from ingestion_service.application.chunking import (
    ChunkingConfig,
    ChunkingStrategy,
    chunk_text,
    fixed_size_chunk,
    heading_aware_chunk,
    make_chunk_id,
    paragraph_chunk,
    parent_child_chunk,
    recursive_character_chunk,
    semantic_chunk,
    sentence_chunk,
)

LONG_TEXT = "\n\n".join(
    f"Paragraph {index}. This section explains policy rule {index} in enough detail "
    f"to produce multiple sentences. The rule applies to every team member and is "
    f"reviewed once every year by the compliance group."
    for index in range(8)
)

HEADING_TEXT = """# Retention policy

Customer documents are kept for 365 days after upload.

# Backup policy

Backups run every night and are stored for 30 days.

# Audit policy

Audit events are kept for 730 days.
"""


@pytest.mark.parametrize(
    "splitter",
    [
        fixed_size_chunk,
        recursive_character_chunk,
        paragraph_chunk,
        sentence_chunk,
        heading_aware_chunk,
        semantic_chunk,
    ],
)
def test_every_strategy_produces_non_empty_chunks(splitter) -> None:
    chunks = splitter(LONG_TEXT, chunk_size=400, chunk_overlap=50, min_chunk_chars=20)
    assert chunks
    assert all(chunk.strip() for chunk in chunks)
    assert all(isinstance(chunk, str) for chunk in chunks)


def test_strategy_enum_and_alias_are_accepted() -> None:
    config = ChunkingConfig(chunk_size=400, chunk_overlap=0, strategy=ChunkingStrategy.HEADING)
    assert config.normalized_strategy == "heading"
    alias = ChunkingConfig(chunk_size=400, chunk_overlap=0, strategy="heading-aware")
    assert alias.normalized_strategy == "heading"


def test_fixed_strategy_respects_max_size() -> None:
    chunks = fixed_size_chunk(
        LONG_TEXT, chunk_size=300, chunk_overlap=40, min_chunk_chars=10
    )
    assert len(chunks) > 1
    assert all(len(chunk) <= 300 for chunk in chunks)


def test_recursive_strategy_prefers_paragraph_boundaries() -> None:
    chunks = recursive_character_chunk(
        LONG_TEXT, chunk_size=450, chunk_overlap=0, min_chunk_chars=20
    )
    assert len(chunks) > 1
    assert all(chunk.startswith("Paragraph") for chunk in chunks)


def test_sentence_strategy_keeps_sentence_endings() -> None:
    chunks = sentence_chunk(LONG_TEXT, chunk_size=400, chunk_overlap=0, min_chunk_chars=20)
    assert all(chunk.rstrip().endswith((".", "!", "?")) for chunk in chunks)


def test_heading_strategy_uses_headings_as_sections() -> None:
    chunks = chunk_text(
        [(HEADING_TEXT, None, None)],
        ChunkingConfig(chunk_size=400, chunk_overlap=0, strategy="heading", min_chunk_chars=20),
    )
    headings = {chunk.section_heading for chunk in chunks}
    assert "Retention policy" in headings
    assert "Backup policy" in headings


def test_no_empty_chunks_for_whitespace_input() -> None:
    assert chunk_text([("   \n\n  ", None, None)], ChunkingConfig()) == []


def test_ordinals_and_chunk_indexes_are_contiguous() -> None:
    chunks = chunk_text(
        [(LONG_TEXT, 1, "Policy")],
        ChunkingConfig(chunk_size=350, chunk_overlap=40, min_chunk_chars=20),
    )
    assert [chunk.ordinal for chunk in chunks] == list(range(len(chunks)))
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.checksum and len(chunk.checksum) == 64 for chunk in chunks)
    assert all(len(chunk.chunk_id or "") == 64 for chunk in chunks)


def test_chunk_ids_are_deterministic_and_unique() -> None:
    config = ChunkingConfig(chunk_size=350, chunk_overlap=40, strategy="sentence")
    first = chunk_text([(LONG_TEXT, 1, None)], config)
    second = chunk_text([(LONG_TEXT, 1, None)], config)
    assert [chunk.chunk_id for chunk in first] == [chunk.chunk_id for chunk in second]
    assert len({chunk.chunk_id for chunk in first}) == len(first)

    seed = "same content"
    assert make_chunk_id(document_id="doc", document_version=1, index=0, content=seed) == (
        make_chunk_id(document_id="doc", document_version=1, index=0, content=seed)
    )
    assert make_chunk_id(document_id="doc", document_version=1, index=0, content=seed) != (
        make_chunk_id(document_id="doc", document_version=2, index=0, content=seed)
    )


def test_parent_child_chunks_have_valid_links() -> None:
    chunks = parent_child_chunk(
        LONG_TEXT, chunk_size=300, chunk_overlap=0, parent_chunk_size=700
    )
    parents = [chunk for chunk in chunks if chunk.is_parent]
    children = [chunk for chunk in chunks if not chunk.is_parent]
    assert parents and children
    parent_ids = {chunk.chunk_id for chunk in parents}
    assert all(child.parent_chunk_id in parent_ids for child in children)
    for child in children:
        parent = next(chunk for chunk in parents if chunk.chunk_id == child.parent_chunk_id)
        assert len(child.content) <= len(parent.content)
    assert [chunk.ordinal for chunk in chunks] == list(range(len(chunks)))


def test_max_chunk_limit_is_enforced() -> None:
    from nexus_common.exceptions import ValidationError

    with pytest.raises(ValidationError):
        chunk_text(
            [(LONG_TEXT, 1, None)],
            ChunkingConfig(chunk_size=200, chunk_overlap=0, max_chunks_per_document=1),
        )


def test_large_document_stays_within_limits() -> None:
    large = "\n\n".join(f"Sentence {index} covers rule {index}." for index in range(3000))
    chunks = chunk_text(
        [(large, 1, None)],
        ChunkingConfig(chunk_size=1000, chunk_overlap=100, max_chunks_per_document=5000),
    )
    assert len(chunks) < 5000
    assert all(chunk.content.strip() for chunk in chunks)
