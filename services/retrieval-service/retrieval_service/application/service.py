"""Retrieval application service.

Chooses the backend for the active database dialect and applies tenant rules.
PostgreSQL uses pgvector + full-text search; SQLite uses the portable fallbacks.
"""

from __future__ import annotations

import time
from uuid import UUID

from document_service.infrastructure.models import Document, DocumentChunk
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_common.db.session import Database
from nexus_common.enums import Permission
from nexus_common.exceptions import ConflictError
from nexus_contracts.retrieval import (
    IndexStatus,
    RetrievalStrategy,
    RetrievedChunk,
    SearchRequest,
    SearchResponse,
)
from nexus_observability.logging import get_logger
from nexus_security.tenant import TenantContext

from retrieval_service.application.hybrid import HybridRetriever
from retrieval_service.application.interfaces import Reranker, Retriever, SearchHit, SearchQuery
from retrieval_service.application.reranking import LexicalReranker, NoOpReranker
from retrieval_service.infrastructure.postgres_retrievers import (
    PostgresDenseRetriever,
    PostgresSparseRetriever,
)
from retrieval_service.infrastructure.sqlite_retrievers import (
    SqliteDenseRetriever,
    SqliteSparseRetriever,
)

logger = get_logger(__name__)


class RetrievalService:
    def __init__(
        self,
        database: Database,
        embeddings: EmbeddingProvider,
        *,
        rrf_k: int = 60,
        candidate_multiplier: int = 4,
        reranker: Reranker | None = None,
    ) -> None:
        self._database = database
        self._embeddings = embeddings
        if database.dialect == "postgresql":
            self._dense: Retriever = PostgresDenseRetriever(database, embeddings)
            self._sparse: Retriever = PostgresSparseRetriever(database)
        else:
            self._dense = SqliteDenseRetriever(database, embeddings)
            self._sparse = SqliteSparseRetriever(database)
        self._hybrid = HybridRetriever(
            self._dense, self._sparse, rrf_k=rrf_k, candidate_multiplier=candidate_multiplier
        )
        self._reranker = reranker or NoOpReranker()

    @property
    def backend(self) -> str:
        return f"{self._dense.name}+{self._sparse.name}"

    async def search(
        self,
        tenant: TenantContext,
        *,
        query: str,
        top_k: int = 8,
        strategy: RetrievalStrategy = "hybrid",
        filters=None,
        rerank: bool = False,
    ) -> SearchResponse:
        tenant.require(Permission.SEARCH_EXECUTE)
        if tenant.workspace_id is None:
            raise ConflictError(
                "Select a workspace before searching.", code="workspace_required"
            )
        from nexus_contracts.retrieval import RetrievalFilters

        started = time.perf_counter()
        search_query = SearchQuery(
            text=query,
            organization_id=tenant.organization_id,
            workspace_id=tenant.workspace_id,
            top_k=top_k,
            filters=filters or RetrievalFilters(),
        )

        hits: list[SearchHit]
        if strategy == "dense":
            hits = await self._dense.retrieve(search_query, limit=top_k)
        elif strategy == "sparse":
            hits = await self._sparse.retrieve(search_query, limit=top_k)
        else:
            hits = await self._hybrid.retrieve(search_query, limit=top_k)

        reranked = rerank
        if rerank:
            hits = await self._reranker.rerank(query, hits, top_k=top_k)
        elif hits:
            hits = hits[:top_k]

        latency = round((time.perf_counter() - started) * 1000, 2)
        logger.info(
            "retrieval executed",
            extra={
                "strategy": strategy,
                "top_k": top_k,
                "hits": len(hits),
                "latency_ms": latency,
                "workspace_id": str(tenant.workspace_id),
            },
        )
        return SearchResponse(
            query=query,
            strategy=strategy,
            results=[self._to_contract(hit) for hit in hits],
            latency_ms=latency,
            stats={
                "backend": self.backend,
                "reranked": reranked,
                "reranker": self._reranker.name if rerank else None,
                "candidate_multiplier": getattr(self._hybrid, "_candidate_multiplier", None),
            },
        )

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
    def _to_contract(hit: SearchHit) -> RetrievedChunk:
        return RetrievedChunk(
            chunk_id=hit.chunk_id,
            document_id=hit.document_id,
            document_title=hit.document_title,
            content=hit.content,
            score=round(hit.score, 6),
            ordinal=hit.ordinal,
            page_number=hit.page_number,
            dense_score=hit.dense_score,
            sparse_score=hit.sparse_score,
            rerank_score=hit.rerank_score,
            metadata=hit.metadata,
        )

    @staticmethod
    def build_reranker(enabled: bool) -> Reranker:
        return LexicalReranker() if enabled else NoOpReranker()


__all__ = ["RetrievalService"]
