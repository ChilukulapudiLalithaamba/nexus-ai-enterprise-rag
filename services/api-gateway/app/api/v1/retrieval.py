"""Retrieval endpoints (v1).

``POST /search`` keeps the original path for compatibility. The explicit
``/retrieval/*`` routes document each strategy, diagnostics, quality and
feedback.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from nexus_common.responses import ApiResponse
from nexus_contracts.retrieval import (
    RetrievalHealth,
    SearchRequest,
    SearchResponse,
    StrategiesResponse,
)
from nexus_contracts.retrieval_quality import (
    AnonymizedFeedbackExport,
    FeedbackCreate,
    FeedbackRead,
    RetrievalQualitySummary,
)
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import get_container, get_tenant
from app.core.errors import envelope

router = APIRouter(prefix="/search", tags=["retrieval"])
advanced_router = APIRouter(prefix="/retrieval", tags=["retrieval"])


@router.post(
    "",
    response_model=ApiResponse[SearchResponse],
    summary="Search the workspace index (hybrid by default)",
)
async def search(
    payload: SearchRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    result = await container.retrieval.search_from_request(tenant, payload)
    return envelope(result)


@advanced_router.post(
    "/search",
    response_model=ApiResponse[SearchResponse],
    summary="Search with an explicit strategy, filters and reranking options",
)
async def retrieval_search(
    payload: SearchRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.retrieval.search_from_request(tenant, payload))


@advanced_router.post(
    "/semantic",
    response_model=ApiResponse[SearchResponse],
    summary="Semantic search only (cosine similarity over stored embeddings)",
)
async def semantic_search(
    payload: SearchRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.retrieval.semantic_search(tenant, payload))


@advanced_router.post(
    "/lexical",
    response_model=ApiResponse[SearchResponse],
    summary="Lexical search only (full-text candidates scored with BM25)",
)
async def lexical_search(
    payload: SearchRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.retrieval.lexical_search(tenant, payload))


@advanced_router.post(
    "/hybrid",
    response_model=ApiResponse[SearchResponse],
    summary="Hybrid search (dense + lexical, fused with weighted RRF)",
)
async def hybrid_search(
    payload: SearchRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.retrieval.hybrid_search(tenant, payload))


@advanced_router.get(
    "/strategies",
    response_model=ApiResponse[StrategiesResponse],
    summary="Available retrieval strategies",
)
async def strategies(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.retrieval.strategies())


@advanced_router.get(
    "/health",
    response_model=ApiResponse[RetrievalHealth],
    summary="Retrieval backend, reranker, embedding model and index diagnostics",
)
async def retrieval_health(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.retrieval.health())


@advanced_router.post(
    "/feedback",
    response_model=ApiResponse[FeedbackRead],
    summary="Submit relevance feedback (relevant, partially relevant, not relevant)",
)
async def submit_feedback(
    payload: FeedbackCreate,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.retrieval.submit_feedback(tenant, payload))


@advanced_router.get(
    "/quality",
    response_model=ApiResponse[RetrievalQualitySummary],
    summary="Retrieval quality summary for a time window (no query text is stored)",
)
async def retrieval_quality(
    window_days: int = Query(default=7, ge=1, le=90),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(
        await container.retrieval.quality_summary(tenant, window_days=window_days)
    )


@advanced_router.get(
    "/feedback/export",
    response_model=ApiResponse[AnonymizedFeedbackExport],
    summary="Anonymized feedback export (no tenant, user, document or query identifiers)",
)
async def export_feedback(
    window_days: int = Query(default=30, ge=1, le=90),
    limit: int = Query(default=1000, ge=1, le=1000),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(
        await container.retrieval.export_feedback(
            tenant, window_days=window_days, limit=limit
        )
    )
