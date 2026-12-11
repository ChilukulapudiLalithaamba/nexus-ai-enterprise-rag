"""Evaluation endpoints (v1)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Path
from nexus_common.pagination import Page, PageParams
from nexus_common.responses import ApiResponse
from nexus_contracts.evaluation import (
    ComparisonReport,
    ComparisonRequest,
    EvalReport,
    EvalRunRead,
    EvalRunRequest,
)
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import get_container, get_tenant, pagination
from app.core.errors import envelope

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


@router.get(
    "/datasets",
    response_model=ApiResponse[list[str]],
    summary="Evaluation datasets available on this deployment",
)
async def list_datasets(container: Container = Depends(get_container)) -> dict:
    return envelope(container.evaluation.list_datasets())


@router.post(
    "/runs",
    response_model=ApiResponse[EvalReport],
    summary="Run an evaluation dataset against the current index",
)
async def create_run(
    payload: EvalRunRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.evaluation.run(tenant, payload))


@router.post(
    "/compare",
    response_model=ApiResponse[ComparisonReport],
    summary="Run one dataset through several retrieval strategies and compare them",
)
async def compare_strategies(
    payload: ComparisonRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.evaluation.compare(tenant, payload))


@router.get(
    "/runs",
    response_model=ApiResponse[Page[EvalRunRead]],
    summary="Previous evaluation runs",
)
async def list_runs(
    params: PageParams = Depends(pagination),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.evaluation.list_runs(tenant, params))


@router.get(
    "/runs/{run_id}",
    response_model=ApiResponse[EvalReport],
    summary="Evaluation report for one run",
)
async def get_run(
    run_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.evaluation.get_report(tenant, run_id))
