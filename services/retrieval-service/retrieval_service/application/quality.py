"""Retrieval quality intelligence: request events, feedback and summaries.

Design rules:

* no query text is stored, only a 16-character fingerprint and its length;
* every read is restricted to the caller's tenant;
* recording an event never changes the outcome of a search;
* feedback must point at a chunk/document/event the caller may see;
* the export strips tenant, user, document and chunk identifiers.
"""

from __future__ import annotations

import hashlib
from datetime import timedelta
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from document_service.infrastructure.models import Document, DocumentChunk
from evaluation_service.infrastructure.models import EvaluationRun
from nexus_common.db.session import Database
from nexus_common.enums import EvaluationStatus, Permission, RetrievalRating
from nexus_common.exceptions import NotFoundError, ValidationError
from nexus_common.time import utcnow
from nexus_contracts.retrieval import RetrievalTimings
from nexus_contracts.retrieval_quality import (
    AnonymizedFeedbackExport,
    AnonymizedFeedbackRecord,
    FeedbackCreate,
    FeedbackRead,
    RetrievalQualitySummary,
)
from nexus_observability.logging import get_logger
from nexus_observability.metrics import Metrics, NoOpMetrics
from nexus_security.tenant import TenantContext

from retrieval_service.infrastructure.models import RetrievalEvent, RetrievalFeedback

logger = get_logger(__name__)

MAX_WINDOW_DAYS = 90
DEFAULT_FEEDBACK_LIMIT = 1000


def query_fingerprint(query: str) -> str:
    """Stable, non-reversible fingerprint used to group identical queries."""
    normalized = " ".join(query.lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math_ceil(0.95 * len(ordered)) - 1))
    return ordered[index]


def math_ceil(value: float) -> int:
    integer = int(value)
    return integer if integer >= value else integer + 1


