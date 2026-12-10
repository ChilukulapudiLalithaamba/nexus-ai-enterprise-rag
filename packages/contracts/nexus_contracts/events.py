"""Internal domain events.

The v1 platform runs as a modular monolith, so events are dispatched in-process.
They are versioned and serialisable so a broker (Redis Streams, NATS, Kafka) can
be added later without changing producers.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, ClassVar
from uuid import UUID

from nexus_common.ids import new_uuid
from nexus_common.time import utcnow
from pydantic import BaseModel, ConfigDict, Field


class DomainEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_name: ClassVar[str] = "domain.event"
    event_version: ClassVar[int] = 1

    event_id: UUID = Field(default_factory=new_uuid)
    occurred_at: datetime = Field(default_factory=utcnow)
    organization_id: UUID
    workspace_id: UUID | None = None
    actor_id: UUID | None = None
    payload: dict[str, Any] = Field(default_factory=dict)

    def envelope(self) -> dict[str, Any]:
        return {
            "event_id": str(self.event_id),
            "event_name": self.event_name,
            "event_version": self.event_version,
            "occurred_at": self.occurred_at.isoformat(),
            "organization_id": str(self.organization_id),
            "workspace_id": str(self.workspace_id) if self.workspace_id else None,
            "actor_id": str(self.actor_id) if self.actor_id else None,
            "payload": self.payload,
        }


class DocumentUploaded(DomainEvent):
    event_name: ClassVar[str] = "document.uploaded"


class DocumentDeleted(DomainEvent):
    event_name: ClassVar[str] = "document.deleted"


class IngestionRequested(DomainEvent):
    event_name: ClassVar[str] = "ingestion.requested"


class IngestionCompleted(DomainEvent):
    event_name: ClassVar[str] = "ingestion.completed"


class IngestionFailed(DomainEvent):
    event_name: ClassVar[str] = "ingestion.failed"


class QueryAnswered(DomainEvent):
    event_name: ClassVar[str] = "generation.answered"
