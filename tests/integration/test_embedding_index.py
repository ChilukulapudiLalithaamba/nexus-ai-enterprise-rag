"""Embedding persistence, index lifecycle, recovery and tenant isolation."""

from __future__ import annotations

import math
from uuid import UUID

import httpx
import pytest
import sqlalchemy as sa
from embedding_service.application.indexer import EmbeddingIndexer
from embedding_service.application.jobs import EmbeddingJobService
from embedding_service.infrastructure.models import ChunkEmbedding, EmbeddingIndex
from embedding_service.infrastructure.repositories import EmbeddingRepository
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_ai_core.embeddings.hashing import HashingEmbeddingProvider
from nexus_ai_core.exceptions import ProviderUnavailableError
from nexus_common.enums import EmbeddingJobKind
from nexus_common.exceptions import ConflictError

from conftest import RETENTION_TEXT, register_account, upload_text

UPDATED_TEXT = (
    RETENTION_TEXT
    + "\n\nLegal hold. Documents under a legal hold are not deleted automatically."
)


class FailingProvider(EmbeddingProvider):
    """Provider that fails every call, to exercise recovery paths."""

    name = "failing"
    version = "test"
    dimensions = 384

    def __init__(self) -> None:
        super().__init__(model="failing-model", dimensions=384)

    async def embed_documents(self, texts):  # type: ignore[override]
        raise ProviderUnavailableError("the embedding provider is down")

    async def embed_query(self, text):  # type: ignore[override]
        raise ProviderUnavailableError("the embedding provider is down")


async def _records(container, document_id: str) -> list[ChunkEmbedding]:
    async with container.database.read_only() as session:
        statement = sa.select(ChunkEmbedding).where(
            ChunkEmbedding.document_id == UUID(document_id)
        )
        return list((await session.execute(statement)).scalars().all())


async def test_ingestion_persists_embedding_records(account, container) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    document = accepted["document"]

    rows = await _records(container, document["id"])
    assert rows, "ingestion must persist embedding records"
    assert len(rows) == document["chunk_count"]
    by_chunk = {row.chunk_id for row in rows}
    assert len(by_chunk) == len(rows), "one embedding per chunk"

    for row in rows:
        assert row.embedding_model == "hashing-lexical"
        assert row.embedding_model_version == "1.0.0"
        assert row.embedding_provider == "hashing"
        assert row.embedding_dimension == 384
        assert len(row.embedding) == 384
        assert len(row.content_checksum) == 64
        assert row.organization_id == account.organization_id
        assert row.workspace_id == account.workspace_id
        assert all(math.isfinite(value) for value in row.embedding)

    status = await account.get(f"/api/v1/embeddings/documents/{document['id']}")
    assert status.status_code == 200, status.text
    data = status.json()["data"]
    assert data["ready"] is True
    assert data["chunk_count"] == data["embedded_chunks"]
    assert data["model"] == "hashing-lexical"
    assert data["index"]["status"] == "ready"

    workspace = await account.get("/api/v1/embeddings/index")
    assert workspace.status_code == 200
    assert workspace.json()["data"]["ready"] is True

    health = await account.get("/api/v1/embeddings/health")
    assert health.status_code == 200
    body = health.json()["data"]
    assert body["provider"] == "hashing"
    assert body["provider_healthy"] is True
    assert body["model_available"] is True
    assert body["dimension"] == 384


async def test_incremental_index_reuses_unchanged_vectors(account, container) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    document = accepted["document"]
    before = await _records(container, document["id"])

    response = await account.post(f"/api/v1/embeddings/documents/{document['id']}")
    assert response.status_code == 202, response.text
    job = response.json()["data"]
    assert job["state"] == "succeeded"
    assert job["kind"] == "document"
    assert job["stats"]["reused"] == len(before)
    assert job["stats"]["indexed"] == 0

    after = await _records(container, document["id"])
    assert len(after) == len(before), "a re-index must not duplicate embeddings"


