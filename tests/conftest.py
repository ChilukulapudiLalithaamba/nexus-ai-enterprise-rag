"""Shared pytest fixtures.

Tests run against a temporary SQLite file (not ``:memory:``) so concurrent
sessions — audit writes run in their own transaction — behave like production.
An in-memory storage adapter replaces the filesystem.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import UUID

import pytest

# Set before importing the app so the module-level `app` object does not touch
# a real database or the developer's data directory.
_TEST_DB_DIR = Path(tempfile.mkdtemp(prefix="nexus-test-"))
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{_TEST_DB_DIR}/bootstrap.db")
os.environ.setdefault("SECRET_KEY", "test-secret-key-with-at-least-32-characters-0001")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("LOG_JSON", "true")
os.environ.setdefault("OCR_ENABLED", "false")
os.environ.setdefault("LLM_PROVIDER", "extractive")

import httpx  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.core.container import Container  # noqa: E402
from app.main import create_app  # noqa: E402
from document_service.infrastructure.storage import InMemoryStorage  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from nexus_common.db.session import Database  # noqa: E402
from nexus_observability.metrics import NoOpMetrics  # noqa: E402


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=f"sqlite+aiosqlite:///{tmp_path}/nexus-test.db",
        secret_key="test-secret-key-with-at-least-32-characters-0002",
        rate_limit_enabled=False,
        log_json=False,
        auto_create_tables=True,
        audit_enabled=True,
        llm_provider="extractive",
        embedding_provider="hashing",
        ingestion_run_mode="inline",
        datasets_dir="benchmarks/datasets",
        agent_checkpoint_path=f"{tmp_path}/agent-checkpoints.sqlite",
        agent_execution_timeout_seconds=60.0,
    )


@pytest.fixture
async def container(settings: Settings) -> AsyncIterator[Container]:
    database = Database(settings.database_url)
    built = Container.build(
        settings, database=database, storage=InMemoryStorage(), metrics=NoOpMetrics()
    )
    await built.startup()
    try:
        yield built
    finally:
        await built.shutdown()


@pytest.fixture
def app(settings: Settings, container: Container) -> FastAPI:
    return create_app(settings, container)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver", timeout=30.0
    ) as async_client:
        yield async_client


class Account:
    """A registered account plus helpers for authenticated calls."""

    def __init__(self, client: httpx.AsyncClient, payload: dict) -> None:
        self._client = client
        self.payload = payload
        self.access_token: str = payload["tokens"]["access_token"]
        self.refresh_token: str = payload["tokens"]["refresh_token"]
        self.user_id = UUID(payload["user"]["id"])
        self.organization_id = UUID(payload["organization"]["id"])
        self.workspace_id = UUID(payload["workspace"]["id"])

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.access_token}"}

    def _headers(self, extra: dict[str, str] | None) -> dict[str, str]:
        return {**self.headers, **(extra or {})}

    async def post(self, url: str, **kwargs) -> httpx.Response:
        headers = self._headers(kwargs.pop("headers", None))
        return await self._client.post(url, headers=headers, **kwargs)

    async def get(self, url: str, **kwargs) -> httpx.Response:
        headers = self._headers(kwargs.pop("headers", None))
        return await self._client.get(url, headers=headers, **kwargs)

    async def delete(self, url: str, **kwargs) -> httpx.Response:
        headers = self._headers(kwargs.pop("headers", None))
        return await self._client.delete(url, headers=headers, **kwargs)

    async def patch(self, url: str, **kwargs) -> httpx.Response:
        headers = self._headers(kwargs.pop("headers", None))
        return await self._client.patch(url, headers=headers, **kwargs)

    async def put(self, url: str, **kwargs) -> httpx.Response:
        headers = self._headers(kwargs.pop("headers", None))
        return await self._client.put(url, headers=headers, **kwargs)


async def register_account(
    client: httpx.AsyncClient,
    *,
    email: str = "admin@nexuslabs.io",
    password: str = "NexusTestPass1",
    full_name: str = "Nexus Admin",
    organization_name: str = "Nexus Labs",
    workspace_name: str = "Knowledge Base",
) -> Account:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": full_name,
            "organization_name": organization_name,
            "workspace_name": workspace_name,
        },
    )
    assert response.status_code == 201, response.text
    return Account(client, response.json()["data"])


@pytest.fixture
async def account(client: httpx.AsyncClient) -> Account:
    return await register_account(client)


RETENTION_TEXT = (
    "Nexus AI retention policy. Customer documents are retained for 365 days after "
    "upload. Workspace administrators can request an earlier deletion through the "
    "settings page. Audit events are retained for 730 days because compliance requires "
    "a longer history than the documents themselves."
)

ACCESS_TEXT = (
    "Access control. Every request is scoped to one workspace. A member cannot read "
    "documents from another workspace, even inside the same organization. Roles are "
    "super admin, organization admin, workspace admin, member and viewer. Passwords are "
    "hashed with Argon2id and sessions use short-lived access tokens with refresh "
    "token rotation."
)

BACKUP_TEXT = (
    "Backup and recovery. Backups run every six hours. Restores are tested monthly on a "
    "staging deployment. The recovery time objective is four hours and the recovery "
    "point objective is six hours."
)

SAMPLE_TEXT = RETENTION_TEXT + "\n\n" + ACCESS_TEXT + "\n\n" + BACKUP_TEXT

SEED_DOCUMENTS: dict[str, str] = {
    "retention-policy.txt": RETENTION_TEXT,
    "access-control.txt": ACCESS_TEXT,
    "backup-guide.txt": BACKUP_TEXT,
}


async def upload_text(
    account: Account, filename: str, text: str) -> dict:
    """Upload a UTF-8 text document through the public API."""
    response = await account.post(
        "/api/v1/documents",
        files={"file": (filename, text.encode("utf-8"), "text/plain")},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]
