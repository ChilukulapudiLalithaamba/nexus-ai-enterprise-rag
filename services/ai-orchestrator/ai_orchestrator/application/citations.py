"""Citation extraction and verbatim quote selection.

A quote must be a real substring of the cited chunk. The answer can never point
at text that is not in the source.
"""

from __future__ import annotations

import re

from nexus_contracts.chat import Citation

from ai_orchestrator.application.context import AssembledContext, ContextItem

MARKER_PATTERN = re.compile(r"\[(\d{1,2})\]")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_WORD = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    ["a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have", "in", "is", "it", "its", "of", "on", "or", "that", "the", "to", "was", "were", "what", "when", "where", "which", "who", "why", "will", "with"]
)
MAX_QUOTE_CHARS = 400


def extract_markers(answer: str) -> list[int]:
    """Return markers in first-appearance order, without duplicates."""
    seen: list[int] = []
    for match in MARKER_PATTERN.finditer(answer):
        marker = int(match.group(1))
        if marker not in seen:
            seen.append(marker)
    return seen


def strip_markers(answer: str) -> str:
    return MARKER_PATTERN.sub("", answer).strip()


def _terms(text: str) -> set[str]:
    return {
        word for word in _WORD.findall(text.lower()) if word not in _STOPWORDS and len(word) > 2
    }


def select_quote(item: ContextItem, answer: str) -> str:
    """Pick the source sentence that best supports *answer* (always verbatim)."""
    content = item.hit.content.strip()
    if len(content) <= MAX_QUOTE_CHARS:
        return content

    answer_terms = _terms(strip_markers(answer))
    best_sentence = ""
    best_overlap = -1
    for sentence in _SENTENCE_SPLIT.split(content):
        candidate = sentence.strip()
        if len(candidate) < 20:
            continue
        overlap = len(_terms(candidate) & answer_terms)
        if overlap > best_overlap:
            best_overlap = overlap
            best_sentence = candidate
    quote = best_sentence or content
    return quote[:MAX_QUOTE_CHARS].strip()


def build_citations(answer: str, context: AssembledContext) -> list[Citation]:
    """Build citations for every marker that maps to a real source."""
    by_marker = context.by_marker()
    citations: list[Citation] = []
    for marker in extract_markers(answer):
        item = by_marker.get(marker)
        if item is None:
            continue
        citations.append(
            Citation(
                chunk_id=item.hit.chunk_id,
                document_id=item.hit.document_id,
                document_title=item.hit.document_title,
                page_number=item.hit.page_number,
                ordinal=item.hit.ordinal,
                quote=select_quote(item, answer),
                score=round(item.hit.score, 6),
            )
        )
    return citations


def invalid_markers(answer: str, context: AssembledContext) -> list[int]:
    valid = set(context.by_marker())
    return [marker for marker in extract_markers(answer) if marker not in valid]


__all__ = [
    "MARKER_PATTERN",
    "MAX_QUOTE_CHARS",
    "build_citations",
    "extract_markers",
    "invalid_markers",
    "select_quote",
    "strip_markers",
]
