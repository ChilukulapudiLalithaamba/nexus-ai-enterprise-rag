"""Audit trail API contracts (v1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AuditEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    workspace_id: UUID | None = None
    actor_id: UUID | None = None
    actor_email: str | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    outcome: str
    ip_address: str | None = None
    request_id: str | None = None
    detail: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class AuditQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str | None = Field(default=None, max_length=80)
    resource_type: str | None = Field(default=None, max_length=80)
    actor_id: UUID | None = None
