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


class DocumentDetail(_Base):
    document: DocumentRead
    versions: list[DocumentVersionRead] = Field(default_factory=list)


class ChunkRead(_Base):
    id: UUID
    document_id: UUID
    document_version_id: UUID
    ordinal: int
    content: str
    token_count: int
    page_number: int | None = None
    section: str | None = None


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