class RetrievalQualityService:
    def __init__(self, database: Database, metrics: Metrics | None = None) -> None:
        self._database = database
        self._metrics: Metrics = metrics or NoOpMetrics()

    # --------------------------------------------------------------- recording
    async def record(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID,
        user_id: UUID | None,
        strategy: str,
        query: str,
        result_count: int,
        candidate_count: int,
        latency_ms: float,
        timings: RetrievalTimings | None = None,
        reranked: bool = False,
        warnings: list[str] | None = None,
        error_type: str | None = None,
    ) -> None:
        """Persist one search. Failures here are logged and swallowed."""
        event = RetrievalEvent(
            organization_id=organization_id,
            workspace_id=workspace_id,
            created_by=user_id,
            strategy=strategy,
            status="failed" if error_type else "ok",
            error_type=error_type,
            query_fingerprint=query_fingerprint(query),
            query_length=len(query),
            result_count=result_count,
            candidate_count=candidate_count,
            latency_ms=round(latency_ms, 3),
            dense_ms=round(timings.dense_ms, 3) if timings else 0.0,
            lexical_ms=round(timings.lexical_ms, 3) if timings else 0.0,
            rerank_ms=round(timings.rerank_ms, 3) if timings else 0.0,
            reranked=reranked,
            warnings=list(warnings or []),
        )
        try:
            async with self._database.transaction() as session:
                session.add(event)
            if error_type:
                self._metrics.increment(
                    "retrieval_failures_total", labels={"strategy": strategy}
                )
            elif result_count == 0:
                self._metrics.increment(
                    "retrieval_empty_results_total", labels={"strategy": strategy}
                )
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning(
                "retrieval event not recorded",
                extra={"error_type": type(exc).__name__, "workspace_id": str(workspace_id)},
            )

    # ---------------------------------------------------------------- feedback
    async def submit_feedback(
        self, tenant: TenantContext, payload: FeedbackCreate
    ) -> FeedbackRead:
        tenant.require(Permission.SEARCH_EXECUTE)
        workspace_id = tenant.workspace_id
        if workspace_id is None:
            raise ValidationError(
                "Select a workspace before sending feedback.", code="workspace_required"
            )
        await self._assert_visible(tenant, payload, workspace_id=workspace_id)
        record = RetrievalFeedback(
            organization_id=tenant.organization_id,
            workspace_id=workspace_id,
            created_by=tenant.user_id,
            event_id=payload.event_id,
            chunk_id=payload.chunk_id,
            document_id=payload.document_id,
            rating=RetrievalRating(payload.rating),
            comment=payload.comment,
        )
        async with self._database.transaction() as session:
            session.add(record)
            await session.flush()
            read = FeedbackRead(
                id=record.id,
                event_id=record.event_id,
                chunk_id=record.chunk_id,
                document_id=record.document_id,
                rating=record.rating,
                comment=record.comment,
                created_at=record.created_at,
            )
        self._metrics.increment(
            "retrieval_feedback_total", labels={"rating": payload.rating}
        )
        return read

    async def _assert_visible(
        self, tenant: TenantContext, payload: FeedbackCreate, *, workspace_id: UUID
    ) -> None:
        async with self._database.read_only() as session:
            if payload.event_id is not None:
                event = await session.get(RetrievalEvent, payload.event_id)
                if (
                    event is None
                    or event.organization_id != tenant.organization_id
                    or event.workspace_id != workspace_id
                ):
                    raise NotFoundError("Retrieval event not found.")
            if payload.chunk_id is not None:
                chunk = await session.get(DocumentChunk, payload.chunk_id)
                if (
                    chunk is None
                    or chunk.organization_id != tenant.organization_id
                    or chunk.workspace_id != workspace_id
                ):
                    raise NotFoundError("Chunk not found.")
            if payload.document_id is not None:
                document = await session.get(Document, payload.document_id)
                if (
                    document is None
                    or document.organization_id != tenant.organization_id
                    or document.workspace_id != workspace_id
                    or document.deleted_at is not None
                ):
                    raise NotFoundError("Document not found.")

    # ---------------------------------------------------------------- summaries
    async def summary(
        self, tenant: TenantContext, *, window_days: int = 7
    ) -> RetrievalQualitySummary:
        tenant.require(Permission.EVALUATION_READ)
        window_days = max(1, min(int(window_days), MAX_WINDOW_DAYS))
        since = utcnow() - timedelta(days=window_days)
        conditions = [
            RetrievalEvent.organization_id == tenant.organization_id,
            RetrievalEvent.created_at >= since,
        ]
        if tenant.workspace_id is not None:
            conditions.append(RetrievalEvent.workspace_id == tenant.workspace_id)

        async with self._database.read_only() as session:
            rows = (
                await session.execute(
                    sa.select(
                        RetrievalEvent.strategy,
                        RetrievalEvent.status,
                        RetrievalEvent.result_count,
                        RetrievalEvent.latency_ms,
                        RetrievalEvent.dense_ms,
                        RetrievalEvent.lexical_ms,
                        RetrievalEvent.rerank_ms,
                        RetrievalEvent.reranked,
                    ).where(*conditions)
                )
            ).all()
            feedback_rows = (
                await session.execute(
                    sa.select(RetrievalFeedback.rating).where(
                        RetrievalFeedback.organization_id == tenant.organization_id,
                        RetrievalFeedback.created_at >= since,
                        *(
                            [RetrievalFeedback.workspace_id == tenant.workspace_id]
                            if tenant.workspace_id is not None
                            else []
                        ),
                    )
                )
            ).scalars().all()
            evaluation_conditions = [
                EvaluationRun.organization_id == tenant.organization_id,
                EvaluationRun.created_at >= since,
            ]
            if tenant.workspace_id is not None:
                evaluation_conditions.append(EvaluationRun.workspace_id == tenant.workspace_id)
            evaluation_runs = int(
                (
                    await session.execute(
                        sa.select(sa.func.count(EvaluationRun.id)).where(*evaluation_conditions)
                    )
                ).scalar_one()
            )
            latest_run = (
                await session.execute(
                    sa.select(EvaluationRun)
                    .where(
                        *evaluation_conditions,
                        EvaluationRun.status == EvaluationStatus.COMPLETED,
                    )
                    .order_by(EvaluationRun.created_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            latest_metrics = {
                name: float(value)
                for name, value in ((latest_run.metrics or {}) if latest_run else {}).items()
                if isinstance(value, (int, float)) and not isinstance(value, bool)
            }

        strategy_usage: dict[str, int] = {}
        feedback_counts: dict[str, int] = {}
        latencies: list[float] = []
        results: list[int] = []
        failures = 0
        empty = 0
        successful = 0
        reranked = 0
        dense: list[float] = []
        lexical: list[float] = []
        rerank: list[float] = []
        for row in rows:
            strategy_usage[row.strategy] = strategy_usage.get(row.strategy, 0) + 1
            if row.status == "failed":
                failures += 1
                continue
            successful += 1
            latencies.append(float(row.latency_ms))
            results.append(int(row.result_count))
            if row.result_count == 0:
                empty += 1
            if row.reranked:
                reranked += 1
            dense.append(float(row.dense_ms))
            lexical.append(float(row.lexical_ms))
            rerank.append(float(row.rerank_ms))
        for rating in feedback_rows:
            value = rating.value if hasattr(rating, "value") else str(rating)
            feedback_counts[value] = feedback_counts.get(value, 0) + 1

        total = len(rows)
        notes: list[str] = []
        if total == 0:
            notes.append("No retrieval requests in this window.")
        if failures:
            notes.append(f"{failures} search(es) failed and are excluded from latency averages.")
        if not any(value > 0 for value in dense):
            notes.append("Dense latency is zero; only lexical retrieval ran in this window.")
        return RetrievalQualitySummary(
            window_days=window_days,
            requests=total,
            empty_results=empty,
            empty_rate=round(empty / successful, 4) if successful else 0.0,
            average_results=round(sum(results) / len(results), 2) if results else 0.0,
            average_latency_ms=round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
            p95_latency_ms=round(_p95(latencies), 2),
            average_dense_ms=round(sum(dense) / len(dense), 2) if dense else 0.0,
            average_lexical_ms=round(sum(lexical) / len(lexical), 2) if lexical else 0.0,
            average_rerank_ms=round(sum(rerank) / len(rerank), 2) if rerank else 0.0,
            failures=failures,
            reranked_requests=reranked,
            strategy_usage=strategy_usage,
            feedback=feedback_counts,
            feedback_total=sum(feedback_counts.values()),
            evaluation_runs=evaluation_runs,
            latest_evaluation_metrics=latest_metrics,
            latest_evaluation_at=latest_run.created_at if latest_run else None,
            notes=notes,
        )

    async def export_feedback(
        self, tenant: TenantContext, *, window_days: int = 30, limit: int = DEFAULT_FEEDBACK_LIMIT
    ) -> AnonymizedFeedbackExport:
        """Export feedback as anonymous rows. Requires the evaluation read right."""
        tenant.require(Permission.EVALUATION_READ)
        window_days = max(1, min(int(window_days), MAX_WINDOW_DAYS))
        limit = max(1, min(int(limit), DEFAULT_FEEDBACK_LIMIT))
        since = utcnow() - timedelta(days=window_days)
        conditions = [
            RetrievalFeedback.organization_id == tenant.organization_id,
            RetrievalFeedback.created_at >= since,
        ]
        if tenant.workspace_id is not None:
            conditions.append(RetrievalFeedback.workspace_id == tenant.workspace_id)
        async with self._database.read_only() as session:
            rows = (
                await session.execute(
                    sa.select(
                        RetrievalFeedback.rating,
                        RetrievalFeedback.chunk_id,
                        RetrievalFeedback.document_id,
                        RetrievalFeedback.created_at,
                        RetrievalEvent.strategy,
                        RetrievalEvent.result_count,
                        RetrievalEvent.latency_ms,
                    )
                    .outerjoin(RetrievalEvent, RetrievalEvent.id == RetrievalFeedback.event_id)
                    .where(*conditions)
                    .order_by(RetrievalFeedback.created_at.desc())
                    .limit(limit)
                )
            ).all()
        records = [
            AnonymizedFeedbackRecord(
                rating=row.rating,
                strategy=row.strategy,
                result_count=row.result_count,
                latency_ms=round(float(row.latency_ms), 2) if row.latency_ms is not None else None,
                had_chunk=row.chunk_id is not None,
                had_document=row.document_id is not None,
                rated_on=row.created_at.date().isoformat(),
            )
            for row in rows
        ]
        return AnonymizedFeedbackExport(
            generated_at=utcnow(),
            window_days=window_days,
            record_count=len(records),
            records=records,
            notes=[
                "Tenant, user, document, chunk and query identifiers are removed.",
                "Dates are reduced to the day.",
                "Feedback is not used to retrain any model in this phase.",
            ],
        )

    async def count_events(self, tenant: TenantContext, *, window_days: int = 7) -> int:
        since = utcnow() - timedelta(days=max(1, window_days))
        conditions: list[Any] = [
            RetrievalEvent.organization_id == tenant.organization_id,
            RetrievalEvent.created_at >= since,
        ]
        if tenant.workspace_id is not None:
            conditions.append(RetrievalEvent.workspace_id == tenant.workspace_id)
        async with self._database.read_only() as session:
            return int(
                (
                    await session.execute(
                        sa.select(sa.func.count(RetrievalEvent.id)).where(*conditions)
                    )
                ).scalar_one()
            )


__all__ = [
    "DEFAULT_FEEDBACK_LIMIT",
    "MAX_WINDOW_DAYS",
    "RetrievalQualityService",
    "query_fingerprint",
]
