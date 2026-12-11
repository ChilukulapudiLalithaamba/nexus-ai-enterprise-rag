"""Result deduplication and diversification.

Two different problems:

* the same text can arrive twice (overlapping chunks, or a child and its parent),
* one large document can fill the whole result list.

Both are solved here, before reranking, so the reranker sees a diverse pool.
"""

from __future__ import annotations

import re

from retrieval_service.application.interfaces import SearchHit

_WHITESPACE = re.compile(r"\s+")


def content_fingerprint(text: str, *, limit: int = 4000) -> str:
    """Normalized text used to recognise identical chunks.

    The default limit is deliberately large: a child chunk is usually a prefix of
    its parent, so a short prefix would wrongly classify them as duplicates.
    """
    return _WHITESPACE.sub(" ", (text or "").lower()).strip()[:limit]


def deduplicate_content(
    hits: list[SearchHit], *, key: str | None = None
) -> list[SearchHit]:
    """Keep the best-ranked hit for each distinct text (or explicit key).

    A parent and its child can carry identical text when the whole document fits
    in one parent. They are different units with different roles, so the
    fingerprint includes that role and both survive deduplication.
    """
    seen: set[str] = set()
    unique: list[SearchHit] = []
    for hit in hits:
        fingerprint = key or content_fingerprint(hit.content)
        role = "parent" if hit.is_parent else "child"
        lookup = f"{role}:{fingerprint}"
        if lookup in seen:
            continue
        seen.add(lookup)
        unique.append(hit)
    return unique


def diversify_hits(
    hits: list[SearchHit],
    *,
    max_per_document: int = 2,
    limit: int,
) -> list[SearchHit]:
    """Cap each document's share without discarding spare evidence.

    Phase 1 takes at most ``max_per_document`` hits per document in ranked order.
    Phase 2 fills any remaining slots with the overflow, still in ranked order,
    so a small corpus never returns fewer results than it has.
    """
    if max_per_document < 1:
        raise ValueError("max_per_document must be >= 1")
    if limit < 1:
        return []

    selected: list[SearchHit] = []
    overflow: list[SearchHit] = []
    counts: dict[object, int] = {}
    for hit in hits:
        used = counts.get(hit.document_id, 0)
        if used >= max_per_document:
            overflow.append(hit)
            continue
        selected.append(hit)
        counts[hit.document_id] = used + 1
        if len(selected) >= limit:
            return selected
    for hit in overflow:
        if len(selected) >= limit:
            break
        selected.append(hit)
    return selected


def group_by_document(hits: list[SearchHit]) -> dict[object, list[SearchHit]]:
    """Group hits by document, preserving the ranked order of first appearance."""
    grouped: dict[object, list[SearchHit]] = {}
    for hit in hits:
        grouped.setdefault(hit.document_id, []).append(hit)
    return grouped


__all__ = [
    "content_fingerprint",
    "deduplicate_content",
    "diversify_hits",
    "group_by_document",
]
