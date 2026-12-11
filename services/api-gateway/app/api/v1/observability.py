"""Observability endpoints (v1)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from nexus_common.pagination import PageParams
from nexus_common.responses import ApiResponse

from app.core.container import Container
from app.core.deps import get_container, get_tenant, pagination
from app.core.errors import envelope

router = APIRouter(prefix="/observability", tags=["observability"])


@router.get(
    "/health",
    response_model=ApiResponse[dict],
    summary="Database and service health for the current deployment",
)
async def observability_health(
    container: Container = Depends(get_container),
) -> dict:
    return envelope(await container.observability.health())


@router.get(
    "/metrics",
    response_model=ApiResponse[dict],
    summary="Tenant-scoped operational counters",
)
async def observability_metrics(
    container: Container = Depends(get_container),
    tenant=Depends(get_tenant),
) -> dict:
    return envelope(await container.observability.metrics(tenant))


@router.get(
    "/metrics/timeseries",
    response_model=ApiResponse[list],
    summary="Time-bucketed metric series",
)
async def observability_metrics_timeseries(
    container: Container = Depends(get_container),
    tenant=Depends(get_tenant),
    metric: str = Query(default="http_request_duration_seconds"),
    bucket: str = Query(default="hour", pattern="^(minute|hour|day)$"),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
) -> dict:
    data = await container.observability.timeseries(
        tenant, metric=metric, bucket=bucket, since=since, until=until
    )
    return envelope(data)


@router.get(
    "/traces",
    response_model=ApiResponse[dict],
    summary="List traces for the current tenant",
)
async def observability_traces(
    container: Container = Depends(get_container),
    tenant=Depends(get_tenant),
    params: PageParams = Depends(pagination),
    service: str | None = Query(default=None),
    operation: str | None = Query(default=None),
    status: str | None = Query(default=None),
    trace_id: str | None = Query(default=None),
    request_id: str | None = Query(default=None),
    correlation_id: str | None = Query(default=None),
    error_category: str | None = Query(default=None),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
) -> dict:
    page = await container.observability.list_traces(
        tenant,
        params=params,
        service=service,
        operation=operation,
        status=status,
        trace_id=trace_id,
        request_id=request_id,
        correlation_id=correlation_id,
        error_category=error_category,
        since=since,
        until=until,
    )
    return envelope(page.model_dump())


@router.get(
    "/traces/{trace_id}",
    response_model=ApiResponse[dict],
    summary="Trace detail with span hierarchy",
)
async def observability_trace_detail(
    trace_id: str,
    container: Container = Depends(get_container),
    tenant=Depends(get_tenant),
) -> dict:
    return envelope(await container.observability.get_trace(tenant, trace_id))


@router.get(
    "/errors",
    response_model=ApiResponse[dict],
    summary="List error events for the current tenant",
)
async def observability_errors(
    container: Container = Depends(get_container),
    tenant=Depends(get_tenant),
    params: PageParams = Depends(pagination),
    category: str | None = Query(default=None),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
) -> dict:
    page = await container.observability.list_errors(
        tenant, params=params, category=category, since=since, until=until
    )
    return envelope(page.model_dump())


@router.get(
    "/alerts",
    response_model=ApiResponse[dict],
    summary="List alert history for the current tenant",
)
async def observability_alerts(
    container: Container = Depends(get_container),
    tenant=Depends(get_tenant),
    params: PageParams = Depends(pagination),
    severity: str | None = Query(default=None),
    status: str | None = Query(default=None),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
) -> dict:
    page = await container.observability.list_alerts(
        tenant, params=params, severity=severity, status=status, since=since, until=until
    )
    return envelope(page.model_dump())


@router.get(
    "/summary",
    response_model=ApiResponse[dict],
    summary="Observability summary with latency and error rate",
)
async def observability_summary(
    container: Container = Depends(get_container),
    tenant=Depends(get_tenant),
) -> dict:
    return envelope(await container.observability.summary(tenant))


@router.post(
    "/cleanup",
    response_model=ApiResponse[dict],
    summary="Run retention cleanup (admin)",
)
async def observability_cleanup(
    container: Container = Depends(get_container),
    tenant=Depends(get_tenant),
    retention_days: int = Query(default=30, ge=1, le=365),
) -> dict:
    from nexus_common.enums import Permission

    tenant.require(Permission.SYSTEM_ADMIN)
    return envelope(await container.observability.cleanup(retention_days))


__all__ = ["router"]
