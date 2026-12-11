"""The retrieval engine: preprocessing → candidates → fusion → rerank → format.

Every stage is a separate, testable component. This module only sequences them,
measures them and builds the response. It never embeds tenant identifiers from a
request body; the caller passes the authenticated organization and workspace.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from nexus_common.db.session import Database
from nexus_common.exceptions import ValidationError
from nexus_contracts.retrieval import (
    STRATEGY_ALIASES,
    RetrievalFilters,
    RetrievalTimings,
    RetrievedChunk,
    SearchResponse,
)
from nexus_observability.logging import get_logger
from nexus_observability.metrics import Metrics, NoOpMetrics

from retrieval_service.application.bm25 import extract_phrases, query_terms
from retrieval_service.application.diversify import deduplicate_content, diversify_hits
from retrieval_service.application.expand import expand_parents
from retrieval_service.application.explain import explain_hit
from retrieval_service.application.filters import applied_filters
from retrieval_service.application.interfaces import (
    Reranker,
    Retriever,
    SearchHit,
    SearchQuery,
    reciprocal_rank_fusion,
)
from retrieval_service.application.query import (
    ExpansionHook,
    QueryPreprocessor,
    expand_with_hook,
)

logger = get_logger(__name__)

KNOWN_STRATEGIES: tuple[str, ...] = ("hybrid", "semantic_only", "lexical_only")


@dataclass(frozen=True)
class RetrievalConfig:
    rrf_k: int = 60
    dense_weight: float = 1.0
    lexical_weight: float = 1.0
    candidate_multiplier: int = 4
    candidate_limit: int = 2000
    max_queries: int = 4
    max_per_document: int = 2
    max_parent_chars: int = 4000
    rerank_top_n: int = 20

    def __post_init__(self) -> None:
        if self.rrf_k < 1:
            raise ValueError("rrf_k must be >= 1")
        if self.dense_weight < 0 or self.lexical_weight < 0:
            raise ValueError("retrieval weights must not be negative")
        if self.dense_weight == 0 and self.lexical_weight == 0:
            raise ValueError("at least one retrieval weight must be positive")
        if self.candidate_multiplier < 1:
            raise ValueError("candidate_multiplier must be >= 1")
        if self.candidate_limit < 1:
            raise ValueError("candidate_limit must be >= 1")
        if self.max_queries < 1:
            raise ValueError("max_queries must be >= 1")
        if self.max_per_document < 1:
            raise ValueError("max_per_document must be >= 1")
        if self.max_parent_chars < 1:
            raise ValueError("max_parent_chars must be >= 1")
        if self.rerank_top_n < 1:
            raise ValueError("rerank_top_n must be >= 1")


class RetrievalEngine:
    def __init__(
        self,
        database: Database,
        dense: Retriever,
        lexical: Retriever,
        *,
        config: RetrievalConfig | None = None,
        preprocessor: QueryPreprocessor | None = None,
        reranker: Reranker | None = None,
        metrics: Metrics | None = None,
        expansion_hook: ExpansionHook | None = None,
    ) -> None:
        self._database = database
        self._dense = dense
        self._lexical = lexical
        self._config = config or RetrievalConfig()
        self._preprocessor = preprocessor or QueryPreprocessor(
            max_queries=self._config.max_queries
        )
        self._reranker = reranker
        self._metrics: Metrics = metrics or NoOpMetrics()
        self._expansion_hook = expansion_hook

    @property
    def config(self) -> RetrievalConfig:
        return self._config

    @property
    def backend(self) -> str:
        return f"{self._dense.name}+{self._lexical.name}"

    @property
    def reranker(self) -> Reranker | None:
        return self._reranker

    @property
    def reranker_name(self) -> str:
        return self._reranker.name if self._reranker is not None else "none"

    async def search(
        self,
        *,
        query: str,
        organization_id: UUID,
        workspace_id: UUID,
        top_k: int = 8,
        strategy: str = "hybrid",
        filters: RetrievalFilters | None = None,
        rerank: bool = False,
        rerank_top_n: int | None = None,
        min_score: float | None = None,
        multi_query: bool = False,
        expand_parents: bool = False,
        diversify: bool = True,
        max_per_document: int | None = None,
        candidate_limit: int | None = None,
    ) -> SearchResponse:
        started = time.perf_counter()
        filters = filters or RetrievalFilters()
        strategy_name = self._normalise_strategy(strategy)
        timings = RetrievalTimings()
        warnings: list[str] = []

        pre_started = time.perf_counter()
        prepared = self._preprocessor.prepare(query)
        queries = self._preprocessor.build_queries(prepared, expand=multi_query)
        if multi_query and self._expansion_hook is not None:
            extra = await expand_with_hook(
                self._expansion_hook,
                prepared,
                limit=max(1, self._config.max_queries - len(queries)),
            )
            queries = list(dict.fromkeys([*queries, *extra]))[: self._config.max_queries]
        timings.preprocessing_ms = self._ms(pre_started)

        limit = min(
            candidate_limit or self._config.candidate_limit, self._config.candidate_limit
        )
        per_query_limit = max(limit, top_k * self._config.candidate_multiplier)
        search_queries = [
            SearchQuery(
                text=text,
                organization_id=organization_id,
                workspace_id=workspace_id,
                top_k=top_k,
                filters=filters,
                terms=tuple(query_terms(text)),
                phrases=tuple(extract_phrases(text)),
                min_dense_score=min_score,
            )
            for text in queries
        ]

        uses_dense = strategy_name in ("hybrid", "semantic_only")
        uses_lexical = strategy_name in ("hybrid", "lexical_only")

        dense_lists: list[list[SearchHit]] = []
        lexical_lists: list[list[SearchHit]] = []
        dense_task = (
            asyncio.gather(
                *[self._dense.retrieve(item, limit=per_query_limit) for item in search_queries]
            )
            if uses_dense
            else None
        )
        lexical_task = (
            asyncio.gather(
                *[self._lexical.retrieve(item, limit=per_query_limit) for item in search_queries]
            )
            if uses_lexical
            else None
        )

        if dense_task is not None:
            dense_started = time.perf_counter()
            try:
                dense_lists = list(await dense_task)
            except Exception as exc:
                if strategy_name == "semantic_only":
                    raise
                warnings.append(f"dense_retrieval_failed: {type(exc).__name__}")
                logger.warning(
                    "dense retrieval failed",
                    extra={"error_type": type(exc).__name__, "workspace_id": str(workspace_id)},
                )
            timings.dense_ms = self._ms(dense_started)

        if lexical_task is not None:
            lexical_started = time.perf_counter()
            try:
                lexical_lists = list(await lexical_task)
            except Exception as exc:
                if strategy_name == "lexical_only":
                    raise
                warnings.append(f"lexical_retrieval_failed: {type(exc).__name__}")
                logger.warning(
                    "lexical retrieval failed",
                    extra={"error_type": type(exc).__name__, "workspace_id": str(workspace_id)},
                )
            timings.lexical_ms = self._ms(lexical_started)

        candidate_counts = {
            "dense": sum(len(hits) for hits in dense_lists),
            "lexical": sum(len(hits) for hits in lexical_lists),
        }

        fusion_started = time.perf_counter()
        lists = dense_lists + lexical_lists
        weights = [self._config.dense_weight] * len(dense_lists) + [
            self._config.lexical_weight
        ] * len(lexical_lists)
        if not lists:
            fused: list[SearchHit] = []
        elif len(lists) == 1:
            fused = list(lists[0])
        else:
            fused = reciprocal_rank_fusion(
                lists, k=self._config.rrf_k, weights=weights
            )
        fused = deduplicate_content(fused)
        if min_score is not None and strategy_name == "semantic_only":
            fused = [hit for hit in fused if hit.score >= min_score]
        candidate_counts["fused"] = len(fused)
        timings.fusion_ms = self._ms(fusion_started)

        pool_limit = min(
            len(fused),
            max(top_k, (rerank_top_n or self._config.rerank_top_n) if rerank else top_k),
        )
        if diversify:
            fused = diversify_hits(
                fused,
                max_per_document=max_per_document or self._config.max_per_document,
                limit=pool_limit,
            )
        else:
            fused = fused[:pool_limit]

        if expand_parents and fused:
            expansion_started = time.perf_counter()
            fused = await self._expand(fused, organization_id, workspace_id)
            timings.expansion_ms = self._ms(expansion_started)

        reranked = False
        if rerank and self._reranker is not None and fused:
            rerank_started = time.perf_counter()
            try:
                reranked_hits = await self._reranker.rerank(
                    prepared.normalized, fused, top_k=len(fused)
                )
                if reranked_hits:
                    seen = {hit.chunk_id for hit in reranked_hits}
                    fused = reranked_hits + [hit for hit in fused if hit.chunk_id not in seen]
                    # A no-op reranker changes nothing; only claim reranking when
                    # the reranker actually produced its own score.
                    reranked = any(hit.rerank_score is not None for hit in reranked_hits)
                else:
                    warnings.append("reranker_threshold_filtered_all")
                    fused = []
            except Exception as exc:
                warnings.append(f"reranker_unavailable: {type(exc).__name__}")
                logger.warning(
                    "reranker failed; keeping fused order",
                    extra={"reranker": self.reranker_name, "error_type": type(exc).__name__},
                )
            timings.rerank_ms = self._ms(rerank_started)
            self._metrics.observe(
                "retrieval_rerank_duration_seconds", timings.rerank_ms / 1000
            )

        final_hits = fused[:top_k]
        filters_payload = applied_filters(filters)
        results = [
            self._to_contract(
                hit,
                rank=rank,
                strategy=strategy_name,
                reranked=reranked,
                filters=filters_payload,
            )
            for rank, hit in enumerate(final_hits, start=1)
        ]
        candidate_counts["final"] = len(results)

        total_ms = self._ms(started)
        timings.total_ms = total_ms
        latency_ms = round(total_ms, 2)

        self._metrics.increment(
            "retrieval_requests_total", labels={"strategy": strategy_name}
        )
        self._metrics.observe(
            "retrieval_duration_seconds", total_ms / 1000, labels={"strategy": strategy_name}
        )
        self._metrics.observe(
            "retrieval_candidates", float(candidate_counts.get("fused", 0))
        )
        self._metrics.observe("retrieval_results", float(len(results)))
        if not results:
            self._metrics.increment(
                "retrieval_empty_results_total", labels={"strategy": strategy_name}
            )

        logger.info(
            "retrieval executed",
            extra={
                "strategy": strategy_name,
                "top_k": top_k,
                "queries": len(queries),
                "dense_candidates": candidate_counts["dense"],
                "lexical_candidates": candidate_counts["lexical"],
                "results": len(results),
                "reranked": reranked,
                "latency_ms": latency_ms,
                "workspace_id": str(workspace_id),
            },
        )

        return SearchResponse(
            query=prepared.normalized,
            original_query=query.strip(),
            processed_query=prepared.normalized,
            strategy=strategy_name,  # type: ignore[arg-type]
            results=results,
            latency_ms=latency_ms,
            queries=queries,
            query_expansions=queries[1:],
            timings=timings,
            candidate_counts=candidate_counts,
            applied_filters=filters_payload,
            reranked=reranked,
            warnings=warnings,
            stats={
                "backend": self.backend,
                "strategy": strategy_name,
                "reranker": self.reranker_name if rerank else None,
                "dense_weight": self._config.dense_weight,
                "lexical_weight": self._config.lexical_weight,
                "rrf_k": self._config.rrf_k,
                "candidate_multiplier": self._config.candidate_multiplier,
                "parent_expansion": expand_parents,
                "diversified": diversify,
                "queries": len(queries),
                "multi_query": multi_query,
                "candidate_limit": limit,
            },
        )

    # ---------------------------------------------------------------- helpers
    def _normalise_strategy(self, strategy: str) -> str:
        normalized = STRATEGY_ALIASES.get(str(strategy), str(strategy))
        if normalized not in KNOWN_STRATEGIES:
            raise ValidationError(
                "Unknown retrieval strategy.",
                code="unknown_retrieval_strategy",
                details={"strategy": strategy, "supported": list(KNOWN_STRATEGIES)},
            )
        return normalized

    async def _expand(
        self,
        hits: list[SearchHit],
        organization_id: UUID,
        workspace_id: UUID,
    ) -> list[SearchHit]:
        return await expand_parents(
            self._database,
            hits,
            organization_id=organization_id,
            workspace_id=workspace_id,
            max_parent_chars=self._config.max_parent_chars,
        )

    def _to_contract(
        self,
        hit: SearchHit,
        *,
        rank: int,
        strategy: str,
        reranked: bool,
        filters: dict[str, Any],
    ) -> RetrievedChunk:
        return RetrievedChunk(
            chunk_id=hit.chunk_id,
            document_id=hit.document_id,
            document_title=hit.document_title,
            content=hit.content,
            score=round(hit.score, 6),
            ordinal=hit.ordinal,
            page_number=hit.page_number,
            document_version=hit.document_version,
            parent_chunk_id=hit.parent_chunk_id,
            parent_content=hit.parent_content,
            section_heading=hit.section_heading,
            retrieval_method=hit.retrieval_method,
            dense_score=_round(hit.dense_score),
            sparse_score=_round(hit.sparse_score),
            rrf_score=_round(hit.rrf_score),
            rerank_score=_round(hit.rerank_score),
            final_rank=rank,
            uploaded_at=hit.uploaded_at,
            version_created_at=hit.version_created_at,
            file_modified_at=hit.file_modified_at,
            explanation=explain_hit(
                hit, rank=rank, strategy=strategy, reranked=reranked, filters=filters
            ),
            metadata=hit.metadata,
        )

    @staticmethod
    def _ms(started: float) -> float:
        return round((time.perf_counter() - started) * 1000, 2)


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 6)


__all__ = ["KNOWN_STRATEGIES", "RetrievalConfig", "RetrievalEngine"]
