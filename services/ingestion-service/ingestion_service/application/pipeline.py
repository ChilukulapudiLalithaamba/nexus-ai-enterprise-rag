"""Ingestion pipeline.

Upload → validation → file storage → text extraction → cleaning → chunking →
metadata → integrity → change detection → embedding → indexing → status.

Validation and file storage happen in the document service; this pipeline starts
from the stored version and owns everything after it. Steps are wrapped so a
failure is recorded on the job and the document, never lost. A failed version
never replaces the last successful version.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from document_service.infrastructure.models import DocumentChunk
from document_service.infrastructure.storage import StorageBackend
from embedding_service.application.indexer import EmbeddingIndexer
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_ai_core.exceptions import EmbeddingDimensionError
from nexus_common.audit import AuditWriter, NullAuditWriter
from nexus_common.constants import DEFAULT_EMBEDDING_DIMENSIONS
from nexus_common.db.session import Database
from nexus_common.enums import DocumentStatus, IngestionState
from nexus_common.exceptions import AppError, NotFoundError, ValidationError
from nexus_common.time import utcnow
from nexus_observability.logging import get_logger

from ingestion_service.application.change_detection import summarize_changes
from ingestion_service.application.chunking import ChunkingConfig, TextChunk, chunk_text
from ingestion_service.application.integrity import (
    validate_chunk_ownership,
    validate_extraction,
)
from ingestion_service.application.metadata import (
    PARSER_VERSION,
    build_metadata,
    detect_language,
)
from ingestion_service.infrastructure.extractors import (
    OcrEngine,
    extension_of,
    extract_text,
)
from ingestion_service.infrastructure.repositories import IngestionRepository

logger = get_logger(__name__)

EMBEDDING_BATCH_SIZE = 32

#: Processing options a document may override; validated by ChunkingConfig.
_ALLOWED_PROCESSING_KEYS = {
    "chunk_size",
    "chunk_overlap",
    "min_chunk_chars",
    "max_chunk_chars",
    "max_chunks_per_document",
    "strategy",
    "separators",
    "language",
    "parent_child",
    "parent_chunk_size",
    "child_chunk_size",
}


@dataclass
class _JobContext:
    job_id: UUID
    document_id: UUID
    version_id: UUID
    version_number: int
    storage_key: str
    filename: str
    mime_type: str
    organization_id: UUID
    workspace_id: UUID
    processing_config: dict[str, Any] = field(default_factory=dict)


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
        indexer: EmbeddingIndexer | None = None,
    ) -> None:
        self._database = database
        self._storage = storage
        self._embeddings = embeddings
        self._chunking = chunking or ChunkingConfig()
        self._ocr = ocr
        self._audit: AuditWriter = audit or NullAuditWriter()
        #: When set, vectors are also persisted as versioned embedding records.
        self._indexer = indexer

    async def run(self, job_id: UUID) -> None:
        context = await self._start(job_id)
        if context is None:
            return

        started = time.perf_counter()
        try:
            data = await self._storage.read(context.storage_key)
            extension = extension_of(context.filename)
            config = self._resolve_chunking(context)
            language = config.language

            extract_started = time.perf_counter()
            extracted = await extract_text(
                extension, data, filename=context.filename, ocr=self._ocr
            )
            extract_ms = round((time.perf_counter() - extract_started) * 1000, 2)

            if extracted.char_count == 0:
                raise ValidationError(
                    "No text could be extracted from this document. "
                    "If it is a scanned PDF, enable OCR.",
                    code="no_extractable_text",
                )

            sections = [
                (section.text, section.page_number, section.section)
                for section in extracted.sections
            ]
            chunk_started = time.perf_counter()
            chunks = chunk_text(sections, config)
            chunk_ms = round((time.perf_counter() - chunk_started) * 1000, 2)
            if not chunks:
                raise ValidationError(
                    "The document produced no chunks.", code="no_chunks_produced"
                )

            detected_language = language or detect_language(extracted.text)
            integrity = validate_extraction(
                extracted_text=extracted.text,
                chunks=chunks,
                max_chunk_chars=config.effective_max_chars,
            )
            logger.info(
                "content integrity checked",
                extra={
                    "job_id": str(job_id),
                    "ok": integrity.ok,
                    "warnings": integrity.warnings[:10],
                },
            )
            integrity.raise_for_errors()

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
                    await self._embeddings.embed_documents(
                        [chunk.content for chunk in batch]
                    )
                )
            embed_ms = round((time.perf_counter() - embed_started) * 1000, 2)

            if len(vectors) != len(chunks):
                raise ValidationError(
                    "The embedding provider returned an unexpected number of vectors.",
                    code="embedding_count_mismatch",
                )

            now = utcnow()
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            metadata = build_metadata(
                filename=context.filename,
                mime_type=context.mime_type or self._extension_mime(extension),
                extension=extension,
                size_bytes=len(data),
                sha256=str(await self._storage_checksum(data)),
                extracted_metadata={
                    **extracted.metadata,
                    "char_count": extracted.char_count,
                },
                sections=extracted.sections,
                chunk_count=len(chunks),
                strategy=config.normalized_strategy,
                chunk_size=config.chunk_size,
                chunk_overlap=config.chunk_overlap,
                duration_ms=duration_ms,
                language=detected_language,
                version_number=context.version_number,
            )

            records, parent_links = self._build_records(
                context=context,
                chunks=chunks,
                vectors=vectors,
                config=config,
                language=detected_language,
                now=now,
            )
            ownership = validate_chunk_ownership(
                records,
                document_id=context.document_id,
                document_version_id=context.version_id,
                organization_id=context.organization_id,
                workspace_id=context.workspace_id,
            )
            ownership.raise_for_errors()

            previous_chunks, previous_metadata = await self._previous_version_data(context)
            changes = summarize_changes(
                previous_chunks,
                chunks,
                previous_metadata=previous_metadata,
                current_metadata=metadata,
            )

            stats = {
                "characters": extracted.char_count,
                "chunks": len(records),
                "parent_chunks": sum(1 for record in records if record.is_parent),
                "tokens": sum(chunk.token_count for chunk in chunks),
                "pages": extracted.metadata.get("page_count"),
                "extract_ms": extract_ms,
                "chunk_ms": chunk_ms,
                "embed_ms": embed_ms,
                "embedding_provider": self._embeddings.name,
                "embedding_model": self._embeddings.model,
                "chunk_size": config.chunk_size,
                "chunk_overlap": config.chunk_overlap,
                "chunking_strategy": config.normalized_strategy,
                "parser_version": PARSER_VERSION,
                "language": detected_language,
                "ocr_engine": extracted.metadata.get("ocr_engine"),
                "integrity": integrity.as_dict(),
                "changes": changes,
                "extraction": {
                    key: value
                    for key, value in extracted.metadata.items()
                    if key in ("page_count", "row_count", "paragraph_count", "title")
                },
            }
            stats["total_ms"] = round((time.perf_counter() - started) * 1000, 2)

            await self._succeed(
                context=context,
                records=records,
                parent_links=parent_links,
                metadata=metadata,
                changes=changes,
                config=config,
                stats=stats,
                duration_ms=duration_ms,
            )
            logger.info(
                "ingestion completed",
                extra={
                    "job_id": str(job_id),
                    "document_id": str(context.document_id),
                    "chunks": len(records),
                    "total_ms": stats["total_ms"],
                },
            )
        except Exception as exc:
            await self._fail(job_id, context, exc)
            logger.warning(
                "ingestion failed",
                extra={"job_id": str(job_id), "error_type": type(exc).__name__},
            )
            if not isinstance(exc, AppError):
                raise

    # ------------------------------------------------------------ processing
    def _resolve_chunking(self, context: _JobContext) -> ChunkingConfig:
        overrides = {
            key: value
            for key, value in (context.processing_config or {}).items()
            if key in _ALLOWED_PROCESSING_KEYS and value is not None
        }
        try:
            return ChunkingConfig(
                chunk_size=overrides.pop("chunk_size", self._chunking.chunk_size),
                chunk_overlap=overrides.pop("chunk_overlap", self._chunking.chunk_overlap),
                min_chunk_chars=overrides.pop(
                    "min_chunk_chars", self._chunking.min_chunk_chars
                ),
                max_chunks_per_document=overrides.pop(
                    "max_chunks_per_document", self._chunking.max_chunks_per_document
                ),
                strategy=overrides.pop("strategy", self._chunking.strategy),
                separators=overrides.pop("separators", self._chunking.separators),
                language=overrides.pop("language", self._chunking.language),
                parent_child=bool(overrides.pop("parent_child", self._chunking.parent_child)),
                parent_chunk_size=overrides.pop(
                    "parent_chunk_size", self._chunking.parent_chunk_size
                ),
                child_chunk_size=overrides.pop(
                    "child_chunk_size", self._chunking.child_chunk_size
                ),
                max_chunk_chars=overrides.pop(
                    "max_chunk_chars", self._chunking.max_chunk_chars
                ),
                document_id=context.document_id,
                document_version=context.version_number,
                organization_id=context.organization_id,
                workspace_id=context.workspace_id,
            )
        except (TypeError, ValueError) as exc:
            raise ValidationError(
                "The document processing configuration is invalid.",
                code="invalid_processing_config",
                details={"error": str(exc)[:240]},
            ) from exc

    def _build_records(
        self,
        *,
        context: _JobContext,
        chunks: list[TextChunk],
        vectors: list[list[float]],
        config: ChunkingConfig,
        language: str | None,
        now: datetime,
    ) -> tuple[list[DocumentChunk], list[tuple[DocumentChunk, str]]]:
        records: list[DocumentChunk] = []
        parent_links: list[tuple[DocumentChunk, str]] = []
        for chunk, vector in zip(chunks, vectors, strict=True):
            record = DocumentChunk(
                document_id=context.document_id,
                document_version_id=context.version_id,
                organization_id=context.organization_id,
                workspace_id=context.workspace_id,
                ordinal=chunk.ordinal,
                chunk_index=chunk.chunk_index if chunk.chunk_index is not None else chunk.ordinal,
                content=chunk.content,
                token_count=chunk.token_count,
                char_count=chunk.char_count,
                page_number=chunk.page_number,
                section=chunk.section,
                embedding=vector,
                chunk_metadata={
                    "embedding_provider": self._embeddings.name,
                    "embedding_model": self._embeddings.model,
                    "chunk_size": config.chunk_size,
                    "chunk_overlap": config.chunk_overlap,
                    "strategy": config.normalized_strategy,
                    "parser_version": PARSER_VERSION,
                },
                created_at=now,
                chunk_id=chunk.chunk_id,
                block_type=chunk.block_type,
                section_heading=chunk.section_heading,
                source_location=chunk.source_location or {},
                checksum=chunk.checksum,
                is_parent=chunk.is_parent,
                language=language,
                version_number=context.version_number,
            )
            records.append(record)
            if not chunk.is_parent:
                parent_links.append((record, chunk.parent_chunk_id or ""))
        return records, parent_links

    async def _previous_version_data(
        self, context: _JobContext
    ) -> tuple[list[Any], dict[str, Any] | None]:
        async with self._database.read_only() as session:
            repository = IngestionRepository(session)
            previous = await repository.get_previous_version(
                context.document_id, context.version_number
            )
            if previous is None:
                return [], None
            rows = await repository.list_version_chunks(previous.id)
            return rows, previous.extracted_metadata or {}

    @staticmethod
    def _extension_mime(extension: str) -> str:
        return {
            ".pdf": "application/pdf",
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            ".txt": "text/plain",
            ".md": "text/markdown",
            ".markdown": "text/markdown",
            ".csv": "text/csv",
            ".html": "text/html",
            ".htm": "text/html",
            ".json": "application/json",
        }.get(extension, "application/octet-stream")

    @staticmethod
    async def _storage_checksum(data: bytes) -> str:
        import hashlib

        return hashlib.sha256(data).hexdigest()

    # ----------------------------------------------------------- persistence
    async def _start(self, job_id: UUID) -> _JobContext | None:
        async with self._database.transaction() as session:
            repository = IngestionRepository(session)
            job = await repository.get_job(job_id)
            if job is None:
                raise NotFoundError("Ingestion job not found.")
            if job.state is IngestionState.SUCCEEDED:
                logger.info(
                    "ingestion job already succeeded", extra={"job_id": str(job_id)}
                )
                return None

            job.state = IngestionState.RUNNING
            job.attempts += 1
            job.started_at = utcnow()
            job.finished_at = None
            job.error_message = None

            version = await repository.get_version(job.document_version_id)
            document = await repository.get_document(job.document_id)
            if version is None or document is None:
                raise NotFoundError(
                    "The document or version for this job no longer exists."
                )

            document.status = DocumentStatus.EXTRACTING
            return _JobContext(
                job_id=job_id,
                document_id=document.id,
                version_id=version.id,
                version_number=version.version,
                storage_key=version.storage_key,
                filename=document.filename,
                mime_type=document.mime_type,
                organization_id=document.organization_id,
                workspace_id=document.workspace_id,
                processing_config=dict(document.processing_config or {}),
            )

    async def _succeed(
        self,
        *,
        context: _JobContext,
        records: list[DocumentChunk],
        parent_links: list[tuple[DocumentChunk, str]],
        metadata: dict[str, Any],
        changes: dict[str, Any],
        config: ChunkingConfig,
        stats: dict[str, object],
        duration_ms: float,
    ) -> None:
        now: datetime = utcnow()
        async with self._database.transaction() as session:
            repository = IngestionRepository(session)
            parents = [record for record in records if record.is_parent]
            children = [
                (record, parent)
                for record, parent in parent_links
                if not record.is_parent
            ]
            await repository.add_chunk_hierarchy(context.version_id, parents, children)
            if self._indexer is not None:
                embedding_stats = await self._indexer.record_version(
                    session,
                    chunks=records,
                    organization_id=context.organization_id,
                    workspace_id=context.workspace_id,
                )
                stats = {**stats, "embeddings": embedding_stats.as_dict()}

            version = await repository.get_version(context.version_id)
            document = await repository.get_document(context.document_id)
            if version is None or document is None:
                raise NotFoundError("The document disappeared during ingestion.")

            await repository.mark_version_processed(
                context.version_id,
                at=now,
                parser_version=PARSER_VERSION,
                duration_ms=duration_ms,
                metadata=metadata,
                change_summary=changes,
            )
            await repository.set_current_version(document, version)
            if self._indexer is not None:
                # A new current version makes older vectors stale: remove them.
                await self._indexer.purge_document_versions(
                    session,
                    organization_id=context.organization_id,
                    workspace_id=context.workspace_id,
                    document_id=context.document_id,
                )
            document.status = DocumentStatus.EXTRACTED
            document.chunk_count = len(records)
            document.doc_metadata = metadata
            document.processing_config = {
                **dict(document.processing_config or {}),
                "chunking_strategy": config.normalized_strategy,
                "chunk_size": config.chunk_size,
                "chunk_overlap": config.chunk_overlap,
                "min_chunk_chars": config.effective_min_chars,
                "parser_version": PARSER_VERSION,
            }

            job = await repository.get_job(context.job_id)
            if job is not None:
                job.state = IngestionState.SUCCEEDED
                job.finished_at = now
                job.error_message = None
                job.stats = stats
            await self._audit.write(
                action="ingestion.completed",
                resource_type="document",
                resource_id=str(context.document_id),
                organization_id=context.organization_id,
                workspace_id=context.workspace_id,
                detail={
                    "job_id": str(context.job_id),
                    "version": context.version_number,
                    "chunks": len(records),
                },
            )

    async def _fail(self, job_id: UUID, context: _JobContext, exc: Exception) -> None:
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

                document = await repository.get_document(context.document_id)
                failed_version = await repository.get_version(context.version_id)
                if failed_version is not None:
                    await repository.mark_version_failed(failed_version.id)

                # Never let a failed version replace the last good one.
                previous = await repository.last_successful_version(context.document_id)
                if document is not None and previous is not None:
                    await repository.set_current_version(document, previous)
                    document.status = DocumentStatus.EXTRACTED
                    document.chunk_count = await repository.count_version_chunks(
                        previous.id
                    )
                elif document is not None:
                    document.status = DocumentStatus.FAILED
                    document.chunk_count = 0

                await self._audit.write(
                    action="ingestion.failed",
                    resource_type="document",
                    resource_id=str(context.document_id),
                    organization_id=context.organization_id,
                    workspace_id=context.workspace_id,
                    outcome="failure",
                    detail={"job_id": str(job_id), "error": message[:240]},
                )
        except Exception:
            logger.exception(
                "could not record ingestion failure", extra={"job_id": str(job_id)}
            )


__all__ = ["IngestionPipeline"]
