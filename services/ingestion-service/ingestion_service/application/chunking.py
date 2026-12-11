"""Text cleaning and chunking.

Chunking is configurable: fixed-size, recursive character, paragraph, sentence,
heading-aware, semantic (interface only) and parent-child strategies are
supported. Defaults (1000/150/80) keep a chunk well under the context window of
small CPU models while preserving enough context to answer questions.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from nexus_ai_core.tokens import count_tokens
from nexus_common.exceptions import ValidationError


class ChunkingStrategy(StrEnum):
    FIXED = "fixed"
    FIXED_SIZE = "fixed_size"
    RECURSIVE = "recursive"
    RECURSIVE_CHARACTER = "recursive_character"
    PARAGRAPH = "paragraph"
    SENTENCE = "sentence"
    HEADING = "heading"
    HEADING_AWARE = "heading_aware"
    SEMANTIC = "semantic"
    PARENT_CHILD = "parent_child"


_WHITESPACE = re.compile(r"[ \t\u00a0]+")
_MULTI_NEWLINE = re.compile(r"\n{3,}")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\"'\[])")
_HEADER_FOOTER = re.compile(r"^\s*(page\s+\d+(\s+of\s+\d+)?|\d{1,4})\s*$", re.IGNORECASE)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _normalize_strategy(value: Any) -> str:
    if value is None:
        return "sentence"
    if isinstance(value, ChunkingStrategy):
        return value.value
    text = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "fixed": "fixed",
        "fixed_size": "fixed",
        "char": "fixed",
        "character": "fixed",
        "recursive": "recursive",
        "recursive_character": "recursive",
        "paragraph": "paragraph",
        "paragraphs": "paragraph",
        "sentence": "sentence",
        "sentences": "sentence",
        "heading": "heading",
        "heading_aware": "heading",
        "semantic": "semantic",
        "parent_child": "parent_child",
        "parent": "parent_child",
    }
    return aliases.get(text, text)


@dataclass(frozen=True)
class ChunkingConfig:
    chunk_size: int = 1000
    chunk_overlap: int = 150
    min_chunk_chars: int = 80
    min_chunk_size: int | None = None
    max_chunk_chars: int | None = None
    max_chunk_size: int | None = None
    max_chunks_per_document: int = 5000
    strategy: Any = "sentence"
    separators: list[str] | None = None
    language: str | None = None
    parent_child: bool = False
    parent_chunk_size: int | None = None
    child_chunk_size: int | None = None
    deterministic_ids: bool = True
    document_id: Any = None
    organization_id: Any = None
    workspace_id: Any = None
    document_version: Any = None
    block_type: str | None = None

    def __post_init__(self) -> None:
        if self.chunk_size < 200:
            raise ValueError("chunk_size must be at least 200 characters")
        if self.chunk_size > 8000:
            raise ValueError("chunk_size must be at most 8000 characters")
        if self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be >= 0 and smaller than chunk_size")
        if self.min_chunk_chars < 0:
            raise ValueError("min_chunk_chars must be >= 0")
        if self.min_chunk_size is not None and self.min_chunk_size < 0:
            raise ValueError("min_chunk_size must be >= 0")
        if self.max_chunks_per_document < 1:
            raise ValueError("max_chunks_per_document must be >= 1")

    @property
    def effective_min_chars(self) -> int:
        if self.min_chunk_size is not None:
            return self.min_chunk_size
        return self.min_chunk_chars

    @property
    def effective_max_chars(self) -> int:
        if self.max_chunk_size is not None:
            return self.max_chunk_size
        if self.max_chunk_chars is not None:
            return self.max_chunk_chars
        return self.chunk_size

    @property
    def normalized_strategy(self) -> str:
        return _normalize_strategy(self.strategy)


@dataclass
class TextChunk:
    ordinal: int
    content: str
    token_count: int
    char_count: int
    page_number: int | None = None
    section: str | None = None
    # Phase 3 additions
    chunk_id: str | None = None
    chunk_index: int | None = None
    parent_chunk_id: str | None = None
    block_type: str | None = None
    section_heading: str | None = None
    source_location: dict[str, Any] | None = None
    checksum: str | None = None
    is_parent: bool = False
    strategy: str | None = None

    def __post_init__(self) -> None:
        if self.chunk_index is None:
            self.chunk_index = self.ordinal
        if self.section_heading is None:
            self.section_heading = self.section
        if self.source_location is None:
            self.source_location = {}
        if self.block_type is None:
            self.block_type = "paragraph"


def _checksum(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def _config_signature(config: ChunkingConfig) -> str:
    return (
        f"{config.normalized_strategy}|{config.chunk_size}|{config.chunk_overlap}|"
        f"{config.effective_min_chars}|{config.effective_max_chars}"
    )


def make_chunk_id(
    *,
    document_id: Any = None,
    document_version: Any = None,
    index: int = 0,
    content: str = "",
    parent_chunk_id: str | None = None,
    config: ChunkingConfig | None = None,
) -> str:
    seed = "|".join(
        [
            str(document_id or ""),
            str(document_version or ""),
            str(index),
            str(parent_chunk_id or ""),
            content,
            _config_signature(config) if config is not None else "",
        ]
    )
    return hashlib.sha256(seed.encode("utf-8", errors="replace")).hexdigest()


def clean_text(text: str) -> str:
    """Normalise whitespace and drop obvious page numbers / control characters."""
    if not text:
        return ""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = _CONTROL.sub(" ", normalized)
    normalized = _WHITESPACE.sub(" ", normalized)
    lines = [line for line in normalized.split("\n") if not _HEADER_FOOTER.match(line)]
    cleaned = "\n".join(line.strip() for line in lines)
    cleaned = _MULTI_NEWLINE.sub("\n\n", cleaned)
    return cleaned.strip()


def _split_sentences(paragraph: str) -> list[str]:
    return [part for part in _SENTENCE_END.split(paragraph) if part.strip()]


def _hard_split(text: str, size: int) -> list[str]:
    """Split on word boundaries when a single sentence is longer than a chunk."""
    pieces: list[str] = []
    remaining = text
    while len(remaining) > size:
        window = remaining[:size]
        cut = window.rfind(" ")
        if cut < size // 2:
            cut = size
        pieces.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        pieces.append(remaining)
    return pieces


def _tail_overlap(text: str, overlap: int) -> str:
    if overlap <= 0 or not text:
        return ""
    tail = text[-overlap:]
    space = tail.find(" ")
    if space > 0:
        tail = tail[space + 1 :]
    return tail.strip()


def _pack(units: list[str], config: ChunkingConfig) -> list[str]:
    """Greedily pack units into windows of at most ``chunk_size`` characters."""
    chunks: list[str] = []
    current = ""
    for unit in units:
        candidate = f"{current}\n{unit}".strip() if current else unit
        if len(candidate) <= config.chunk_size:
            current = candidate
            continue
        if current:
            chunks.append(current)
            overlap = _tail_overlap(current, config.chunk_overlap)
            current = f"{overlap}\n{unit}".strip() if overlap else unit
            if len(current) > config.chunk_size:
                pieces = _hard_split(current, config.chunk_size)
                chunks.extend(pieces[:-1])
                current = pieces[-1]
        else:
            pieces = _hard_split(unit, config.chunk_size)
            chunks.extend(pieces[:-1])
            current = pieces[-1]
    if current:
        chunks.append(current)
    return chunks


def _fixed_chunks(text: str, config: ChunkingConfig) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= config.chunk_size:
        return [text]
    pieces: list[str] = []
    step = max(1, config.chunk_size - config.chunk_overlap)
    start = 0
    while start < len(text):
        end = min(start + config.chunk_size, len(text))
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= len(text):
            break
        start += step
    return pieces


def _recursive_split(text: str, separators: list[str], chunk_size: int) -> list[str]:
    if len(text) <= chunk_size:
        return [text] if text.strip() else []
    if not separators:
        return _hard_split(text, chunk_size)
    sep = separators[0]
    rest = separators[1:]
    if sep == "":
        return _hard_split(text, chunk_size)
    parts = text.split(sep)
    result: list[str] = []
    current = ""
    for part in parts:
        candidate = part if not current else current + sep + part
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            if current.strip():
                result.append(current.strip())
            if len(part) > chunk_size:
                result.extend(_recursive_split(part, rest, chunk_size))
            else:
                current = part
    if current.strip():
        result.append(current.strip())
    return [item for item in result if item.strip()]


def _paragraph_units(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]


def _heading_blocks(text: str) -> list[tuple[str | None, str]]:
    blocks: list[tuple[str | None, str]] = []
    current_heading: str | None = None
    buffer: list[str] = []
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            if buffer:
                blocks.append((current_heading, "\n".join(buffer).strip()))
                buffer = []
            continue
        is_heading = (
            stripped.startswith("#")
            or (len(stripped) < 80 and stripped.isupper() and len(stripped.split()) <= 8)
            or re.match(r"^\d+(\.\d+)*\s+[A-Z]", stripped) is not None
        )
        if is_heading:
            if buffer:
                blocks.append((current_heading, "\n".join(buffer).strip()))
                buffer = []
            current_heading = stripped.lstrip("#").strip()[:255] or current_heading
            buffer.append(stripped)
        else:
            buffer.append(stripped)
    if buffer:
        blocks.append((current_heading, "\n".join(buffer).strip()))
    if not blocks:
        blocks.append((None, text.strip()))
    return blocks


def _chunk_section(
    raw_text: str,
    page_number: int | None,
    section: str | None,
    config: ChunkingConfig,
) -> list[TextChunk]:
    text = clean_text(raw_text)
    if not text:
        return []
    strategy = config.normalized_strategy
    min_chars = config.effective_min_chars
    # chunk_size is the target; max_chunk_chars is a hard cap checked by the
    # integrity validator, not a reason to build very large chunks.
    max_chars = config.chunk_size
    chunks: list[TextChunk] = []

    if strategy == "fixed":
        for piece in _fixed_chunks(text, config):
            if len(piece) < min_chars:
                continue
            chunks.append(_make_text_chunk(piece, page_number, section, config, "fixed"))

    elif strategy == "recursive":
        separators = config.separators or ["\n\n", "\n", ". ", " ", ""]
        for piece in _recursive_split(text, separators, max_chars):
            piece = piece.strip()
            if not piece or len(piece) < min_chars:
                continue
            chunks.append(_make_text_chunk(piece, page_number, section, config, "recursive"))

    elif strategy == "paragraph":
        for para in _paragraph_units(text):
            if len(para) <= max_chars:
                if len(para) >= min_chars:
                    chunks.append(_make_text_chunk(para, page_number, section, config, "paragraph"))
                continue
            for piece in _hard_split(para, max_chars):
                if len(piece) >= min_chars:
                    chunks.append(_make_text_chunk(piece, page_number, section, config, "paragraph"))

    elif strategy == "heading":
        for heading, block in _heading_blocks(text):
            effective_section = heading or section
            if len(block) <= max_chars:
                if len(block) >= min_chars:
                    chunks.append(
                        _make_text_chunk(block, page_number, effective_section, config, "heading")
                    )
                continue
            heading_units = [p.strip() for p in block.split("\n\n") if p.strip()]
            for content in _pack(heading_units, config):
                stripped = content.strip()
                if len(stripped) < min_chars:
                    continue
                chunks.append(
                    _make_text_chunk(stripped, page_number, effective_section, config, "heading")
                )

    elif strategy == "semantic":
        # Interface only: no embeddings. Fall back to sentence packing.
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        semantic_units: list[str] = []
        for paragraph in paragraphs:
            if len(paragraph) <= max_chars:
                semantic_units.append(paragraph)
                continue
            for sentence in _split_sentences(paragraph):
                semantic_units.extend(_hard_split(sentence, max_chars))
        for content in _pack(semantic_units, config):
            stripped = content.strip()
            if len(stripped) < min_chars:
                continue
            chunks.append(_make_text_chunk(stripped, page_number, section, config, "semantic"))

    else:  # sentence (default)
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        sentence_units: list[str] = []
        for paragraph in paragraphs:
            if len(paragraph) <= max_chars:
                sentence_units.append(paragraph)
                continue
            for sentence in _split_sentences(paragraph):
                sentence_units.extend(_hard_split(sentence, max_chars))
        for content in _pack(sentence_units, config):
            stripped = content.strip()
            if len(stripped) < min_chars and chunks:
                previous = chunks[-1]
                merged = f"{previous.content}\n{stripped}"
                if len(merged) <= max_chars + config.chunk_overlap:
                    chunks[-1] = _make_text_chunk(
                        merged, previous.page_number, previous.section, config, "sentence"
                    )
                    # preserve chunk_id? regenerate below by replacing? Keep simple.
                    continue
            if len(stripped) < min_chars:
                continue
            chunks.append(_make_text_chunk(stripped, page_number, section, config, "sentence"))

    # Re-index ordinals and ids
    for index, chunk in enumerate(chunks):
        chunk.ordinal = index
        chunk.chunk_index = index
        if config.deterministic_ids and chunk.chunk_id is None:
            chunk.chunk_id = make_chunk_id(
                document_id=config.document_id,
                document_version=config.document_version,
                index=index,
                content=chunk.content,
                config=config,
            )
        if chunk.checksum is None:
            chunk.checksum = _checksum(chunk.content)
    return chunks


def _make_text_chunk(
    content: str,
    page_number: int | None,
    section: str | None,
    config: ChunkingConfig,
    strategy: str,
) -> TextChunk:
    return TextChunk(
        ordinal=0,
        content=content.strip(),
        token_count=count_tokens(content.strip()),
        char_count=len(content.strip()),
        page_number=page_number,
        section=section,
        block_type=config.block_type or "paragraph",
        section_heading=section,
        source_location={"page": page_number, "section": section},
        checksum=_checksum(content.strip()),
        strategy=strategy,
    )


def chunk_text(
    sections: list[tuple[str, int | None, str | None]],
    config: ChunkingConfig | None = None,
) -> list[TextChunk]:
    settings = config or ChunkingConfig()
    if settings.normalized_strategy == "parent_child" or settings.parent_child:
        return _parent_child_chunks(sections, settings)
    all_chunks: list[TextChunk] = []
    ordinal_offset = 0
    for raw_text, page_number, section in sections:
        section_chunks = _chunk_section(raw_text, page_number, section, settings)
        for chunk in section_chunks:
            chunk.ordinal = ordinal_offset
            chunk.chunk_index = ordinal_offset
            if settings.deterministic_ids and chunk.chunk_id is None:
                chunk.chunk_id = make_chunk_id(
                    document_id=settings.document_id,
                    document_version=settings.document_version,
                    index=ordinal_offset,
                    content=chunk.content,
                    config=settings,
                )
            ordinal_offset += 1
        all_chunks.extend(section_chunks)

    # merge small trailing chunks as before (sentence strategy only)
    # already handled in _chunk_section for sentence; keep global limit check

    if len(all_chunks) > settings.max_chunks_per_document:
        raise ValidationError(
            f"The document produced {len(all_chunks)} chunks, above the limit of "
            f"{settings.max_chunks_per_document}.",
            code="too_many_chunks",
        )
    return all_chunks


def _parent_child_chunks(sections, config: ChunkingConfig) -> list[TextChunk]:
    parent_size = config.parent_chunk_size or max(config.chunk_size * 2, config.chunk_size + 1)
    child_size = config.child_chunk_size or config.chunk_size
    parent_config = ChunkingConfig(
        chunk_size=parent_size,
        chunk_overlap=config.chunk_overlap,
        min_chunk_chars=config.effective_min_chars,
        max_chunks_per_document=config.max_chunks_per_document,
        strategy="paragraph",
        document_id=config.document_id,
        document_version=config.document_version,
        deterministic_ids=config.deterministic_ids,
    )
    child_config = ChunkingConfig(
        chunk_size=child_size,
        chunk_overlap=config.chunk_overlap,
        min_chunk_chars=config.effective_min_chars,
        max_chunks_per_document=config.max_chunks_per_document,
        strategy=config.normalized_strategy if config.normalized_strategy != "parent_child" else "sentence",
        document_id=config.document_id,
        document_version=config.document_version,
        deterministic_ids=config.deterministic_ids,
    )

    result: list[TextChunk] = []
    parent_counter = 0
    for raw_text, page_number, section in sections:
        parent_chunks = _chunk_section(raw_text, page_number, section, parent_config)
        for parent in parent_chunks:
            parent.is_parent = True
            parent.block_type = "parent"
            parent.chunk_id = parent.chunk_id or make_chunk_id(
                document_id=config.document_id,
                document_version=config.document_version,
                index=parent_counter,
                content=parent.content,
                config=parent_config,
            )
            parent_counter += 1
            result.append(parent)
            # children
            children = _chunk_section(parent.content, page_number, section, child_config)
            for idx, child in enumerate(children):
                child.parent_chunk_id = parent.chunk_id
                child.is_parent = False
                child.block_type = "child"
                child.chunk_id = make_chunk_id(
                    document_id=config.document_id,
                    document_version=config.document_version,
                    index=idx,
                    content=child.content,
                    parent_chunk_id=parent.chunk_id,
                    config=child_config,
                )
                result.append(child)
    # ordinals
    for index, chunk in enumerate(result):
        chunk.ordinal = index
        chunk.chunk_index = index
        if chunk.checksum is None:
            chunk.checksum = _checksum(chunk.content)
    if len(result) > config.max_chunks_per_document:
        raise ValidationError(
            f"The document produced {len(result)} chunks, above the limit of "
            f"{config.max_chunks_per_document}.",
            code="too_many_chunks",
        )
    return result


# ---- Strategy-specific convenience functions ----

def fixed_size_chunk(text: str, chunk_size: int = 1000, chunk_overlap: int = 0, **kwargs: Any) -> list[str]:
    config = ChunkingConfig(chunk_size=chunk_size, chunk_overlap=chunk_overlap, strategy="fixed", **_safe_kwargs(kwargs))
    return [c.content for c in chunk_text([(text, None, None)], config)]


def recursive_character_chunk(text: str, chunk_size: int = 1000, chunk_overlap: int = 0, **kwargs: Any) -> list[str]:
    config = ChunkingConfig(chunk_size=chunk_size, chunk_overlap=chunk_overlap, strategy="recursive", **_safe_kwargs(kwargs))
    return [c.content for c in chunk_text([(text, None, None)], config)]


def paragraph_chunk(text: str, chunk_size: int = 1000, chunk_overlap: int = 0, **kwargs: Any) -> list[str]:
    config = ChunkingConfig(chunk_size=chunk_size, chunk_overlap=chunk_overlap, strategy="paragraph", **_safe_kwargs(kwargs))
    return [c.content for c in chunk_text([(text, None, None)], config)]


def sentence_chunk(text: str, chunk_size: int = 1000, chunk_overlap: int = 0, **kwargs: Any) -> list[str]:
    config = ChunkingConfig(chunk_size=chunk_size, chunk_overlap=chunk_overlap, strategy="sentence", **_safe_kwargs(kwargs))
    return [c.content for c in chunk_text([(text, None, None)], config)]


def heading_aware_chunk(text: str, chunk_size: int = 1000, chunk_overlap: int = 0, **kwargs: Any) -> list[str]:
    config = ChunkingConfig(chunk_size=chunk_size, chunk_overlap=chunk_overlap, strategy="heading", **_safe_kwargs(kwargs))
    return [c.content for c in chunk_text([(text, None, None)], config)]


def semantic_chunk(text: str, chunk_size: int = 1000, chunk_overlap: int = 0, **kwargs: Any) -> list[str]:
    config = ChunkingConfig(chunk_size=chunk_size, chunk_overlap=chunk_overlap, strategy="semantic", **_safe_kwargs(kwargs))
    return [c.content for c in chunk_text([(text, None, None)], config)]


def parent_child_chunk(text: str, chunk_size: int = 1000, chunk_overlap: int = 0, **kwargs: Any) -> list[TextChunk]:
    config = ChunkingConfig(chunk_size=chunk_size, chunk_overlap=chunk_overlap, strategy="parent_child", parent_child=True, **_safe_kwargs(kwargs))
    return chunk_text([(text, None, None)], config)


def _safe_kwargs(kwargs: dict[str, Any]) -> dict[str, Any]:
    allowed = {
        "min_chunk_chars",
        "min_chunk_size",
        "max_chunks_per_document",
        "separators",
        "language",
        "document_id",
        "organization_id",
        "workspace_id",
        "document_version",
        "deterministic_ids",
    }
    return {key: value for key, value in kwargs.items() if key in allowed}


# Aliases for naming variants
chunk_fixed_size = fixed_size_chunks = fixed_size_chunk = fixed_chunks = fixed_size_chunk
chunk_recursive = recursive_chunks = recursive_character_chunks = recursive_character_chunk = recursive_character_chunk
chunk_paragraphs = paragraph_chunks = paragraph_chunks = paragraph_chunk
chunk_sentences = sentence_chunks = sentence_chunks = sentence_chunk
chunk_heading_aware = heading_chunks = heading_aware_chunks = heading_aware_chunk
chunk_semantic = semantic_chunks = semantic_chunks = semantic_chunk
create_parent_child_chunks = parent_child_chunks = parent_child_chunk


class BaseChunker:
    def __init__(self, config: ChunkingConfig | None = None, **kwargs: Any) -> None:
        self.config = config or ChunkingConfig(**kwargs)

    def split_text(self, text: str) -> list[str]:
        return [chunk.content for chunk in chunk_text([(text, None, None)], self.config)]

    def chunk(self, sections, config: ChunkingConfig | None = None):
        return chunk_text(sections, config or self.config)


class FixedChunker(BaseChunker):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("strategy", "fixed")
        super().__init__(*args, **kwargs)


class FixedSizeChunker(BaseChunker):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("strategy", "fixed")
        super().__init__(*args, **kwargs)


class RecursiveChunker(BaseChunker):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("strategy", "recursive")
        super().__init__(*args, **kwargs)


class RecursiveCharacterChunker(RecursiveChunker):
    pass


class RecursiveTextSplitter(RecursiveCharacterChunker):
    pass


class ParagraphChunker(BaseChunker):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("strategy", "paragraph")
        super().__init__(*args, **kwargs)


class SentenceChunker(BaseChunker):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("strategy", "sentence")
        super().__init__(*args, **kwargs)


class HeadingAwareChunker(BaseChunker):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("strategy", "heading")
        super().__init__(*args, **kwargs)


class SemanticChunker(BaseChunker):
    """Semantic chunking interface without embedding generation."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("strategy", "semantic")
        super().__init__(*args, **kwargs)

    def similarity(self, left: str, right: str) -> float | None:
        return None


class SemanticChunkingInterface(SemanticChunker):
    pass


class ParentChildChunker(BaseChunker):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("strategy", "parent_child")
        kwargs.setdefault("parent_child", True)
        super().__init__(*args, **kwargs)


__all__ = [
    "BaseChunker",
    "ChunkingConfig",
    "ChunkingStrategy",
    "FixedChunker",
    "FixedSizeChunker",
    "HeadingAwareChunker",
    "ParagraphChunker",
    "ParentChildChunker",
    "RecursiveCharacterChunker",
    "RecursiveChunker",
    "RecursiveTextSplitter",
    "SemanticChunker",
    "SemanticChunkingInterface",
    "SentenceChunker",
    "TextChunk",
    "chunk_fixed_size",
    "chunk_heading_aware",
    "chunk_paragraphs",
    "chunk_recursive",
    "chunk_semantic",
    "chunk_sentences",
    "chunk_text",
    "clean_text",
    "create_parent_child_chunks",
    "fixed_size_chunk",
    "heading_aware_chunk",
    "make_chunk_id",
    "paragraph_chunk",
    "parent_child_chunk",
    "recursive_character_chunk",
    "semantic_chunk",
    "sentence_chunk",
]
