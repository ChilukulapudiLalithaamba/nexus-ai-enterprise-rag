"""Ingestion pipeline.

Upload → validation → file storage → text extraction → cleaning → chunking →
metadata → embedding → indexing → status.

Validation and file storage happen in the document service; this pipeline starts
from the stored version and owns everything after it. Steps are wrapped so a
failure is recorded on the job and the document, never lost.
"""

from __future__ import annotations

import time
from datetime import datetime
from uuid import UUID

from document_service.infrastructure.models import DocumentChunk
from document_service.infrastructure.storage import StorageBackend
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_ai_core.exceptions import EmbeddingDimensionError
from nexus_common.audit import AuditWriter, NullAuditWriter
from nexus_common.constants import DEFAULT_EMBEDDING_DIMENSIONS
from nexus_common.db.session import Database
from nexus_common.enums import DocumentStatus, IngestionState
from nexus_common.exceptions import AppError, NotFoundError, ValidationError
from nexus_common.time import utcnow
from nexus_observability.logging import get_logger

from ingestion_service.application.chunking import ChunkingConfig, chunk_text
from ingestion_service.infrastructure.extractors import (
    OcrEngine,
    extension_of,
    extract_text,
)
from ingestion_service.infrastructure.repositories import IngestionRepository

logger = get_logger(__name__)

EMBEDDING_BATCH_SIZE = 32


