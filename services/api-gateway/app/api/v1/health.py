"""Health, readiness, liveness and metrics endpoints.

Liveness never touches dependencies. Readiness checks the database and reports
each component, so a broken dependency shows up as ``503`` with a reason.
"""

from __future__ import annotations

import time
from typing import Any

from ai_orchestrator.application.graph import orchestrator_status
from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from nexus_observability.metrics import PROMETHEUS_AVAILABLE, PrometheusMetrics

from app.core.container import Container
from app.core.deps import get_container

router = APIRouter(tags=["health"])

_STARTED_AT = time.time()


@router.get("/health", summary="Overall health")
async def health(container: Container = Depends(get_container)) -> dict[str, Any]:
    return {
        "status": "ok",
        "app": container.settings.app_name,
        "version": container.settings.app_version,
        "environment": container.settings.environment,
        "uptime_seconds": round(time.time() - _STARTED_AT, 1),
        "components": container.safe_snapshot(),
        "orchestrator": orchestrator_status(),
    }


@router.get("/health/live", summary="Liveness probe")
async def liveness() -> dict[str, str]:
    return {"status": "alive"}


@router.get("/health/ready", summary="Readiness probe")
async def readiness(container: Container = Depends(get_container)) -> JSONResponse:
    database_health = await container.database.health_check()
    checks: dict[str, Any] = {
        "database": {
            "status": "up" if database_health.healthy else "down",
            "latency_ms": database_health.latency_ms,
        },
        "llm_provider": {"status": "up", "provider": container.llm.name},
        "embedding_provider": {"status": "up", "provider": container.embeddings.name},
    }
    if database_health.error:
        checks["database"]["error"] = database_health.error

    if container.llm.is_remote:
        checks["llm_provider"]["status"] = (
            "up" if await container.llm.health() else "down"
        )
    if container.embeddings.is_remote:
        checks["embedding_provider"]["status"] = (
            "up" if await container.embeddings.health() else "down"
        )

    ready = database_health.healthy and all(
        check["status"] == "up" for check in checks.values()
    )
    payload = {
        "success": ready,
        "data": {
            "status": "ready" if ready else "not_ready",
            "checks": checks,
            "version": container.settings.app_version,
        },
    }
    return JSONResponse(status_code=200 if ready else 503, content=payload)


@router.get("/health/components", summary="Dependency and configuration detail")
async def components(container: Container = Depends(get_container)) -> dict[str, Any]:
    return {
        "settings": container.safe_snapshot(),
        "orchestrator": orchestrator_status(),
        "prometheus_available": PROMETHEUS_AVAILABLE,
        "audit_enabled": container.settings.audit_enabled,
        "ocr_enabled": container.settings.ocr_enabled,
        "langgraph_installed": orchestrator_status()["langgraph_installed"],
    }


@router.get("/metrics", summary="Prometheus metrics")
async def metrics(container: Container = Depends(get_container)) -> Response:
    if isinstance(container.metrics, PrometheusMetrics):
        body, content_type = container.metrics.render()
        return Response(content=body, media_type=content_type)
    return PlainTextResponse(
        "# metrics disabled: prometheus_client is not installed or metrics are not enabled\n",
        media_type="text/plain",
    )
