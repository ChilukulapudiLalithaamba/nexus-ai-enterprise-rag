"""Tenant-scoped operational summaries for observability endpoints."""

from __future__ import annotations

from agent_service.infrastructure.models import (
    AgentApproval,
    AgentExecution,
    AgentTraceStep,
)
from app.core.models import AnswerFeedback
from nexus_common.db.session import Database
from nexus_common.enums import Permission
from nexus_common.exceptions import ConflictError
from nexus_security.tenant import TenantContext
from sqlalchemy import func, select


class ObservabilityService:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def health(self) -> dict[str, object]:
        health = await self._database.health_check()
        return {
            "database": {
                "healthy": health.healthy,
                "latency_ms": health.latency_ms,
                "error": health.error,
            }
        }

    async def metrics(self, tenant: TenantContext) -> dict[str, object]:
        tenant.require(Permission.AGENT_READ)
        if tenant.workspace_id is None:
            raise ConflictError("Select a workspace first.", code="workspace_required")
        async with self._database.read_only() as session:
            executions = int(
                (
                    await session.execute(
                        select(func.count(AgentExecution.id)).where(
                            AgentExecution.organization_id == tenant.organization_id,
                            AgentExecution.workspace_id == tenant.workspace_id,
                        )
                    )
                ).scalar_one()
            )
            approvals = int(
                (
                    await session.execute(
                        select(func.count(AgentApproval.id)).where(
                            AgentApproval.organization_id == tenant.organization_id,
                            AgentApproval.workspace_id == tenant.workspace_id,
                        )
                    )
                ).scalar_one()
            )
            traces = int(
                (
                    await session.execute(
                        select(func.count(AgentTraceStep.id)).where(
                            AgentTraceStep.organization_id == tenant.organization_id
                        )
                    )
                ).scalar_one()
            )
            feedback = int(
                (
                    await session.execute(
                        select(func.count(AnswerFeedback.id)).where(
                            AnswerFeedback.organization_id == tenant.organization_id,
                            AnswerFeedback.workspace_id == tenant.workspace_id,
                        )
                    )
                ).scalar_one()
            )
        return {
            "executions": executions,
            "approvals": approvals,
            "trace_steps": traces,
            "feedback": feedback,
        }
