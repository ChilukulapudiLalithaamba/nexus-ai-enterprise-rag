"""Embedding and vector index API contracts (v1).

Vectors are never returned over HTTP: they are large, not useful to a client and
easy to leak a document through. The API exposes counts, model identity and
status only.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from nexus_common.enums import EmbeddingIndexStatus, EmbeddingJobKind, IngestionState
from pydantic import BaseModel, ConfigDict, Field


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class EmbeddingIndexRead(_Base):
    name: str
    status: EmbeddingIndexStatus
    provider: str
    model: str
    model_version: str
    dimension: int
    index_type: str
    index_parameters: dict[str, Any] = Field(default_factory=dict)
    active_embeddings: int = 0
    stale_embeddings: int = 0
    last_built_at: datetime | None = None
    last_error: str | None = None


class EmbeddingDocumentStatus(_Base):
    document_id: UUID
    chunk_count: int
    embedded_chunks: int
    ready: bool
    model: str
    model_version: str
    dimension: int
    index: EmbeddingIndexRead


class EmbeddingWorkspaceStatus(_Base):
    chunk_count: int
    embedded_chunks: int
    ready: bool
    model: str
    model_version: str
    dimension: int
    index: EmbeddingIndexRead


class EmbeddingJobRead(_Base):
    id: UUID
    kind: EmbeddingJobKind
    document_id: UUID | None = None
    state: IngestionState
    attempts: int
    max_attempts: int
    error_message: str | None = None
    stats: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class EmbeddingHealth(_Base):
    provider: str
    model: str
    model_version: str
    dimension: int
    provider_healthy: bool
    model_available: bool
    index_type: str
    index_parameters: dict[str, Any] = Field(default_factory=dict)
    ready: bool
    error: str | None = None


class EmbeddingPurgeResult(_Base):
    deleted: int


__all__ = [
    "EmbeddingDocumentStatus",
    "EmbeddingHealth",
    "EmbeddingIndexRead",
    "EmbeddingJobRead",
    "EmbeddingPurgeResult",
    "EmbeddingWorkspaceStatus",
]
