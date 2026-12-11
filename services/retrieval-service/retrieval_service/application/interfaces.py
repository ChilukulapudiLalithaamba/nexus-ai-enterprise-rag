"""Provider-independent retrieval interfaces and Reciprocal Rank Fusion."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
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
    terms: tuple[str, ...] = ()
    phrases: tuple[str, ...] = ()
    min_dense_score: float | None = None
    candidate_limit: int | None = None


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
    # Phase 4 additions: provenance, hierarchy and ranking detail.
    document_version: int | None = None
    parent_chunk_id: UUID | None = None
    section_heading: str | None = None
    is_parent: bool = False
    retrieval_method: str | None = None
    rrf_score: float | None = None
    final_rank: int | None = None
    uploaded_at: datetime | None = None
    version_created_at: datetime | None = None
    file_modified_at: str | None = None
    parent_content: str | None = None

    def with_parent(
        self, *, parent_id: UUID | None, parent_content: str | None
    ) -> SearchHit:
        """Attach parent context, keeping the child score and text."""
        metadata = dict(self.metadata)
        metadata["parent_chunk_id"] = str(parent_id) if parent_id else None
        metadata["parent_expanded"] = bool(parent_content)
        return replace(self, parent_content=parent_content, metadata=metadata)

    def with_scores(
        self,
        *,
        score: float | None = None,
        dense_score: float | None = None,
        sparse_score: float | None = None,
        rerank_score: float | None = None,
        rrf_score: float | None = None,
        final_rank: int | None = None,
        retrieval_method: str | None = None,
    ) -> SearchHit:
        return replace(
            self,
            score=self.score if score is None else score,
            dense_score=self.dense_score if dense_score is None else dense_score,
            sparse_score=self.sparse_score if sparse_score is None else sparse_score,
            rerank_score=self.rerank_score if rerank_score is None else rerank_score,
            rrf_score=self.rrf_score if rrf_score is None else rrf_score,
            final_rank=self.final_rank if final_rank is None else final_rank,
            retrieval_method=self.retrieval_method
            if retrieval_method is None
            else retrieval_method,
        )


class Retriever(Protocol):
    """A single retrieval strategy (dense or lexical)."""

    name: str

    async def retrieve(self, query: SearchQuery, *, limit: int) -> list[SearchHit]: ...


class Reranker(Protocol):
    name: str

    async def rerank(
        self, query: str, hits: list[SearchHit], *, top_k: int
    ) -> list[SearchHit]: ...


def reciprocal_rank_fusion(
    result_sets: list[list[SearchHit]],
    *,
    k: int = 60,
    top_k: int | None = None,
    weights: list[float] | None = None,
) -> list[SearchHit]:
    """Fuse ranked lists: ``score = Σ weight_i / (k + rank_i)``.

    Each input list must already be sorted best-first. A chunk missing from one
    list simply contributes nothing for that list, which is the correct RRF
    behaviour. Chunks that appear in several lists keep the best dense/sparse
    score seen and accumulate one contribution per list.
    """
    if k < 1:
        raise ValueError("RRF k must be >= 1")
    if weights is not None and len(weights) != len(result_sets):
        raise ValueError("weights must match the number of result lists")

    contributions: dict[UUID, tuple[float, SearchHit]] = {}
    for position, results in enumerate(result_sets):
        weight = 1.0 if weights is None else max(0.0, float(weights[position]))
        if weight == 0.0:
            continue
        for rank, hit in enumerate(results, start=1):
            contribution = weight / (k + rank)
            existing = contributions.get(hit.chunk_id)
            if existing is None:
                contributions[hit.chunk_id] = (
                    contribution,
                    hit.with_scores(rrf_score=round(contribution, 6)),
                )
                continue
            total, previous = existing
            merged = previous.with_scores(
                dense_score=previous.dense_score
                if previous.dense_score is not None
                else hit.dense_score,
                sparse_score=previous.sparse_score
                if previous.sparse_score is not None
                else hit.sparse_score,
                retrieval_method=(
                    previous.retrieval_method
                    if previous.retrieval_method == hit.retrieval_method
                    else "hybrid_rrf"
                ),
            )
            contributions[hit.chunk_id] = (
                total + contribution,
                merged.with_scores(rrf_score=round(total + contribution, 6)),
            )

    ordered = sorted(
        contributions.values(),
        key=lambda item: (-item[0], item[1].document_title, item[1].ordinal),
    )
    hits = [
        hit.with_scores(score=round(total, 6), rrf_score=round(total, 6))
        for total, hit in ordered
    ]
    return hits[:top_k] if top_k is not None else hits


__all__ = [
    "Reranker",
    "Retriever",
    "SearchHit",
    "SearchQuery",
    "reciprocal_rank_fusion",
]
