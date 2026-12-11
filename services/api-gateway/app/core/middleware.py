"""HTTP middleware: correlation IDs, timing, size limits, security headers.

Order matters (outermost first in ``main.py``): rate limit → request context.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any

from nexus_common.constants import CORRELATION_ID_HEADER, REQUEST_ID_HEADER
from nexus_common.exceptions import PayloadTooLargeError, RateLimitedError
from nexus_common.ids import new_uuid_str
from nexus_observability.correlation import (
    get_request_id,
    new_request_id,
    new_trace_id,
    reset_request_id,
    reset_trace_id,
    sanitize_id,
    set_correlation_id,
    set_request_id,
    set_trace_id,
)
from nexus_observability.logging import get_logger
from nexus_observability.metrics import Metrics, NoOpMetrics
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

logger = get_logger(__name__)

NextCall = Callable[[Request], Awaitable[Response]]

SKIP_RATE_LIMIT_PREFIXES = ("/health", "/metrics", "/docs", "/redoc", "/openapi.json", "/api/v1/health")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Binds request/correlation IDs, enforces the body limit and times requests."""

    def __init__(
        self,
        app,
        *,
        max_request_bytes: int = 64 * 1024 * 1024,
        metrics: Metrics | None = None,
        observability: Any | None = None,
        container: Any | None = None,
    ) -> None:
        super().__init__(app)
        self.max_request_bytes = max_request_bytes
        self.metrics = metrics or NoOpMetrics()
        self.observability = observability
        self.container = container

    async def dispatch(self, request: Request, call_next: NextCall) -> Response:
        request_id = sanitize_id(request.headers.get(REQUEST_ID_HEADER)) or new_request_id()
        correlation_id = (
            sanitize_id(request.headers.get(CORRELATION_ID_HEADER)) or request_id
        )
        trace_id = sanitize_id(request.headers.get("traceparent")) or new_trace_id()
        token = set_request_id(request_id)
        set_correlation_id(correlation_id)
        trace_token = set_trace_id(trace_id)

        org_id = None
        workspace_id = None
        if self.container is not None:
            auth_header = request.headers.get("Authorization")
            if auth_header:
                try:
                    parts = auth_header.split(None, 1)
                    if len(parts) == 2 and parts[0].lower() == "bearer":
                        requested_workspace = None
                        workspace_header = request.headers.get("X-Workspace-ID")
                        if workspace_header:
                            from uuid import UUID

                            requested_workspace = UUID(workspace_header)
                        tenant = await self.container.identity.resolve_tenant(
                            parts[1].strip(), requested_workspace_id=requested_workspace
                        )
                        org_id = tenant.organization_id
                        workspace_id = tenant.workspace_id
                except Exception:
                    org_id = None
                    workspace_id = None

        try:
            declared_length = request.headers.get("content-length")
            if (
                declared_length
                and declared_length.isdigit()
                and int(declared_length) > self.max_request_bytes
            ):
                return self._too_large(request_id, correlation_id)

            started = time.perf_counter()
            response = await call_next(request)
            duration = time.perf_counter() - started

            route = request.scope.get("route")
            label = getattr(route, "path", request.url.path)
            self.metrics.increment(
                "http_requests_total",
                {"method": request.method, "path": label, "status": str(response.status_code)},
            )
            self.metrics.observe(
                "http_request_duration_seconds",
                duration,
                {"method": request.method, "path": label},
            )

            status_label = "ok" if response.status_code < 400 else "error"
            if self.observability is not None:
                try:
                    await self.observability.record_request(
                        trace_id=trace_id,
                        request_id=request_id,
                        correlation_id=correlation_id,
                        organization_id=org_id,
                        workspace_id=workspace_id,
                        service="nexus-api-gateway",
                        operation=f"{request.method} {label}",
                        status=status_label,
                        duration_ms=duration * 1000,
                        metadata={"http_status": response.status_code, "path": label},
                    )
                    await self.observability.record_metric(
                        name="http_request_duration_seconds",
                        value=duration,
                        labels={"method": request.method, "path": label, "status": str(response.status_code)},
                        organization_id=org_id,
                        workspace_id=workspace_id,
                    )
                except Exception as exc:  # best-effort telemetry
                    logger.debug("observability telemetry failed", exc_info=exc)

            response.headers[REQUEST_ID_HEADER] = request_id
            response.headers[CORRELATION_ID_HEADER] = correlation_id
            response.headers["X-Process-Time"] = f"{duration * 1000:.1f}ms"
            self._security_headers(response)
            return response
        finally:
            reset_request_id(token)
            reset_trace_id(trace_token)

    def _too_large(self, request_id: str, correlation_id: str) -> JSONResponse:
        error = PayloadTooLargeError(
            f"The request body exceeds the {self.max_request_bytes // (1024 * 1024)} MB limit.",
            details={"max_bytes": self.max_request_bytes},
        )
        response = JSONResponse(
            status_code=error.status_code,
            content={
                "success": False,
                "error": {"code": error.code, "message": error.message, "details": error.details},
                "meta": {"request_id": request_id, "correlation_id": correlation_id},
            },
        )
        response.headers[REQUEST_ID_HEADER] = request_id
        self._security_headers(response)
        return response

    @staticmethod
    def _security_headers(response: Response) -> None:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Fixed-window per-client rate limit (in-process).

    This is an integration point, not a distributed limiter: a multi-instance
    deployment should enforce limits at the edge (gateway/reverse proxy) or move
    the counters to Redis.
    """

    def __init__(
        self,
        app,
        *,
        requests_per_minute: int = 120,
        enabled: bool = True,
        window_seconds: float = 60.0,
    ) -> None:
        super().__init__(app)
        self.enabled = enabled
        self.limit = max(1, requests_per_minute)
        self.window = window_seconds
        self._buckets: dict[str, tuple[float, int]] = {}

    def _client_key(self, request: Request) -> str:
        client = request.client.host if request.client else "unknown"
        return client

    async def dispatch(self, request: Request, call_next: NextCall) -> Response:
        if not self.enabled or request.url.path.startswith(SKIP_RATE_LIMIT_PREFIXES):
            return await call_next(request)

        now = time.monotonic()
        key = self._client_key(request)
        window_start, count = self._buckets.get(key, (now, 0))
        if now - window_start >= self.window:
            window_start, count = now, 0
        count += 1
        self._buckets[key] = (window_start, count)

        if len(self._buckets) > 10_000:
            # Bound memory: drop stale windows.
            self._buckets = {
                client: value
                for client, value in self._buckets.items()
                if now - value[0] < self.window
            }

        if count > self.limit:
            retry_after = max(1, int(self.window - (now - window_start)))
            error = RateLimitedError(
                "Too many requests. Try again shortly.",
                details={"retry_after_seconds": retry_after, "limit": self.limit},
            )
            request_id = get_request_id() or new_uuid_str()
            limited = JSONResponse(
                status_code=error.status_code,
                content={
                    "success": False,
                    "error": {"code": error.code, "message": error.message, "details": error.details},
                    "meta": {"request_id": request_id},
                },
                headers={"Retry-After": str(retry_after)},
            )
            limited.headers[REQUEST_ID_HEADER] = request_id
            limited.headers["X-RateLimit-Limit"] = str(self.limit)
            limited.headers["X-RateLimit-Remaining"] = "0"
            return limited

        response = await call_next(request)
        remaining = max(0, self.limit - count)
        response.headers["X-RateLimit-Limit"] = str(self.limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response


__all__ = ["RateLimitMiddleware", "RequestContextMiddleware"]
