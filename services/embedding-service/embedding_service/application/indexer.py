"""Embedding generation and vector index lifecycle.

One class owns the rules for producing and storing vectors:

* vectors come from the configured provider, never from a random source,
* an unchanged chunk under the same model configuration is not embedded again,
* a superseded version's vectors are deleted, so retrieval cannot see them,
* an index row records the model, dimension, type and health,
* a failed run keeps the previous vectors and marks the index ``failed``.

pgvector does the search; this module decides *what* is stored there.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any
from uuid import UUID

from document_service.infrastructure.models import DocumentChunk
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_ai_core.embeddings.batching import BatchConfig, EmbeddingBatcher, EmbeddingBatchResult
from nexus_ai_core.embeddings.normalization import content_checksum, normalize_text
from nexus_ai_core.exceptions import EmbeddingDimensionError
from nexus_common.constants import DEFAULT_EMBEDDING_DIMENSIONS
from nexus_common.db.session import Database
from nexus_common.enums import EmbeddingIndexStatus
from nexus_common.exceptions import AppError, NotFoundError, ValidationError
from nexus_common.time import utcnow
from nexus_observability.logging import get_logger
from nexus_observability.metrics import Metrics, NoOpMetrics
from sqlalchemy.ext.asyncio import AsyncSession

from embedding_service.infrastructure.models import ChunkEmbedding
from embedding_service.infrastructure.repositories import EmbeddingRepository

logger = get_logger(__name__)

INDEX_TYPES: tuple[str, ...] = ("hnsw", "ivfflat", "flat")

#: Default build parameters per index type. HNSW is the default because it keeps
#: recall high after incremental inserts; IVFFlat must be rebuilt more often.
DEFAULT_INDEX_PARAMETERS: dict[str, dict[str, Any]] = {
    "hnsw": {"m": 16, "ef_construction": 64, "distance": "cosine"},
    "ivfflat": {"lists": 100, "distance": "cosine"},
    "flat": {"distance": "cosine"},
}


@dataclass(frozen=True)
class EmbeddingStats:
    """What one embedding pass did."""

    indexed: int = 0
    reused: int = 0
    batches: int = 0
    retries: int = 0
    duration_ms: float = 0.0
    provider: str = ""
    model: str = ""
    model_version: str = ""
    dimension: int = 0
    documents: int = 0

    def plus(self, other: EmbeddingStats) -> EmbeddingStats:
        return EmbeddingStats(
            indexed=self.indexed + other.indexed,
            reused=self.reused + other.reused,
            batches=self.batches + other.batches,
            retries=self.retries + other.retries,
            duration_ms=round(self.duration_ms + other.duration_ms, 2),
            provider=other.provider or self.provider,
            model=other.model or self.model,
            model_version=other.model_version or self.model_version,
            dimension=other.dimension or self.dimension,
            documents=self.documents + other.documents,
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "indexed": self.indexed,
            "reused": self.reused,
            "batches": self.batches,
            "retries": self.retries,
            "duration_ms": self.duration_ms,
            "provider": self.provider,
            "model": self.model,
            "model_version": self.model_version,
            "dimension": self.dimension,
            "documents": self.documents,
        }


@dataclass(frozen=True)
class IndexSnapshot:
    """Detached view of the index row, safe to read after the session closes."""

    name: str
    status: EmbeddingIndexStatus
    provider: str
    model: str
    model_version: str
    dimension: int
    index_type: str
    index_parameters: dict[str, Any] = field(default_factory=dict)
    active_embeddings: int = 0
    stale_embeddings: int = 0
    last_built_at: datetime | None = None
    last_error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status.value,
            "provider": self.provider,
            "model": self.model,
            "model_version": self.model_version,
            "dimension": self.dimension,
            "index_type": self.index_type,
            "index_parameters": self.index_parameters,
            "active_embeddings": self.active_embeddings,
            "stale_embeddings": self.stale_embeddings,
            "last_built_at": self.last_built_at,
            "last_error": self.last_error,
        }


class EmbeddingIndexer:
    def __init__(
        self,
        database: Database,
        provider: EmbeddingProvider,
        *,
        batch_size: int = 32,
        max_attempts: int = 3,
        index_name: str = "default",
        index_type: str = "hnsw",
        index_parameters: dict[str, Any] | None = None,
        metrics: Metrics | None = None,
        batcher: EmbeddingBatcher | None = None,
    ) -> None:
        if provider.dimensions != DEFAULT_EMBEDDING_DIMENSIONS:
            raise EmbeddingDimensionError(
                "The embedding provider dimension does not match the vector column.",
                details={
                    "provider_dimensions": provider.dimensions,
                    "index_dimensions": DEFAULT_EMBEDDING_DIMENSIONS,
                },
            )
        if index_type not in INDEX_TYPES:
            raise ValueError(f"index_type must be one of {INDEX_TYPES}")
        self._database = database
        self._provider = provider
        self._index_name = index_name
        self._index_type = index_type
        self._index_parameters = {
            **DEFAULT_INDEX_PARAMETERS[index_type],
            **(index_parameters or {}),
        }
        self._metrics: Metrics = metrics or NoOpMetrics()
        self._batcher = batcher or EmbeddingBatcher(
            provider, config=BatchConfig(batch_size=batch_size, max_attempts=max_attempts)
        )

    # -------------------------------------------------------------- identity
    @property
    def provider(self) -> EmbeddingProvider:
        return self._provider

    @property
    def index_type(self) -> str:
        return self._index_type

    @property
    def index_parameters(self) -> dict[str, Any]:
        return dict(self._index_parameters)

    def _labels(self) -> dict[str, str]:
        return {"provider": self._provider.name, "model": self._provider.model}

    # ----------------------------------------------------------- generation
    async def record_version(
        self,
        session: AsyncSession,
        *,
        chunks: Sequence[DocumentChunk],
        organization_id: UUID,
        workspace_id: UUID,
    ) -> EmbeddingStats:
        """Store vectors for *chunks* inside the caller's transaction.

        Unchanged chunks are reused, so a retry does not spend CPU twice. The
        caller's transaction means a failed provider call rolls back with the
        rest of the ingestion step, leaving the last good version intact.
        """
        if not chunks:
            return self._empty_stats()

        started = time.perf_counter()
        repository = EmbeddingRepository(session)
        model = self._provider.model
        model_version = self._provider.version
        existing = await repository.existing_for_chunks(
            [chunk.id for chunk in chunks], model=model, model_version=model_version
        )

        pending: list[tuple[DocumentChunk, str]] = []
        reused = 0
        for chunk in chunks:
            checksum = content_checksum(chunk.content)
            current = existing.get(chunk.id)
            if (
                current is not None
                and current.content_checksum == checksum
                and current.embedding_dimension == self._provider.dimensions
                and len(current.embedding) == self._provider.dimensions
            ):
                chunk.embedding = list(current.embedding)
                reused += 1
                continue
            pending.append((chunk, checksum))

        result: EmbeddingBatchResult | None = None
        if pending:
            result = await self._batcher.embed([chunk.content for chunk, _ in pending])

        now = utcnow()
        rows: list[ChunkEmbedding] = []
        for position, (chunk, checksum) in enumerate(pending):
            vector = result.vectors[position] if result else []
            chunk.embedding = vector
            rows.append(
                ChunkEmbedding(
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    document_version_id=chunk.document_version_id,
                    organization_id=organization_id,
                    workspace_id=workspace_id,
                    embedding_provider=self._provider.name,
                    embedding_model=model,
                    embedding_model_version=model_version,
                    embedding_dimension=self._provider.dimensions,
                    embedding=vector,
                    content_checksum=checksum,
                    chunk_checksum=chunk.checksum,
                    source_chars=len(normalize_text(chunk.content)),
                    embedding_metadata={
                        "parser_version": (chunk.chunk_metadata or {}).get("parser_version"),
                        "is_parent": chunk.is_parent,
                        "ordinal": chunk.ordinal,
                    },
                    created_at=now,
                    updated_at=now,
                )
            )

        await repository.delete_for_chunks(
            [chunk.id for chunk, _ in pending], model=model, model_version=model_version
        )
        await repository.add_all(rows)

        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        stats = EmbeddingStats(
            indexed=len(rows),
            reused=reused,
            batches=result.batch_count if result else 0,
            retries=result.retries if result else 0,
            duration_ms=duration_ms,
            provider=self._provider.name,
            model=model,
            model_version=model_version,
            dimension=self._provider.dimensions,
        )
        if stats.indexed:
            self._metrics.increment(
                "embeddings_generated_total", labels=self._labels(), value=stats.indexed
            )
            self._metrics.observe(
                "embedding_duration_seconds", duration_ms / 1000, labels=self._labels()
            )
        if result is not None:
            self._metrics.observe(
                "embedding_batch_size",
                len(result.vectors) / max(result.batch_count, 1),
                labels=self._labels(),
            )
        return stats

    # ------------------------------------------------------------- indexing
    async def purge_document_versions(
        self,
        session: AsyncSession,
        *,
        organization_id: UUID,
        workspace_id: UUID,
        document_id: UUID,
    ) -> int:
        """Drop vectors of superseded versions inside the caller's transaction."""
        await session.flush()
        return await EmbeddingRepository(session).delete_obsolete_for_document(
            document_id, organization_id=organization_id, workspace_id=workspace_id
        )

    async def index_document(
        self, *, organization_id: UUID, workspace_id: UUID, document_id: UUID
    ) -> EmbeddingStats:
        """Incrementally index the current version of one document."""
        async with self._database.transaction() as session:
            repository = EmbeddingRepository(session)
            document = await repository.get_document(
                document_id, organization_id=organization_id, workspace_id=workspace_id
            )
            if document is None:
                raise NotFoundError("Document not found.")
            chunks = await repository.current_chunks(
                organization_id=organization_id,
                workspace_id=workspace_id,
                document_id=document_id,
            )
            if not chunks:
                raise ValidationError(
                    "This document has no processed chunks to embed.",
                    code="no_indexable_chunks",
                    details={"document_id": str(document_id)},
                )
            await repository.delete_obsolete_for_document(
                document_id, organization_id=organization_id, workspace_id=workspace_id
            )
            stats = await self.record_version(
                session,
                chunks=chunks,
                organization_id=organization_id,
                workspace_id=workspace_id,
            )
        await self.refresh_index(organization_id=organization_id, workspace_id=workspace_id)
        return EmbeddingStats(
            indexed=stats.indexed,
            reused=stats.reused,
            batches=stats.batches,
            retries=stats.retries,
            duration_ms=stats.duration_ms,
            provider=stats.provider,
            model=stats.model,
            model_version=stats.model_version,
            dimension=stats.dimension,
            documents=1,
        )

    async def rebuild(self, *, organization_id: UUID, workspace_id: UUID) -> EmbeddingStats:
        """Re-embed every current chunk in one workspace."""
        started = time.perf_counter()
        self._metrics.increment("embedding_index_rebuilds_total", labels=self._labels())
        async with self._database.transaction() as session:
            document_ids = await EmbeddingRepository(session).list_document_ids(
                organization_id=organization_id, workspace_id=workspace_id
            )

        totals = self._empty_stats()
        for document_id in document_ids:
            try:
                stats = await self.index_document(
                    organization_id=organization_id,
                    workspace_id=workspace_id,
                    document_id=document_id,
                )
            except ValidationError:
                # An uploaded but not yet processed document has nothing to embed.
                continue
            totals = totals.plus(stats)

        async with self._database.transaction() as session:
            repository = EmbeddingRepository(session)
            await repository.delete_obsolete(
                organization_id=organization_id, workspace_id=workspace_id
            )
            await repository.delete_other_models(
                organization_id=organization_id,
                workspace_id=workspace_id,
                model=self._provider.model,
                model_version=self._provider.version,
            )
        await self.refresh_index(organization_id=organization_id, workspace_id=workspace_id)
        logger.info(
            "embedding index rebuilt",
            extra={
                "workspace_id": str(workspace_id),
                "documents": totals.documents,
                "indexed": totals.indexed,
                "reused": totals.reused,
                "total_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
        return EmbeddingStats(
            indexed=totals.indexed,
            reused=totals.reused,
            batches=totals.batches,
            retries=totals.retries,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
            provider=totals.provider,
            model=totals.model,
            model_version=totals.model_version,
            dimension=totals.dimension,
            documents=len(document_ids),
        )

    async def purge_obsolete(self, *, organization_id: UUID, workspace_id: UUID) -> int:
        async with self._database.transaction() as session:
            deleted = await EmbeddingRepository(session).delete_obsolete(
                organization_id=organization_id, workspace_id=workspace_id
            )
        await self.refresh_index(organization_id=organization_id, workspace_id=workspace_id)
        return deleted

    # ---------------------------------------------------------------- status
    async def refresh_index(
        self, *, organization_id: UUID, workspace_id: UUID
    ) -> IndexSnapshot:
        async with self._database.transaction() as session:
            repository = EmbeddingRepository(session)
            active = await repository.count_active(
                organization_id=organization_id,
                workspace_id=workspace_id,
                model=self._provider.model,
                model_version=self._provider.version,
            )
            stale = await repository.count_stale(
                organization_id=organization_id, workspace_id=workspace_id
            )
            total = await repository.count_current_chunks(
                organization_id=organization_id, workspace_id=workspace_id
            )
            if total == 0:
                status = EmbeddingIndexStatus.EMPTY
            elif active >= total:
                status = EmbeddingIndexStatus.READY
            else:
                status = EmbeddingIndexStatus.STALE
            index = await repository.upsert_index(
                organization_id=organization_id,
                workspace_id=workspace_id,
                name=self._index_name,
                values={
                    "embedding_provider": self._provider.name,
                    "embedding_model": self._provider.model,
                    "embedding_model_version": self._provider.version,
                    "embedding_dimension": self._provider.dimensions,
                    "index_type": self._index_type,
                    "index_parameters": self._index_parameters,
                    "status": status,
                    "active_embeddings": active,
                    "stale_embeddings": stale,
                    "last_built_at": utcnow() if status is EmbeddingIndexStatus.READY else None,
                    "last_error": None,
                },
            )
            return self._snapshot(index)

    async def mark_failed(
        self, *, organization_id: UUID, workspace_id: UUID, error: str
    ) -> IndexSnapshot:
        self._metrics.increment("embedding_failures_total", labels=self._labels())
        async with self._database.transaction() as session:
            repository = EmbeddingRepository(session)
            active = await repository.count_active(
                organization_id=organization_id,
                workspace_id=workspace_id,
                model=self._provider.model,
                model_version=self._provider.version,
            )
            stale = await repository.count_stale(
                organization_id=organization_id, workspace_id=workspace_id
            )
            index = await repository.upsert_index(
                organization_id=organization_id,
                workspace_id=workspace_id,
                name=self._index_name,
                values={
                    "embedding_provider": self._provider.name,
                    "embedding_model": self._provider.model,
                    "embedding_model_version": self._provider.version,
                    "embedding_dimension": self._provider.dimensions,
                    "index_type": self._index_type,
                    "index_parameters": self._index_parameters,
                    "status": EmbeddingIndexStatus.FAILED,
                    "active_embeddings": active,
                    "stale_embeddings": stale,
                    "last_error": error[:990],
                },
            )
            return self._snapshot(index)

    async def status(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID,
        document_id: UUID | None = None,
        refresh: bool = False,
    ) -> dict[str, Any]:
        async with self._database.read_only() as session:
            repository = EmbeddingRepository(session)
            chunk_count = await repository.count_current_chunks(
                organization_id=organization_id,
                workspace_id=workspace_id,
                document_id=document_id,
            )
            embedded = await repository.count_active(
                organization_id=organization_id,
                workspace_id=workspace_id,
                model=self._provider.model,
                model_version=self._provider.version,
                document_id=document_id,
            )
            index = await repository.get_index(
                organization_id=organization_id,
                workspace_id=workspace_id,
                name=self._index_name,
            )

        if refresh:
            snapshot = await self.refresh_index(
                organization_id=organization_id, workspace_id=workspace_id
            )
        else:
            # Derive a live status so a workspace that never ran a rebuild still
            # reports the truth instead of a stale "empty" state.
            snapshot = self._snapshot(index) if index is not None else self._empty_snapshot()
            snapshot = replace(
                snapshot,
                status=(
                    EmbeddingIndexStatus.EMPTY
                    if chunk_count == 0
                    else EmbeddingIndexStatus.READY
                    if embedded >= chunk_count
                    else EmbeddingIndexStatus.STALE
                ),
                active_embeddings=embedded,
            )
        return {
            "index": snapshot.as_dict(),
            "chunk_count": chunk_count,
            "embedded_chunks": embedded,
            "ready": chunk_count > 0 and embedded >= chunk_count,
        }

    async def health(self) -> dict[str, Any]:
        """Provider and model diagnostics without touching document content."""
        provider_healthy = await self._provider.health()
        model_available = False
        error: str | None = None
        if provider_healthy:
            try:
                await self._provider.ensure_model()
                model_available = True
            except AppError as exc:
                error = exc.message
            except Exception as exc:  # pragma: no cover - provider specific
                error = f"{type(exc).__name__}: {exc}"[:240]
        return {
            "provider": self._provider.name,
            "model": self._provider.model,
            "model_version": self._provider.version,
            "dimension": self._provider.dimensions,
            "provider_healthy": provider_healthy,
            "model_available": model_available,
            "index_type": self._index_type,
            "index_parameters": self._index_parameters,
            "ready": provider_healthy and model_available,
            "error": error,
        }

    # ---------------------------------------------------------------- helpers
    def _empty_stats(self) -> EmbeddingStats:
        return EmbeddingStats(
            provider=self._provider.name,
            model=self._provider.model,
            model_version=self._provider.version,
            dimension=self._provider.dimensions,
        )

    def _snapshot(self, index: Any) -> IndexSnapshot:
        return IndexSnapshot(
            name=index.name,
            status=EmbeddingIndexStatus(index.status),
            provider=index.embedding_provider,
            model=index.embedding_model,
            model_version=index.embedding_model_version,
            dimension=index.embedding_dimension,
            index_type=index.index_type,
            index_parameters=dict(index.index_parameters or {}),
            active_embeddings=index.active_embeddings,
            stale_embeddings=index.stale_embeddings,
            last_built_at=index.last_built_at,
            last_error=index.last_error,
        )

    def _empty_snapshot(self) -> IndexSnapshot:
        return IndexSnapshot(
            name=self._index_name,
            status=EmbeddingIndexStatus.EMPTY,
            provider=self._provider.name,
            model=self._provider.model,
            model_version=self._provider.version,
            dimension=self._provider.dimensions,
            index_type=self._index_type,
            index_parameters=self._index_parameters,
        )


__all__ = [
    "DEFAULT_INDEX_PARAMETERS",
    "INDEX_TYPES",
    "EmbeddingIndexer",
    "EmbeddingStats",
    "IndexSnapshot",
]
