"""Health, readiness, liveness and metrics endpoint tests."""

from __future__ import annotations

import httpx
import pytest
from app.core.config import Settings
from app.core.container import Container
from app.main import create_app


async def test_health_endpoints_report_components(client: httpx.AsyncClient) -> None:
    health = await client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["components"]["llm_provider"] == "extractive"
    assert body["orchestrator"]["mode"] in ("sequential", "langgraph")

    live = await client.get("/health/live")
    assert live.status_code == 200
    assert live.json() == {"status": "alive"}


async def test_readiness_is_ready_with_a_working_database(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/ready")
    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["status"] == "ready"
    assert payload["data"]["checks"]["database"]["status"] == "up"
    assert payload["data"]["checks"]["database"]["latency_ms"] >= 0


async def test_readiness_returns_503_when_the_database_is_unreachable() -> None:
    settings = Settings(
        environment="test",
        database_url="postgresql+asyncpg://nexus:nexus@127.0.0.1:1/nexus",
        auto_create_tables=False,
        rate_limit_enabled=False,
        secret_key="unreachable-database-test-secret-000000000001",
    )
    container = Container.build(settings)
    app = create_app(settings, container)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as unreachable:
        response = await unreachable.get("/health/ready")
    assert response.status_code == 503
    payload = response.json()
    assert payload["success"] is False
    assert payload["data"]["checks"]["database"]["status"] == "down"
    assert payload["data"]["checks"]["database"]["error"]
    await container.shutdown()


async def test_root_identity_and_request_headers(client: httpx.AsyncClient) -> None:
    response = await client.get("/", headers={"X-Request-ID": "trace-abc-123"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "trace-abc-123"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert float(response.headers["X-Process-Time"].rstrip("ms")) >= 0


async def test_metrics_endpoint_is_always_available(client: httpx.AsyncClient) -> None:
    response = await client.get("/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]


async def test_openapi_schema_lists_versioned_routes(client: httpx.AsyncClient) -> None:
    schema = (await client.get("/openapi.json")).json()
    paths = schema["paths"]
    for expected in (
        "/api/v1/auth/login",
        "/api/v1/documents",
        "/api/v1/search",
        "/api/v1/chat/query",
        "/api/v1/evaluation/runs",
        "/api/v1/audit/events",
    ):
        assert expected in paths, expected
    assert schema["info"]["title"].startswith("NEXUS AI")


@pytest.mark.parametrize("path", ["/api/v1/documents", "/api/v1/chat/conversations"])
async def test_protected_routes_require_a_token(client: httpx.AsyncClient, path: str) -> None:
    response = await client.get(path)
    assert response.status_code == 401
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "authentication_failed"
