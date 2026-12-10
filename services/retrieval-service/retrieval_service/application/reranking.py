"""Reranking interfaces.

``NoOpReranker`` keeps the fused order. ``LexicalReranker`` re-scores with query
term coverage and is CPU-only and deterministic. A cross-encoder reranker
(``bge-reranker-base``, ~280 MB) can be plugged in behind the same protocol
without touching call sites.
"""

from __future__ import annotations

import re

from retrieval_service.application.interfaces import SearchHit

_WORD = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    ["a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have", "in", "is", "it", "of", "on", "or", "that", "the", "to", "was", "were", "what", "when", "where", "which", "who", "why", "with"]
)


def _terms(text: str) -> set[str]:
    return {word for word in _WORD.findall(text.lower()) if word not in _STOPWORDS}


class NoOpReranker:
    name = "none"

    async def rerank(self, query: str, hits: list[SearchHit], *, top_k: int) -> list[SearchHit]:
        return hits[:top_k]


class LexicalReranker:
    """Blend of query-term coverage and the original retrieval score."""

    name = "lexical_coverage"

    def __init__(self, *, score_weight: float = 0.35) -> None:
        if not 0.0 <= score_weight <= 1.0:
            raise ValueError("score_weight must be between 0 and 1")
        self._score_weight = score_weight

    async def rerank(self, query: str, hits: list[SearchHit], *, top_k: int) -> list[SearchHit]:
        query_terms = _terms(query)
        if not query_terms or not hits:
            return hits[:top_k]

        best_raw = max(hit.score for hit in hits) or 1.0
        rescored: list[SearchHit] = []
        for hit in hits:
            coverage = len(_terms(hit.content) & query_terms) / len(query_terms)
            raw = (hit.score / best_raw) if best_raw > 0 else 0.0
            blended = round(
                (1 - self._score_weight) * coverage + self._score_weight * raw, 6
            )
            rescored.append(hit.with_scores(score=blended, rerank_score=blended))

        rescored.sort(key=lambda item: (-item.score, item.document_title, item.ordinal))
        return rescored[:top_k]


__all__ = ["LexicalReranker", "NoOpReranker"]