async def test_workspace_rebuild_reports_ready_index(account) -> None:
    await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    accepted = await upload_text(
        account,
        "backup-guide.txt",
        "Backup and recovery. Backups run every six hours and restores are tested monthly.",
    )

    response = await account.post("/api/v1/embeddings/index/rebuild")
    assert response.status_code == 202, response.text
    job = response.json()["data"]
    assert job["state"] == "succeeded"
    assert job["kind"] == "workspace"
    assert job["stats"]["documents"] == 2
    assert job["stats"]["reused"] >= accepted["document"]["chunk_count"]

    workspace = await account.get("/api/v1/embeddings/index")
    data = workspace.json()["data"]
    assert data["ready"] is True
    assert data["index"]["status"] == "ready"
    assert data["index"]["active_embeddings"] == data["chunk_count"]


async def test_new_version_removes_superseded_embeddings(account, container) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    document_id = accepted["document"]["id"]
    first_version_id = (
        await account.get(f"/api/v1/documents/{document_id}")
    ).json()["data"]["versions"][0]["id"]

    response = await account.post(
        f"/api/v1/documents/{document_id}/versions",
        files={"file": ("retention-v2.txt", UPDATED_TEXT.encode(), "text/plain")},
    )
    assert response.status_code == 201, response.text
    second_version_id = response.json()["data"]["id"]

    rows = await _records(container, document_id)
    assert rows
    assert {str(row.document_version_id) for row in rows} == {second_version_id}
    assert all(str(row.document_version_id) != first_version_id for row in rows)

    detail = (await account.get(f"/api/v1/documents/{document_id}")).json()["data"]
    assert len(rows) == detail["document"]["chunk_count"]

    search = await account.post("/api/v1/search", json={"query": "legal hold"})
    assert search.status_code == 200
    assert search.json()["data"]["results"], "the current version stays searchable"


async def test_cross_tenant_embedding_access_is_denied(
    client: httpx.AsyncClient, account, container
) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    document_id = accepted["document"]["id"]
    job = (
        await account.post(f"/api/v1/embeddings/documents/{document_id}")
    ).json()["data"]

    other = await register_account(
        client,
        email="other@example.com",
        organization_name="Other Org",
        workspace_name="Other Space",
    )

    assert (
        await other.get(f"/api/v1/embeddings/documents/{document_id}")
    ).status_code == 404
    assert (
        await other.post(f"/api/v1/embeddings/documents/{document_id}")
    ).status_code == 404
    assert (await other.get(f"/api/v1/embeddings/jobs/{job['id']}")).status_code == 404

    async with container.database.read_only() as session:
        repository = EmbeddingRepository(session)
        stolen = await repository.list_records(
            organization_id=other.organization_id, workspace_id=other.workspace_id
        )
        owned = await repository.list_records(
            organization_id=account.organization_id, workspace_id=account.workspace_id
        )
    assert stolen == []
    assert owned, "the owning tenant still sees its rows"


async def test_failed_embedding_job_keeps_existing_vectors(account, container) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    document_id = UUID(accepted["document"]["id"])
    before = await _records(container, str(document_id))

    failing_indexer = EmbeddingIndexer(container.database, FailingProvider())
    jobs = EmbeddingJobService(container.database, failing_indexer, max_attempts=1)
    job_id = await jobs.enqueue(
        organization_id=account.organization_id,
        workspace_id=account.workspace_id,
        kind=EmbeddingJobKind.DOCUMENT,
        document_id=document_id,
    )

    job = await jobs.get(job_id)
    assert job is not None
    assert job.state.value == "failed"
    assert job.error_message and "down" in job.error_message
    assert job.stats["error_type"] == "ProviderUnavailableError"

    after = await _records(container, str(document_id))
    assert len(after) == len(before), "a failed run must not delete good vectors"
    assert {row.embedding_model for row in after} == {"hashing-lexical"}

    with pytest.raises(ConflictError):
        await jobs.retry(job_id)

    async with container.database.read_only() as session:
        index = (
            await session.execute(
                sa.select(EmbeddingIndex).where(
                    EmbeddingIndex.organization_id == account.organization_id,
                    EmbeddingIndex.workspace_id == account.workspace_id,
                )
            )
        ).scalar_one_or_none()
    assert index is not None
    assert index.status.value == "failed"
    await jobs.shutdown()


async def test_hasher_vectors_are_not_random(container) -> None:
    provider = HashingEmbeddingProvider()
    first = await provider.embed_query("retention policy")
    second = await provider.embed_query("retention policy")
    assert first == second
