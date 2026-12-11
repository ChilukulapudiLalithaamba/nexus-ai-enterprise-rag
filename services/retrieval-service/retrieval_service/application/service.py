"""Retrieval application service.

Chooses the backend for the active database dialect, enforces tenant rules and
delegates ranking to :class:`RetrievalEngine`. PostgreSQL uses pgvector + full-text
search with BM25 scoring; SQLite uses the portable fallbacks.
"""

from __future__ import annotations

import asyncio
import time
from uuid import UUID

from document_service.infrastructure.models import Document, DocumentChunk
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_common.db.session import Database
from nexus_common.enums import Permission
from nexus_common.exceptions import ConflictError, ServiceUnavailableError
from nexus_contracts.retrieval import (
    IndexStatus,
    RetrievalFilters,
    RetrievalHealth,
    SearchRequest,
    SearchResponse,
    StrategiesResponse,
    StrategyInfo,
)
from nexus_contracts.retrieval_quality import (
    AnonymizedFeedbackExport,
    FeedbackCreate,
    FeedbackRead,
    RetrievalQualitySummary,
)
from nexus_observability.metrics import Metrics
from nexus_security.tenant import TenantContext

from retrieval_service.application.engine import RetrievalConfig, RetrievalEngine
from retrieval_service.application.interfaces import Reranker, Retriever
from retrieval_service.application.quality import RetrievalQualityService
from retrieval_service.application.query import ExpansionHook, QueryPreprocessor
from retrieval_service.application.reranking import NoOpReranker
from retrieval_service.infrastructure.postgres_retrievers import (
    PostgresDenseRetriever,
    PostgresIndexInspector,
    PostgresLexicalRetriever,
)
from retrieval_service.infrastructure.sqlite_retrievers import (
    SqliteDenseRetriever,
    SqliteLexicalRetriever,
)

STRATEGY_DESCRIPTIONS: tuple[StrategyInfo, ...] = (
    StrategyInfo(
        name="hybrid",
        description="Dense and lexical candidates fused with weighted Reciprocal Rank Fusion.",
        uses_dense=True,
        uses_lexical=True,
        default_rerank=False,
    ),
    StrategyInfo(
        name="semantic_only",
        description="Cosine similarity over stored embeddings only.",
        uses_dense=True,
        uses_lexical=False,
        default_rerank=False,
    ),
    StrategyInfo(
        name="lexical_only",
        description="BM25 over full-text candidates; strongest for codes, names and phrases.",
        uses_dense=False,
        uses_lexical=True,
        default_rerank=False,
    ),
)


