"""Audit service.

``SqlAuditWriter`` implements the shared ``AuditWriter`` protocol. Audit writes
use their own short transaction so a business rollback never erases a security
event, and an audit outage never fails the user's request (it is logged loudly).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from nexus_common.db.session import Database, get_current_session
from nexus_common.enums import Permission
from nexus_common.pagination import Page, PageParams
from nexus_common.time import utcnow
from nexus_contracts.audit import AuditEventRead
from nexus_observability.correlation import get_request_id
from nexus_observability.logging import get_logger
from nexus_security.tenant import TenantContext
from sqlalchemy import or_, select

from audit_service.infrastructure.models import AuditEvent

logger = get_logger(__name__)


class SqlAuditWriter:
    """Writes audit events to PostgreSQL/SQLite."""

    def __init__(self, database: Database, *, enabled: bool = True) -> None:
        self._database = database
        self._enabled = enabled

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
        if not self._enabled:
            return
        event = AuditEvent(
            organization_id=organization_id,
            workspace_id=workspace_id,
            actor_id=actor_id,
            actor_email=actor_email,
            action=action[:80],
            resource_type=resource_type[:80],
            resource_id=resource_id[:120] if resource_id else None,
            outcome=outcome[:16],
            ip_address=ip_address[:64] if ip_address else None,
            request_id=(request_id or get_request_id() or None),
            detail=detail or {},
            created_at=utcnow(),
        )
        try:
            bound_session = get_current_session()
            if bound_session is not None:
                # Same transaction as the business write: atomic, one connection.
                bound_session.add(event)
                await bound_session.flush()
                return
            async with self._database.transaction() as session:
                session.add(event)
        except Exception:
            logger.exception(
                "audit write failed",
                extra={"action": action, "organization_id": str(organization_id)},
            )


class AuditQueryService:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def list_events(
        self,
        tenant: TenantContext,
        *,
        params: PageParams,
        action: str | None = None,
        resource_type: str | None = None,
        actor_id: UUID | None = None,
    ) -> Page[AuditEventRead]:
        tenant.require(Permission.AUDIT_READ)
        async with self._database.read_only() as session:
            conditions = [AuditEvent.organization_id == tenant.organization_id]
            if tenant.workspace_id is not None:
                # Organization-level events (e.g. auth.login_failed) have no
                # workspace; they must still be visible in workspace views.
                conditions.append(
                    or_(
                        AuditEvent.workspace_id == tenant.workspace_id,
                        AuditEvent.workspace_id.is_(None),
                    )
                )
            if action:
                conditions.append(AuditEvent.action == action)
            if resource_type:
                conditions.append(AuditEvent.resource_type == resource_type)
            if actor_id:
                conditions.append(AuditEvent.actor_id == actor_id)

            statement = (
                select(AuditEvent)
                .where(*conditions)
                .order_by(AuditEvent.created_at.desc())
                .offset(params.offset)
                .limit(params.limit)
            )
            rows = list((await session.execute(statement)).scalars().all())

            from sqlalchemy import func

            total_statement = select(func.count(AuditEvent.id)).where(*conditions)
            total = int((await session.execute(total_statement)).scalar_one())

            items = [
                AuditEventRead(
                    id=row.id,
                    organization_id=row.organization_id,
                    workspace_id=row.workspace_id,
                    actor_id=row.actor_id,
                    actor_email=row.actor_email,
                    action=row.action,
                    resource_type=row.resource_type,
                    resource_id=row.resource_id,
                    outcome=row.outcome,
                    ip_address=row.ip_address,
                    request_id=row.request_id,
                    detail=row.detail or {},
                    created_at=row.created_at,
                )
                for row in rows
            ]
        return Page.build(items, page=params.page, size=params.size, total=total)


__all__ = ["AuditQueryService", "SqlAuditWriter"]
