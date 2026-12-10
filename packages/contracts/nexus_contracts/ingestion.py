"""Ingestion pipeline API contracts (v1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from nexus_common.enums import IngestionState
from pydantic import BaseModel, ConfigDict, Field


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class IngestionJobRead(_Base):
    id: UUID
    document_id: UUID
    document_version_id: UUID
    workspace_id: UUID
    state: IngestionState
    attempts: int
    max_attempts: int
    error_message: str | None = None
    stats: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class IngestionTriggerResponse(_Base):
    job: IngestionJobRead
    accepted: bool
    message: str


class ChunkingSettings(_Base):
    """Runtime view of the chunking configuration (read-only in v1)."""

    chunk_size: int
    chunk_overlap: int
    min_chunk_chars: int
