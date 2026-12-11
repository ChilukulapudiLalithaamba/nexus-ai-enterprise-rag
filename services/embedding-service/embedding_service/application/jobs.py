"""Embedding jobs.

Embedding runs as its own job type so a re-index never re-parses a document and
a parsing failure never hides an embedding failure. The execution model is the
one Phase 3 already uses (inline or asyncio background with bounded
concurrency), not a second queue system.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from ingestion_service.application.runner import (
    BackgroundJobRunner,
    InlineJobRunner,
    JobRunner,
)
from nexus_common.db.session import Database
from nexus_common.enums import EmbeddingJobKind, IngestionState
from nexus_common.exceptions import AppError, ConflictError, NotFoundError, ValidationError
from nexus_common.time import utcnow
from nexus_observability.logging import get_logger

from embedding_service.application.indexer import EmbeddingIndexer, EmbeddingStats
from embedding_service.infrastructure.models import EmbeddingJob
from embedding_service.infrastructure.repositories import EmbeddingJobRepository

logger = get_logger(__name__)


@dataclass(frozen=True)
class _JobContext:
    job_id: UUID
    organization_id: UUID
    workspace_id: UUID
    document_id: UUID | None
    kind: EmbeddingJobKind


class EmbeddingJobService:
    def __init__(
        self,
        database: Database,
        indexer: EmbeddingIndexer,
        *,
        run_mode: str = "inline",
        max_attempts: int = 3,
        concurrency: int = 1,
        runner: JobRunner | None = None,
    ) -> None:
        self._database = database
        self._indexer = indexer
        self._max_attempts = max_attempts
        self._runner: JobRunner = runner or self._build_runner(run_mode, concurrency)

    def _build_runner(self, run_mode: str, concurrency: int) -> JobRunner:
        if run_mode == "background":
            return BackgroundJobRunner(self.run, concurrency=concurrency)
        return InlineJobRunner(self.run)

    @property
    def runner_mode(self) -> str:
        return self._runner.mode

    async def enqueue(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID,
        kind: EmbeddingJobKind,
        document_id: UUID | None = None,
        requested_by: UUID | None = None,
        start: bool = True,
    ) -> UUID:
        """Create or reuse the active job for this document or workspace."""
        if kind is EmbeddingJobKind.DOCUMENT and document_id is None:
            raise ValidationError("A document embedding job needs a document id.")
        async with self._database.transaction() as session:
            repository = EmbeddingJobRepository(session)
            existing = await repository.find_active(
                organization_id=organization_id,
                workspace_id=workspace_id,
                kind=kind.value,
                document_id=document_id,
            )
            if existing is not None:
                job_id = existing.id
            else:
                job = await repository.add(
                    EmbeddingJob(
                        organization_id=organization_id,
                        workspace_id=workspace_id,
                        document_id=document_id,
                        kind=kind,
                        requested_by=requested_by,
                        state=IngestionState.PENDING,
                        attempts=0,
                        max_attempts=self._max_attempts,
                        stats={},
                    )
                )
                job_id = job.id
        if start:
            await self._runner.submit(job_id)
        return job_id

    async def get(self, job_id: UUID) -> EmbeddingJob | None:
        async with self._database.read_only() as session:
            return await EmbeddingJobRepository(session).get(job_id)

    async def list(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID,
        document_id: UUID | None = None,
        limit: int = 20,
    ) -> list[EmbeddingJob]:
        async with self._database.read_only() as session:
            return await EmbeddingJobRepository(session).list(
                organization_id=organization_id,
                workspace_id=workspace_id,
                document_id=document_id,
                limit=min(limit, 100),
            )

    async def retry(self, job_id: UUID) -> None:
        async with self._database.read_only() as session:
            job = await EmbeddingJobRepository(session).get(job_id)
            if job is None:
                raise NotFoundError("Embedding job not found.")
            if job.state is not IngestionState.FAILED:
                raise ConflictError(
                    "Only failed embedding jobs can be retried.",
                    code="job_not_retryable",
                    details={"state": job.state.value},
                )
            if job.attempts >= job.max_attempts:
                raise ConflictError(
                    "The maximum number of attempts was reached. Queue a rebuild instead.",
                    code="retry_limit_reached",
                    details={"attempts": job.attempts, "max_attempts": job.max_attempts},
                )
        await self._runner.submit(job_id)

    async def run(self, job_id: UUID) -> None:
        context = await self._start(job_id)
        if context is None:
            return

        try:
            if context.kind is EmbeddingJobKind.DOCUMENT and context.document_id is not None:
                stats = await self._indexer.index_document(
                    organization_id=context.organization_id,
                    workspace_id=context.workspace_id,
                    document_id=context.document_id,
                )
            else:
                stats = await self._indexer.rebuild(
                    organization_id=context.organization_id,
                    workspace_id=context.workspace_id,
                )
        except Exception as exc:
            await self._fail(context, exc)
            logger.warning(
                "embedding job failed",
                extra={
                    "job_id": str(job_id),
                    "kind": context.kind.value,
                    "error_type": type(exc).__name__,
                },
            )
            if not isinstance(exc, AppError):
                raise
            return

        await self._succeed(context, stats)
        logger.info(
            "embedding job succeeded",
            extra={
                "job_id": str(job_id),
                "kind": context.kind.value,
                "indexed": stats.indexed,
                "reused": stats.reused,
                "duration_ms": stats.duration_ms,
            },
        )

    async def shutdown(self) -> None:
        await self._runner.shutdown()

    # ----------------------------------------------------------- persistence
    async def _start(self, job_id: UUID) -> _JobContext | None:
        async with self._database.transaction() as session:
            repository = EmbeddingJobRepository(session)
            job = await repository.get(job_id)
            if job is None:
                raise NotFoundError("Embedding job not found.")
            if job.state is IngestionState.SUCCEEDED:
                return None
            job.state = IngestionState.RUNNING
            job.attempts += 1
            job.started_at = utcnow()
            job.finished_at = None
            job.error_message = None
            return _JobContext(
                job_id=job_id,
                organization_id=job.organization_id,
                workspace_id=job.workspace_id,
                document_id=job.document_id,
                kind=EmbeddingJobKind(job.kind),
            )

    async def _succeed(self, context: _JobContext, stats: EmbeddingStats) -> None:
        now = utcnow()
        async with self._database.transaction() as session:
            job = await EmbeddingJobRepository(session).get(context.job_id)
            if job is None:
                return
            job.state = IngestionState.SUCCEEDED
            job.finished_at = now
            job.error_message = None
            job.stats = stats.as_dict()

    async def _fail(self, context: _JobContext, exc: Exception) -> None:
        message = str(exc)[:990] if str(exc) else type(exc).__name__
        try:
            await self._indexer.mark_failed(
                organization_id=context.organization_id,
                workspace_id=context.workspace_id,
                error=message,
            )
            async with self._database.transaction() as session:
                job = await EmbeddingJobRepository(session).get(context.job_id)
                if job is None:
                    return
                job.state = IngestionState.FAILED
                job.finished_at = utcnow()
                job.error_message = message
                job.stats = {**(job.stats or {}), "error_type": type(exc).__name__}
        except Exception:
            logger.exception(
                "could not record embedding failure", extra={"job_id": str(context.job_id)}
            )

    async def purge(self, *, organization_id: UUID, workspace_id: UUID) -> int:
        return await self._indexer.purge_obsolete(
            organization_id=organization_id, workspace_id=workspace_id
        )


__all__ = ["EmbeddingJobService"]