class RetrievalService:
    def __init__(
        self,
        database: Database,
        embeddings: EmbeddingProvider,
        *,
        rrf_k: int = 60,
        candidate_multiplier: int = 4,
        reranker: Reranker | None = None,
        dense_weight: float = 1.0,
        lexical_weight: float = 1.0,
        candidate_limit: int = 2000,
        max_queries: int = 4,
        max_per_document: int = 2,
        max_parent_chars: int = 4000,
        rerank_top_n: int = 20,
        metrics: Metrics | None = None,
        expansion_hook: ExpansionHook | None = None,
        preprocessor: QueryPreprocessor | None = None,
        quality: RetrievalQualityService | None = None,
        search_timeout_seconds: float = 10.0,
        hnsw_ef_search: int = 40,
    ) -> None:
        self._database = database
        self._embeddings = embeddings
        self._quality = quality
        self._search_timeout = max(0.1, float(search_timeout_seconds))
        self._dense: Retriever
        self._lexical: Retriever
        if database.dialect == "postgresql":
            self._dense = PostgresDenseRetriever(
                database, embeddings, ef_search=hnsw_ef_search
            )
            self._lexical = PostgresLexicalRetriever(database)
            self._inspector: PostgresIndexInspector | None = PostgresIndexInspector(database)
        else:
            self._dense = SqliteDenseRetriever(database, embeddings)
            self._lexical = SqliteLexicalRetriever(database)
            self._inspector = None
        self._config = RetrievalConfig(
            rrf_k=rrf_k,
            dense_weight=dense_weight,
            lexical_weight=lexical_weight,
            candidate_multiplier=candidate_multiplier,
            candidate_limit=candidate_limit,
            max_queries=max_queries,
            max_per_document=max_per_document,
            max_parent_chars=max_parent_chars,
            rerank_top_n=rerank_top_n,
        )
        self._engine = RetrievalEngine(
            database,
            self._dense,
            self._lexical,
            config=self._config,
            preprocessor=preprocessor
            or QueryPreprocessor(max_queries=self._config.max_queries),
            reranker=reranker or NoOpReranker(),
            metrics=metrics,
            expansion_hook=expansion_hook,
        )

    @property
    def backend(self) -> str:
        return self._engine.backend

    @property
    def config(self) -> RetrievalConfig:
        return self._config

    # ------------------------------------------------------------------ search
    async def search(
        self,
        tenant: TenantContext,
        *,
        query: str,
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
        tenant.require(Permission.SEARCH_EXECUTE)
        workspace_id = self._require_workspace(tenant)
        started = time.perf_counter()
        try:
            async with asyncio.timeout(self._search_timeout):
                response = await self._engine.search(
                    query=query,
                    organization_id=tenant.organization_id,
                    workspace_id=workspace_id,
                    top_k=top_k,
                    strategy=strategy,
                    filters=filters,
                    rerank=rerank,
                    rerank_top_n=rerank_top_n,
                    min_score=min_score,
                    multi_query=multi_query,
                    expand_parents=expand_parents,
                    diversify=diversify,
                    max_per_document=max_per_document,
                    candidate_limit=candidate_limit,
                )
        except TimeoutError as exc:
            await self._record(
                tenant,
                workspace_id,
                strategy=strategy,
                query=query,
                latency_ms=(time.perf_counter() - started) * 1000,
                error_type="search_timeout",
            )
            raise ServiceUnavailableError(
                "The search timed out before it could finish. Try a smaller top_k or a narrower filter.",
                code="search_timeout",
                details={"timeout_seconds": self._search_timeout},
            ) from exc
        except Exception as exc:
            await self._record(
                tenant,
                workspace_id,
                strategy=strategy,
                query=query,
                latency_ms=(time.perf_counter() - started) * 1000,
                error_type=type(exc).__name__,
            )
            raise
        await self._record(
            tenant,
            workspace_id,
            strategy=response.strategy,
            query=query,
            latency_ms=response.latency_ms,
            result_count=len(response.results),
            candidate_count=response.candidate_counts.get("fused", 0),
            timings=response.timings,
            reranked=response.reranked,
            warnings=response.warnings,
        )
        return response

    async def search_from_request(
        self, tenant: TenantContext, request: SearchRequest
    ) -> SearchResponse:
        return await self.search(
            tenant,
            query=request.query,
            top_k=request.top_k,
            strategy=request.strategy,
            filters=request.filters,
            rerank=request.rerank,
            rerank_top_n=request.rerank_top_n,
            min_score=request.min_score,
            multi_query=request.multi_query,
            expand_parents=request.expand_parents,
            diversify=request.diversify,
            max_per_document=request.max_per_document,
            candidate_limit=request.candidate_limit,
        )

    async def semantic_search(
        self, tenant: TenantContext, request: SearchRequest
    ) -> SearchResponse:
        return await self.search_from_request(
            tenant, request.model_copy(update={"strategy": "semantic_only"})
        )

    async def lexical_search(
        self, tenant: TenantContext, request: SearchRequest
    ) -> SearchResponse:
        return await self.search_from_request(
            tenant, request.model_copy(update={"strategy": "lexical_only"})
        )

    async def hybrid_search(
        self, tenant: TenantContext, request: SearchRequest
    ) -> SearchResponse:
        return await self.search_from_request(
            tenant, request.model_copy(update={"strategy": "hybrid"})
        )

    # ---------------------------------------------------------------- quality
    async def submit_feedback(
        self, tenant: TenantContext, payload: FeedbackCreate
    ) -> FeedbackRead:
        if self._quality is None:  # pragma: no cover - container always wires it
            raise ConflictError("Feedback is unavailable.", code="feedback_unavailable")
        return await self._quality.submit_feedback(tenant, payload)

    async def quality_summary(
        self, tenant: TenantContext, *, window_days: int = 7
    ) -> RetrievalQualitySummary:
        if self._quality is None:  # pragma: no cover
            raise ConflictError("Quality metrics are unavailable.", code="quality_unavailable")
        return await self._quality.summary(tenant, window_days=window_days)

    async def export_feedback(
        self, tenant: TenantContext, *, window_days: int = 30, limit: int = 1000
    ) -> AnonymizedFeedbackExport:
        if self._quality is None:  # pragma: no cover
            raise ConflictError("Feedback is unavailable.", code="feedback_unavailable")
        return await self._quality.export_feedback(
            tenant, window_days=window_days, limit=limit
        )

    async def _record(
        self,
        tenant: TenantContext,
        workspace_id: UUID,
        *,
        strategy: str,
        query: str,
        latency_ms: float,
        result_count: int = 0,
        candidate_count: int = 0,
        timings=None,
        reranked: bool = False,
        warnings: list[str] | None = None,
        error_type: str | None = None,
    ) -> None:
        """Best-effort quality event; never changes the search outcome."""
        if self._quality is None:
            return
        await self._quality.record(
            organization_id=tenant.organization_id,
            workspace_id=workspace_id,
            user_id=tenant.user_id,
            strategy=strategy,
            query=query,
            result_count=result_count,
            candidate_count=candidate_count,
            latency_ms=latency_ms,
            timings=timings,
            reranked=reranked,
            warnings=warnings,
            error_type=error_type,
        )

    # ------------------------------------------------------------- diagnostics
    async def strategies(self) -> StrategiesResponse:
        return StrategiesResponse(
            strategies=list(STRATEGY_DESCRIPTIONS),
            default="hybrid",
            legacy_aliases={"dense": "semantic_only", "sparse": "lexical_only"},
        )

    async def health(self) -> RetrievalHealth:
        database_health = await self._database.health_check()
        reranker = self._engine.reranker
        reranker_name = reranker.name if reranker is not None else "none"
        reranker_available = bool(getattr(reranker, "available", True))
        notes: list[str] = []
        if self._database.dialect != "postgresql":
            notes.append(
                "SQLite fallback: cosine and BM25 run in Python over a bounded "
                "candidate window; there is no ANN index."
            )
        elif self._inspector is not None:
            try:
                if not await self._inspector.pgvector_enabled():
                    notes.append("The pgvector extension is not installed in this database.")
            except Exception:
                notes.append("Could not verify the pgvector extension.")
        if not reranker_available:
            notes.append("The reranker dependency is not installed; reranking falls back.")
        ready = database_health.healthy and reranker_available
        return RetrievalHealth(
            ready=ready,
            backend=self.backend,
            database_dialect=self._database.dialect,
            dense_retriever=self._dense.name,
            lexical_retriever=self._lexical.name,
            reranker=reranker_name,
            reranker_available=reranker_available,
            database_healthy=database_health.healthy,
            embedding_model=self._embeddings.model,
            embedding_model_version=self._embeddings.version,
            embedding_dimensions=self._embeddings.dimensions,
            notes=[
                *notes,
                "Dense retrieval uses only vectors stored for "
                f"model '{self._embeddings.model}' version '{self._embeddings.version}'. "
                "Changing the embedding model needs a re-index; other vectors are ignored.",
            ],
        )

    async def index_status(self, tenant: TenantContext, document_id: UUID) -> IndexStatus:
        tenant.require(Permission.DOCUMENT_READ)
        async with self._database.read_only() as session:
            from sqlalchemy import func, select

            total = int(
                (
                    await session.execute(
                        select(func.count(DocumentChunk.id)).where(
                            DocumentChunk.document_id == document_id,
                            DocumentChunk.organization_id == tenant.organization_id,
                        )
                    )
                ).scalar_one()
            )
            embedded = int(
                (
                    await session.execute(
                        select(func.count(DocumentChunk.id)).where(
                            DocumentChunk.document_id == document_id,
                            DocumentChunk.embedding.is_not(None),
                        )
                    )
                ).scalar_one()
            )
        return IndexStatus(
            document_id=document_id,
            chunk_count=total,
            embedded_chunks=embedded,
            ready=total > 0 and embedded == total,
        )

    async def workspace_document_count(self, tenant: TenantContext) -> int:
        from sqlalchemy import func, select

        async with self._database.read_only() as session:
            statement = select(func.count(Document.id)).where(
                Document.organization_id == tenant.organization_id,
                Document.deleted_at.is_(None),
            )
            if tenant.workspace_id is not None:
                statement = statement.where(Document.workspace_id == tenant.workspace_id)
            return int((await session.execute(statement)).scalar_one())

    @staticmethod
    def _require_workspace(tenant: TenantContext) -> UUID:
        if tenant.workspace_id is None:
            raise ConflictError(
                "Select a workspace before searching.", code="workspace_required"
            )
        return tenant.workspace_id


__all__ = ["RetrievalService"]
