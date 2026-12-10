"""Text cleaning and chunking.

Chunking is sentence-aware: paragraphs are packed up to ``chunk_size``
characters and long paragraphs are split on sentence boundaries with a
configurable overlap. Defaults (1000/150/80) keep a chunk well under the context
window of small CPU models while preserving enough context to answer questions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from nexus_ai_core.tokens import count_tokens
from nexus_common.exceptions import ValidationError

_WHITESPACE = re.compile(r"[ \t\u00a0]+")
_MULTI_NEWLINE = re.compile(r"\n{3,}")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\"'\[])")
_HEADER_FOOTER = re.compile(r"^\s*(page\s+\d+(\s+of\s+\d+)?|\d{1,4})\s*$", re.IGNORECASE)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass(frozen=True)
class ChunkingConfig:
    chunk_size: int = 1000
    chunk_overlap: int = 150
    min_chunk_chars: int = 80
    max_chunks_per_document: int = 5000

    def __post_init__(self) -> None:
        if self.chunk_size < 200:
            raise ValueError("chunk_size must be at least 200 characters")
        if self.chunk_size > 8000:
            raise ValueError("chunk_size must be at most 8000 characters")
        if self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be >= 0 and smaller than chunk_size")
        if self.min_chunk_chars < 0:
            raise ValueError("min_chunk_chars must be >= 0")


@dataclass(frozen=True)
class TextChunk:
    ordinal: int
    content: str
    token_count: int
    char_count: int
    page_number: int | None = None
    section: str | None = None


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


def chunk_text(
    sections: list[tuple[str, int | None, str | None]],
    config: ChunkingConfig | None = None,
) -> list[TextChunk]:
    """Chunk ``(text, page_number, section)`` tuples into ordered chunks.

    Consecutive sections are never merged (page provenance must stay exact).
    """
    settings = config or ChunkingConfig()
    chunks: list[TextChunk] = []
    ordinal = 0

    for raw_text, page_number, section in sections:
        text = clean_text(raw_text)
        if not text:
            continue
        paragraphs = [paragraph.strip() for paragraph in text.split("\n\n") if paragraph.strip()]
        units: list[str] = []
        for paragraph in paragraphs:
            if len(paragraph) <= settings.chunk_size:
                units.append(paragraph)
                continue
            sentence_units: list[str] = []
            for sentence in _split_sentences(paragraph):
                sentence_units.extend(_hard_split(sentence, settings.chunk_size))
            units.extend(sentence_units)

        for content in _pack(units, settings):
            stripped = content.strip()
            if len(stripped) < settings.min_chunk_chars and chunks:
                # Too small to be useful on its own: append to the previous
                # chunk when it stays inside the size budget.
                previous = chunks[-1]
                merged = f"{previous.content}\n{stripped}"
                if len(merged) <= settings.chunk_size + settings.chunk_overlap:
                    chunks[-1] = TextChunk(
                        ordinal=previous.ordinal,
                        content=merged,
                        token_count=count_tokens(merged),
                        char_count=len(merged),
                        page_number=previous.page_number,
                        section=previous.section,
                    )
                    continue
            if len(stripped) < settings.min_chunk_chars:
                continue
            chunks.append(
                TextChunk(
                    ordinal=ordinal,
                    content=stripped,
                    token_count=count_tokens(stripped),
                    char_count=len(stripped),
                    page_number=page_number,
                    section=section,
                )
            )
            ordinal += 1

    if len(chunks) > settings.max_chunks_per_document:
        raise ValidationError(
            f"The document produced {len(chunks)} chunks, above the limit of "
            f"{settings.max_chunks_per_document}.",
            code="too_many_chunks",
        )
    return chunks


__all__ = ["ChunkingConfig", "TextChunk", "chunk_text", "clean_text"]
