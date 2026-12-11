"""Ingestion application service (enqueue, status, retry)."""

from __future__ import annotations

from uuid import UUID

from nexus_common.audit import AuditWriter
from nexus_common.db.session import Database
from nexus_common.enums import IngestionState, Permission
from nexus_common.exceptions import ConflictError, NotFoundError
from nexus_contracts.ingestion import IngestionJobRead
from nexus_observability.logging import get_logger
from nexus_security.tenant import TenantContext

from ingestion_service.application.chunking import ChunkingConfig
from ingestion_service.application.pipeline import IngestionPipeline
from ingestion_service.application.runner import (
    BackgroundJobRunner,
    InlineJobRunner,
    JobRunner,
)
from ingestion_service.infrastructure.models import IngestionJob
from ingestion_service.infrastructure.repositories import IngestionRepository

logger = get_logger(__name__)


class IngestionService:
    def __init__(
        self,
        database: Database,
        pipeline: IngestionPipeline,
        *,
        runner: JobRunner | None = None,
        max_attempts: int = 3,
        run_mode: str = "inline",
        audit: AuditWriter | None = None,
    ) -> None:
        self._database = database
        self._pipeline = pipeline
        self._max_attempts = max_attempts
        self._audit = audit
        self._runner: JobRunner = runner or self._build_runner(run_mode)

    def _build_runner(self, run_mode: str) -> JobRunner:
        if run_mode == "background":
            return BackgroundJobRunner(self._pipeline.run, concurrency=1)
        return InlineJobRunner(self._pipeline.run)

    @property
    def runner_mode(self) -> str:
        return self._runner.mode

    async def enqueue(
        self,
        *,
        document_id: UUID,
        document_version_id: UUID,
        organization_id: UUID,
        workspace_id: UUID,
        requested_by: UUID | None = None,
        start: bool = True,
        force: bool = False,
    ) -> UUID:
        """Create (or reuse) the single job for a document version.

        Idempotent: one version has one job. A previously failed job is reset to
        ``pending`` and its attempt counter is kept. ``force`` resets even a
        succeeded job, which is what reprocessing needs.
        """
        async with self._database.transaction() as session:
            repository = IngestionRepository(session)
            existing = await repository.get_job_for_version(document_version_id)
            if existing is not None:
                if existing.state in (IngestionState.PENDING, IngestionState.RUNNING):
                    return existing.id
                if existing.state is IngestionState.SUCCEEDED and not force:
                    return existing.id
                existing.state = IngestionState.PENDING
                existing.error_message = None
                if force:
                    existing.attempts = 0
                job_id = existing.id
            else:
                job = await repository.add_job(
                    IngestionJob(
                        organization_id=organization_id,
                        workspace_id=workspace_id,
                        document_id=document_id,
                        document_version_id=document_version_id,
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

    async def get_job(self, tenant: TenantContext, job_id: UUID) -> IngestionJobRead:
        tenant.require(Permission.DOCUMENT_READ)
        async with self._database.read_only() as session:
            job = await IngestionRepository(session).get_job(job_id)
            if job is None or job.organization_id != tenant.organization_id:
                raise NotFoundError("Ingestion job not found.")
            tenant.assert_workspace_access(job.workspace_id)
            return self._to_read(job)

    async def list_jobs(
        self,
        tenant: TenantContext,
        *,
        document_id: UUID | None = None,
        limit: int = 20,
    ) -> list[IngestionJobRead]:
        tenant.require(Permission.DOCUMENT_READ)
        async with self._database.read_only() as session:
            jobs = await IngestionRepository(session).list_jobs(
                organization_id=tenant.organization_id,
                workspace_id=tenant.workspace_id,
                document_id=document_id,
                limit=min(limit, 100),
            )
            return [self._to_read(job) for job in jobs]

    async def retry(self, tenant: TenantContext, job_id: UUID) -> IngestionJobRead:
        tenant.require(Permission.DOCUMENT_INGEST)
        async with self._database.read_only() as session:
            job = await IngestionRepository(session).get_job(job_id)
            if job is None or job.organization_id != tenant.organization_id:
                raise NotFoundError("Ingestion job not found.")
            tenant.assert_workspace_access(job.workspace_id)
            if job.state is not IngestionState.FAILED:
                raise ConflictError(
                    "Only failed jobs can be retried.", code="job_not_retryable",
                    details={"state": job.state.value},
                )
            if job.attempts >= job.max_attempts:
                raise ConflictError(
                    "The maximum number of attempts was reached. Upload the document again.",
                    code="retry_limit_reached",
                    details={"attempts": job.attempts, "max_attempts": job.max_attempts},
                )

        await self._runner.submit(job_id)
        return await self.get_job(tenant, job_id)

    async def shutdown(self) -> None:
        await self._runner.shutdown()

    @staticmethod
    def _to_read(job: IngestionJob) -> IngestionJobRead:
        return IngestionJobRead(
            id=job.id,
            document_id=job.document_id,
            document_version_id=job.document_version_id,
            workspace_id=job.workspace_id,
            state=job.state,
            attempts=job.attempts,
            max_attempts=job.max_attempts,
            error_message=job.error_message,
            stats=job.stats or {},
            started_at=job.started_at,
            finished_at=job.finished_at,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )

    @staticmethod
    def chunking_settings() -> ChunkingConfig:
        return ChunkingConfig()


__all__ = ["IngestionService"]
