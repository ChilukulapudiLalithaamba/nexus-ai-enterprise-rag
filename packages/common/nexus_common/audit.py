"""Audit writer interface.

Services emit audit events through this protocol. The audit service provides
the SQL implementation; tests can use the null writer. This keeps business
services free of a dependency on the audit persistence layer.
"""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID


class AuditWriter(Protocol):
    async def write(
        self,
        *,
        action: str,
        resource_type: str,
        organization_id: UUID,
        workspace_id: UUID | None = None,
        resource_id: str | None = None,
        actor_id: UUID | None = None,
        actor_email: str | None = None,
        outcome: str = "success",
        request_id: str | None = None,
        ip_address: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> None: ...


class NullAuditWriter:
    """Discards audit events (used when auditing is disabled)."""

    async def write(
        self,
        *,
        action: str,
        resource_type: str,
        organization_id: UUID,
        workspace_id: UUID | None = None,
        resource_id: str | None = None,
        actor_id: UUID | None = None,
        actor_email: str | None = None,
        outcome: str = "success",
        request_id: str | None = None,
        ip_address: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> None:
        return None


AUDIT_ACTIONS: tuple[str, ...] = (
    "auth.register",
    "auth.login",
    "auth.login_failed",
    "auth.logout",
    "auth.refresh",
    "auth.password_changed",
    "member.invited",
    "document.uploaded",
    "document.deleted",
    "ingestion.completed",
    "ingestion.failed",
    "search.executed",
    "chat.answered",
    "evaluation.completed",
)

__all__ = ["AUDIT_ACTIONS", "AuditWriter", "NullAuditWriter"]
