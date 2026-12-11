"""FastAPI application entry point.

Run locally::

    python scripts/dev_api.py          # recommended (sets sys.path)
    uvicorn app.main:app --reload      # from services/api-gateway

The gateway only routes and enforces cross-cutting concerns (auth, limits,
logging, errors). Business logic lives in the service packages.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from nexus_common.constants import API_V1_PREFIX
from nexus_observability.logging import configure_logging, get_logger

from app.api.v1.health import router as health_router
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.container import Container
from app.core.errors import register_exception_handlers
from app.core.middleware import RateLimitMiddleware, RequestContextMiddleware

logger = get_logger(__name__)

OPENAPI_TAGS = [
    {"name": "health", "description": "Liveness, readiness, metrics and component detail."},
    {"name": "identity", "description": "Registration, login, token rotation, profile."},
    {"name": "team", "description": "Organization membership and roles."},
    {"name": "documents", "description": "Upload, list, inspect and delete documents."},
    {"name": "ingestion", "description": "Extraction, chunking and indexing jobs."},
    {"name": "embeddings", "description": "Vector generation, index status and re-index jobs."},
    {"name": "retrieval", "description": "Dense, sparse and hybrid search."},
    {"name": "chat", "description": "Citation-grounded question answering."},
    {"name": "evaluation", "description": "Retrieval and answer-quality metrics."},
    {"name": "audit", "description": "Append-only audit trail."},
]


def create_app(
    settings: Settings | None = None, container: Container | None = None
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(
        level=settings.log_level,
        service_name="nexus-api-gateway",
        environment=settings.environment,
        json_logs=settings.log_json,
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "application starting",
            extra={"environment": settings.environment, "version": settings.app_version},
        )
        await application.state.container.startup()
        try:
            yield
        finally:
            await application.state.container.shutdown()
            logger.info("application stopped")

    app = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.app_version,
        description=(
            "Enterprise knowledge intelligence platform: secure document ingestion, "
            "hybrid retrieval and citation-grounded answers."
        ),
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
    )

    app.state.container = container or Container.build(settings)
    app.state.started_at = time.time()
    app.state.settings = settings

    # Middleware: the last one added is the outermost.
    app.add_middleware(
        RequestContextMiddleware,
        max_request_bytes=settings.max_request_bytes,
        metrics=app.state.container.metrics,
        observability=app.state.container.observability,
        container=app.state.container,
    )
    app.add_middleware(
        RateLimitMiddleware,
        requests_per_minute=settings.rate_limit_requests_per_minute,
        enabled=settings.rate_limit_enabled,
    )
    origins = settings.cors_origin_list
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials="*" not in origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Correlation-ID", "X-Workspace-ID"],
        expose_headers=["X-Request-ID", "X-Process-Time", "X-RateLimit-Remaining"],
        max_age=600,
    )
    if settings.trusted_host_list != ["*"]:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_host_list)

    register_exception_handlers(app)

    app.include_router(api_router, prefix=API_V1_PREFIX)
    app.include_router(health_router)

    @app.get("/", tags=["health"], summary="Service identity")
    async def root(request: Request) -> dict[str, object]:
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "environment": settings.environment,
            "api": f"{API_V1_PREFIX}",
            "docs": "/docs" if settings.docs_enabled else None,
            "health": "/health",
            "uptime_seconds": round(time.time() - request.app.state.started_at, 1),
        }

    return app


app = create_app()

__all__ = ["app", "create_app"]
