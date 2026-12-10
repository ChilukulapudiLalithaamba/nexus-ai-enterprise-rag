"""Hybrid retrieval: dense + sparse, fused with Reciprocal Rank Fusion."""

from __future__ import annotations

import asyncio

from retrieval_service.application.interfaces import (
    Retriever,
    SearchHit,
    SearchQuery,
    reciprocal_rank_fusion,
)


class HybridRetriever:
    """Runs both retrievers and fuses their ranked lists."""

    name = "hybrid_rrf"

    def __init__(
        self,
        dense: Retriever,
        sparse: Retriever,
        *,
        rrf_k: int = 60,
        candidate_multiplier: int = 4,
    ) -> None:
        self._dense = dense
        self._sparse = sparse
        self._rrf_k = rrf_k
        self._candidate_multiplier = max(1, candidate_multiplier)

    async def retrieve(self, query: SearchQuery, *, limit: int) -> list[SearchHit]:
        candidate_limit = max(limit * self._candidate_multiplier, limit)
        dense_hits, sparse_hits = await asyncio.gather(
            self._dense.retrieve(query, limit=candidate_limit),
            self._sparse.retrieve(query, limit=candidate_limit),
        )
        dense_tagged = [hit.with_scores(dense_score=hit.score) for hit in dense_hits]
        sparse_tagged = [hit.with_scores(sparse_score=hit.score) for hit in sparse_hits]
        return reciprocal_rank_fusion(
            [dense_tagged, sparse_tagged], k=self._rrf_k, top_k=limit
        )


__all__ = ["HybridRetriever"]
