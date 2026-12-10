"""Provider-independent retrieval interfaces and Reciprocal Rank Fusion."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol
from uuid import UUID

from nexus_contracts.retrieval import RetrievalFilters


@dataclass(frozen=True)
class SearchQuery:
    text: str
    organization_id: UUID
    workspace_id: UUID
    top_k: int = 8
    filters: RetrievalFilters = field(default_factory=RetrievalFilters)


@dataclass(frozen=True)
class SearchHit:
    chunk_id: UUID
    document_id: UUID
    document_title: str
    content: str
    ordinal: int
    score: float
    page_number: int | None = None
    dense_score: float | None = None
    sparse_score: float | None = None
    rerank_score: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def with_scores(
        self,
        *,
        score: float | None = None,
        dense_score: float | None = None,
        sparse_score: float | None = None,
        rerank_score: float | None = None,
    ) -> SearchHit:
        return SearchHit(
            chunk_id=self.chunk_id,
            document_id=self.document_id,
            document_title=self.document_title,
            content=self.content,
            ordinal=self.ordinal,
            page_number=self.page_number,
            score=self.score if score is None else score,
            dense_score=self.dense_score if dense_score is None else dense_score,
            sparse_score=self.sparse_score if sparse_score is None else sparse_score,
            rerank_score=self.rerank_score if rerank_score is None else rerank_score,
            metadata=self.metadata,
        )


class Retriever(Protocol):
    """A single retrieval strategy (dense or sparse)."""

    name: str

    async def retrieve(self, query: SearchQuery, *, limit: int) -> list[SearchHit]: ...


class Reranker(Protocol):
    name: str

    async def rerank(
        self, query: str, hits: list[SearchHit], *, top_k: int
    ) -> list[SearchHit]: ...


def reciprocal_rank_fusion(
    result_sets: list[list[SearchHit]], *, k: int = 60, top_k: int | None = None
) -> list[SearchHit]:
    """Fuse ranked lists: ``score = Σ 1 / (k + rank)``.

    Each input list must already be sorted best-first. Chunks that appear in more
    than one list are merged, keeping the highest dense/sparse scores.
    """
    if k < 1:
        raise ValueError("RRF k must be >= 1")

    fused: dict[UUID, tuple[float, SearchHit]] = {}
    for results in result_sets:
        for rank, hit in enumerate(results, start=1):
            contribution = 1.0 / (k + rank)
            existing = fused.get(hit.chunk_id)
            if existing is None:
                fused[hit.chunk_id] = (contribution, hit)
                continue
            total, previous = existing
            merged = previous.with_scores(
                dense_score=previous.dense_score if previous.dense_score is not None else hit.dense_score,
                sparse_score=previous.sparse_score
                if previous.sparse_score is not None
                else hit.sparse_score,
            )
            fused[hit.chunk_id] = (total + contribution, merged)

    ordered = sorted(
        fused.values(), key=lambda item: (-item[0], item[1].document_title, item[1].ordinal)
    )
    hits = [hit.with_scores(score=round(total, 6)) for total, hit in ordered]
    return hits[:top_k] if top_k is not None else hits


__all__ = [
    "Reranker",
    "Retriever",
    "SearchHit",
    "SearchQuery",
    "reciprocal_rank_fusion",
]