class IngestionPipeline:
    def __init__(
        self,
        database: Database,
        storage: StorageBackend,
        embeddings: EmbeddingProvider,
        *,
        chunking: ChunkingConfig | None = None,
        ocr: OcrEngine | None = None,
        audit: AuditWriter | None = None,
    ) -> None:
        self._database = database
        self._storage = storage
        self._embeddings = embeddings
        self._chunking = chunking or ChunkingConfig()
        self._ocr = ocr
        self._audit: AuditWriter = audit or NullAuditWriter()

    async def run(self, job_id: UUID) -> None:
        job_meta = await self._start(job_id)
        if job_meta is None:
            return

        started = time.perf_counter()
        try:
            document_id, version_id, storage_key, filename, organization_id, workspace_id = (
                job_meta
            )
            data = await self._storage.read(storage_key)
            extension = extension_of(filename)

            extract_started = time.perf_counter()
            extracted = await extract_text(
                extension, data, filename=filename, ocr=self._ocr
            )
            extract_ms = round((time.perf_counter() - extract_started) * 1000, 2)

            if extracted.char_count == 0:
                raise ValidationError(
                    "No text could be extracted from this document. "
                    "If it is a scanned PDF, enable OCR.",
                    code="no_extractable_text",
                )

            chunks = chunk_text(
                [(section.text, section.page_number, section.section) for section in extracted.sections],
                self._chunking,
            )
            if not chunks:
                raise ValidationError(
                    "The document produced no chunks.", code="no_chunks_produced"
                )

            if self._embeddings.dimensions != DEFAULT_EMBEDDING_DIMENSIONS:
                raise EmbeddingDimensionError(
                    "The configured embedding provider does not match the vector column.",
                    details={
                        "provider_dimensions": self._embeddings.dimensions,
                        "index_dimensions": DEFAULT_EMBEDDING_DIMENSIONS,
                    },
                )

            embed_started = time.perf_counter()
            vectors: list[list[float]] = []
            for start in range(0, len(chunks), EMBEDDING_BATCH_SIZE):
                batch = chunks[start : start + EMBEDDING_BATCH_SIZE]
                vectors.extend(
                    await self._embeddings.embed_documents([chunk.content for chunk in batch])
                )
            embed_ms = round((time.perf_counter() - embed_started) * 1000, 2)

            if len(vectors) != len(chunks):
                raise ValidationError(
                    "The embedding provider returned an unexpected number of vectors.",
                    code="embedding_count_mismatch",
                )

            now = utcnow()
            records = [
                DocumentChunk(
                    document_id=document_id,
                    document_version_id=version_id,
                    organization_id=organization_id,
                    workspace_id=workspace_id,
                    ordinal=chunk.ordinal,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    char_count=chunk.char_count,
                    page_number=chunk.page_number,
                    section=chunk.section,
                    embedding=vector,
                    chunk_metadata={
                        "embedding_provider": self._embeddings.name,
                        "embedding_model": self._embeddings.model,
                        "chunk_size": self._chunking.chunk_size,
                        "chunk_overlap": self._chunking.chunk_overlap,
                    },
                    created_at=now,
                )
                for chunk, vector in zip(chunks, vectors, strict=True)
            ]

            stats = {
                "characters": extracted.char_count,
                "chunks": len(records),
                "tokens": sum(chunk.token_count for chunk in chunks),
                "pages": extracted.metadata.get("page_count"),
                "extract_ms": extract_ms,
                "embed_ms": embed_ms,
                "embedding_provider": self._embeddings.name,
                "embedding_model": self._embeddings.model,
                "chunk_size": self._chunking.chunk_size,
                "chunk_overlap": self._chunking.chunk_overlap,
                "ocr_engine": extracted.metadata.get("ocr_engine"),
                "extraction": {
                    key: value
                    for key, value in extracted.metadata.items()
                    if key in ("page_count", "row_count", "paragraph_count", "title")
                },
            }
            stats["total_ms"] = round((time.perf_counter() - started) * 1000, 2)

            await self._succeed(
                job_id=job_id,
                document_id=document_id,
                version_id=version_id,
                records=records,
                stats=stats,
                organization_id=organization_id,
                workspace_id=workspace_id,
                chunk_count=len(records),
            )
            logger.info(
                "ingestion completed",
                extra={
                    "job_id": str(job_id),
                    "document_id": str(document_id),
                    "chunks": len(records),
                    "total_ms": stats["total_ms"],
                },
            )
        except Exception as exc:
            await self._fail(job_id, exc)
            logger.warning(
                "ingestion failed",
                extra={"job_id": str(job_id), "error_type": type(exc).__name__},
            )
            if not isinstance(exc, (AppError,)):
                raise

    # ----------------------------------------------------------- persistence
    async def _start(
        self, job_id: UUID
    ) -> tuple[UUID, UUID, str, str, UUID, UUID] | None:
        async with self._database.transaction() as session:
            repository = IngestionRepository(session)
            job = await repository.get_job(job_id)
            if job is None:
                raise NotFoundError("Ingestion job not found.")
            if job.state is IngestionState.SUCCEEDED:
                logger.info("ingestion job already succeeded", extra={"job_id": str(job_id)})
                return None

            job.state = IngestionState.RUNNING
            job.attempts += 1
            job.started_at = utcnow()
            job.finished_at = None
            job.error_message = None

            version = await repository.get_version(job.document_version_id)
            document = await repository.get_document(job.document_id)
            if version is None or document is None:
                raise NotFoundError("The document or version for this job no longer exists.")

            document.status = DocumentStatus.PROCESSING
            return (
                document.id,
                version.id,
                version.storage_key,
                document.filename,
                document.organization_id,
                document.workspace_id,
            )

    async def _succeed(
        self,
        *,
        job_id: UUID,
        document_id: UUID,
        version_id: UUID,
        records: list[DocumentChunk],
        stats: dict[str, object],
        organization_id: UUID,
        workspace_id: UUID,
        chunk_count: int,
    ) -> None:
        now: datetime = utcnow()
        async with self._database.transaction() as session:
            repository = IngestionRepository(session)
            await repository.replace_chunks(version_id, records)
            await repository.mark_document(
                document_id, status=DocumentStatus.INDEXED, chunk_count=chunk_count
            )
            await repository.mark_version_ingested(version_id, at=now)
            job = await repository.get_job(job_id)
            if job is not None:
                job.state = IngestionState.SUCCEEDED
                job.finished_at = now
                job.error_message = None
                job.stats = stats
            await self._audit.write(
                action="ingestion.completed",
                resource_type="document",
                resource_id=str(document_id),
                organization_id=organization_id,
                workspace_id=workspace_id,
                detail={"job_id": str(job_id), "chunks": chunk_count},
            )

    async def _fail(self, job_id: UUID, exc: Exception) -> None:
        message = str(exc)[:990] if str(exc) else type(exc).__name__
        try:
            async with self._database.transaction() as session:
                repository = IngestionRepository(session)
                job = await repository.get_job(job_id)
                if job is None:
                    return
                job.state = IngestionState.FAILED
                job.finished_at = utcnow()
                job.error_message = message
                job.stats = {**(job.stats or {}), "error_type": type(exc).__name__}
                await repository.mark_document(job.document_id, status=DocumentStatus.FAILED)
                await self._audit.write(
                    action="ingestion.failed",
                    resource_type="document",
                    resource_id=str(job.document_id),
                    organization_id=job.organization_id,
                    workspace_id=job.workspace_id,
                    outcome="failure",
                    detail={"job_id": str(job_id), "error": message[:240]},
                )
        except Exception:
            logger.exception("could not record ingestion failure", extra={"job_id": str(job_id)})


__all__ = ["IngestionPipeline"]
