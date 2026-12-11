"""Tenant-scoped feedback persistence and aggregation."""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.core.models import AnswerFeedback
from nexus_common.db.session import Database
from nexus_common.enums import Permission
from nexus_common.exceptions import ConflictError
from nexus_contracts.feedback import FeedbackCreate, FeedbackSummary
from nexus_security.tenant import TenantContext
from sqlalchemy import select


class FeedbackService:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def submit(self, tenant: TenantContext, payload: FeedbackCreate) -> dict[str, Any]:
        tenant.require(Permission.CHAT_EXECUTE)
        if tenant.workspace_id is None:
            raise ConflictError("Select a workspace first.", code="workspace_required")
        async with self._database.transaction() as session:
            row = AnswerFeedback(
                organization_id=tenant.organization_id,
                workspace_id=tenant.workspace_id,
                user_id=tenant.user_id,
                target_type=payload.target_type,
                target_id=payload.target_id,
                rating=payload.rating,
                note=payload.note,
            )
            session.add(row)
            await session.flush()
            feedback_id = row.id
        return {"id": str(feedback_id)}

    async def summary(self, tenant: TenantContext) -> FeedbackSummary:
        tenant.require(Permission.AGENT_READ)
        if tenant.workspace_id is None:
            raise ConflictError("Select a workspace first.", code="workspace_required")
        async with self._database.read_only() as session:
            rows = (
                await session.execute(
                    select(AnswerFeedback.rating, AnswerFeedback.target_type).where(
                        AnswerFeedback.organization_id == tenant.organization_id,
                        AnswerFeedback.workspace_id == tenant.workspace_id,
                    )
                )
            ).all()
        ratings: Counter[str] = Counter()
        targets: Counter[str] = Counter()
        for rating, target_type in rows:
            ratings[rating] += 1
            targets[target_type] += 1
        return FeedbackSummary(
            total=len(rows),
            by_rating=dict(ratings),
            by_target_type=dict(targets),
        )
