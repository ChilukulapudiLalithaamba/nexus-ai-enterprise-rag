"""Retrieval endpoints (v1)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from nexus_common.responses import ApiResponse
from nexus_contracts.retrieval import SearchRequest, SearchResponse
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import get_container, get_tenant
from app.core.errors import envelope

router = APIRouter(prefix="/search", tags=["retrieval"])


@router.post(
    "",
    response_model=ApiResponse[SearchResponse],
    summary="Search the workspace index (dense, sparse or hybrid)",
)
async def search(
    payload: SearchRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    result = await container.retrieval.search_from_request(tenant, payload)
    return envelope(result)
