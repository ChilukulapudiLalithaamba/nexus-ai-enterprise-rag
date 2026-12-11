"""Document management API contracts (v1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from nexus_common.enums import DocumentStatus
from pydantic import BaseModel, ConfigDict, Field


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class DocumentRead(_Base):
    id: UUID
    workspace_id: UUID
    uploaded_by: UUID | None = None
    filename: str
    title: str
    mime_type: str
    size_bytes: int
    sha256: str
    status: DocumentStatus
    current_version: int
    chunk_count: int
    doc_metadata: dict[str, Any] = Field(default_factory=dict)
    duplicate_of_document_id: UUID | None = None
    last_processed_version: int | None = None
    created_at: datetime
    updated_at: datetime


class DocumentVersionRead(_Base):
    id: UUID
    document_id: UUID
    version: int
    size_bytes: int
    sha256: str
    content_type: str
    storage_key: str
    created_at: datetime
    ingested_at: datetime | None = None
    parent_version_id: UUID | None = None
    is_current: bool = True
    parser_version: str | None = None
    processing_duration_ms: float | None = None
    extracted_metadata: dict[str, Any] = Field(default_factory=dict)
    change_summary: dict[str, Any] = Field(default_factory=dict)
    restored_from_version_id: UUID | None = None


class DocumentDetail(_Base):
    document: DocumentRead
    versions: list[DocumentVersionRead] = Field(default_factory=list)


class ChunkRead(_Base):
    id: UUID
    document_id: UUID
    document_version_id: UUID
    ordinal: int
    chunk_index: int | None = None
    content: str
    token_count: int
    char_count: int | None = None
    page_number: int | None = None
    section: str | None = None
    section_heading: str | None = None
    block_type: str | None = None
    parent_chunk_id: UUID | None = None
    chunk_id: str | None = None
    checksum: str | None = None
    source_location: dict[str, Any] = Field(default_factory=dict)
    is_parent: bool = False


class ReprocessRequest(_Base):
    """Optional chunking overrides for a reprocessing run."""

    strategy: str | None = None
    chunk_size: int | None = Field(default=None, ge=200, le=8000)
    chunk_overlap: int | None = Field(default=None, ge=0, le=4000)
    min_chunk_chars: int | None = Field(default=None, ge=0, le=2000)
    max_chunk_chars: int | None = Field(default=None, ge=200, le=16000)
    max_chunks_per_document: int | None = Field(default=None, ge=1, le=100_000)
    separators: list[str] | None = None
    language: str | None = Field(default=None, max_length=16)
    parent_child: bool | None = None
    parent_chunk_size: int | None = Field(default=None, ge=200, le=16000)
    child_chunk_size: int | None = Field(default=None, ge=200, le=16000)


class DocumentListQuery(_Base):
    search: str | None = Field(default=None, max_length=200)
    status: DocumentStatus | None = None
    workspace_id: UUID | None = None


class UploadAccepted(_Base):
    document: DocumentRead
    ingestion_job_id: UUID | None = Field(
        default=None, description="Null when the upload was deduplicated"
    )
    duplicate: bool = Field(
        default=False, description="True when an identical file hash already existed"
    )
