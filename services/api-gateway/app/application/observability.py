"""Tenant-scoped observability storage, queries, alerts and retention."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from app.infrastructure.observability import (
    ObservabilityAlert,
    ObservabilityError,
    ObservabilityMetricEvent,
    ObservabilitySpan,
    ObservabilityTrace,
)
from nexus_common.db.session import Database
from nexus_common.enums import Permission
from nexus_common.exceptions import ConflictError, NotFoundError
from nexus_common.pagination import Page, PageParams
from nexus_observability.alerting import AlertEvaluator, AlertSeverity
from nexus_observability.error_classification import classify_exception, new_error_id
from nexus_security.tenant import TenantContext
from sqlalchemy import delete, func, select

_TRACE_RETENTION_DAYS = 30
_METRIC_RETENTION_DAYS = 30
_ERROR_RETENTION_DAYS = 60
_ALERT_RETENTION_DAYS = 90


class ObservabilityService:
    def __init__(self, database: Database) -> None:
        self._database = database
        self._alert_evaluator = AlertEvaluator()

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
                        select(func.count(ObservabilityTrace.id)).where(
                            ObservabilityTrace.organization_id == tenant.organization_id,
                            ObservabilityTrace.workspace_id == tenant.workspace_id,
                        )
                    )
                ).scalar_one()
            )
            errors = int(
                (
                    await session.execute(
                        select(func.count(ObservabilityError.id)).where(
                            ObservabilityError.organization_id == tenant.organization_id,
                            ObservabilityError.workspace_id == tenant.workspace_id,
                        )
                    )
                ).scalar_one()
            )
            alerts = int(
                (
                    await session.execute(
                        select(func.count(ObservabilityAlert.id)).where(
                            ObservabilityAlert.organization_id == tenant.organization_id,
                            ObservabilityAlert.workspace_id == tenant.workspace_id,
                            ObservabilityAlert.status == "active",
                        )
                    )
                ).scalar_one()
            )
            metric_events = int(
                (
                    await session.execute(
                        select(func.count(ObservabilityMetricEvent.id)).where(
                            ObservabilityMetricEvent.organization_id == tenant.organization_id,
                            ObservabilityMetricEvent.workspace_id == tenant.workspace_id,
                        )
                    )
                ).scalar_one()
            )
        return {
            "traces": executions,
            "errors": errors,
            "active_alerts": alerts,
            "metric_events": metric_events,
        }

    # ---------------------------------------------------------------- recording

    async def record_request(
        self,
        *,
        trace_id: str,
        request_id: str | None,
        correlation_id: str | None,
        organization_id: UUID | None,
        workspace_id: UUID | None,
        service: str,
        operation: str,
        status: str,
        duration_ms: float,
        error_category: str | None = None,
        error_message: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        trace = ObservabilityTrace(
            trace_id=trace_id,
            request_id=request_id,
            correlation_id=correlation_id,
            organization_id=organization_id,
            workspace_id=workspace_id,
            service=service,
            operation=operation,
            status=status,
            duration_ms=duration_ms,
            error_category=error_category,
            error_message=error_message[:500] if error_message else None,
            extra=metadata or {},
            started_at=datetime.now(UTC) - timedelta(milliseconds=duration_ms),
            ended_at=datetime.now(UTC),
        )
        try:
            async with self._database.transaction() as session:
                session.add(trace)
        except Exception as exc:  # best-effort persistence
            logging.getLogger(__name__).debug("observability persistence failed", exc_info=exc)

    async def record_span(
        self,
        *,
        trace_id: str,
        span_id: str,
        parent_span_id: str | None = None,
        name: str = "",
        operation: str = "",
        status: str = "ok",
        duration_ms: float = 0.0,
        attributes: dict[str, Any] | None = None,
        error_type: str | None = None,
    ) -> None:
        span = ObservabilitySpan(
            trace_id=trace_id,
            span_id=span_id,
            parent_span_id=parent_span_id,
            name=name or operation or "span",
            operation=operation,
            status=status,
            duration_ms=duration_ms,
            attributes=attributes or {},
            error_type=error_type,
            started_at=datetime.now(UTC) - timedelta(milliseconds=duration_ms),
            ended_at=datetime.now(UTC),
        )
        try:
            async with self._database.transaction() as session:
                session.add(span)
        except Exception as exc:  # best-effort persistence
            logging.getLogger(__name__).debug("observability persistence failed", exc_info=exc)

    async def record_metric(
        self,
        *,
        name: str,
        value: float,
        labels: dict[str, Any] | None = None,
        organization_id: UUID | None = None,
        workspace_id: UUID | None = None,
    ) -> None:
        event = ObservabilityMetricEvent(
            name=name,
            value=value,
            labels=labels or {},
            organization_id=organization_id,
            workspace_id=workspace_id,
        )
        try:
            async with self._database.transaction() as session:
                session.add(event)
        except Exception as exc:  # best-effort persistence
            logging.getLogger(__name__).debug("observability persistence failed", exc_info=exc)

    async def record_error(
        self,
        *,
        exc: BaseException | None = None,
        category: str | None = None,
        message: str | None = None,
        trace_id: str | None = None,
        request_id: str | None = None,
        organization_id: UUID | None = None,
        workspace_id: UUID | None = None,
        context: dict[str, Any] | None = None,
    ) -> str:
        if category is None:
            category = classify_exception(exc).value if exc is not None else "internal"
        error_id = new_error_id()
        safe_message = (message or (str(exc) if exc is not None else "error"))[:500]
        # Avoid storing raw exception text that may be sensitive: keep category-based generic.
        from nexus_observability.error_classification import ErrorCategory

        try:
            cat = ErrorCategory(category)
            safe_message = f"{cat.value} error"
        except ValueError:
            safe_message = "internal error"
        retryable = cat in {
            ErrorCategory.DATABASE,
            ErrorCategory.LLM_PROVIDER,
            ErrorCategory.TIMEOUT,
            ErrorCategory.RATE_LIMIT,
        } if False else False
        from nexus_observability.error_classification import is_retryable

        try:
            retryable = is_retryable(ErrorCategory(category))
        except ValueError:
            retryable = False
        event = ObservabilityError(
            error_id=error_id,
            category=category,
            message=safe_message,
            retryable=retryable,
            trace_id=trace_id,
            request_id=request_id,
            organization_id=organization_id,
            workspace_id=workspace_id,
            context=context or {},
        )
        try:
            async with self._database.transaction() as session:
                session.add(event)
        except Exception as exc:  # best-effort persistence
            logging.getLogger(__name__).debug("observability persistence failed", exc_info=exc)
        return error_id

    async def record_alert(
        self,
        *,
        alert_id: str,
        rule: str,
        severity: str,
        message: str,
        fingerprint: str,
        organization_id: UUID | None = None,
        workspace_id: UUID | None = None,
        metadata: dict[str, Any] | None = None,
        status: str = "active",
    ) -> None:
        alert = ObservabilityAlert(
            alert_id=alert_id,
            rule=rule,
            severity=severity,
            message=message,
            fingerprint=fingerprint,
            organization_id=organization_id,
            workspace_id=workspace_id,
            extra=metadata or {},
            status=status,
        )
        try:
            async with self._database.transaction() as session:
                session.add(alert)
        except Exception as exc:  # best-effort persistence
            logging.getLogger(__name__).debug("observability persistence failed", exc_info=exc)

    # ---------------------------------------------------------------- queries

    async def list_traces(
        self,
        tenant: TenantContext,
        *,
        params: PageParams,
        service: str | None = None,
        operation: str | None = None,
        status: str | None = None,
        trace_id: str | None = None,
        request_id: str | None = None,
        correlation_id: str | None = None,
        error_category: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> Page[dict[str, Any]]:
        tenant.require(Permission.AGENT_READ)
        if tenant.workspace_id is None:
            raise ConflictError("Select a workspace first.", code="workspace_required")
        async with self._database.read_only() as session:
            conditions = [
                ObservabilityTrace.organization_id == tenant.organization_id,
                ObservabilityTrace.workspace_id == tenant.workspace_id,
            ]
            if service:
                conditions.append(ObservabilityTrace.service == service)
            if operation:
                conditions.append(ObservabilityTrace.operation == operation)
            if status:
                conditions.append(ObservabilityTrace.status == status)
            if trace_id:
                conditions.append(ObservabilityTrace.trace_id == trace_id)
            if request_id:
                conditions.append(ObservabilityTrace.request_id == request_id)
            if correlation_id:
                conditions.append(ObservabilityTrace.correlation_id == correlation_id)
            if error_category:
                conditions.append(ObservabilityTrace.error_category == error_category)
            if since:
                conditions.append(ObservabilityTrace.created_at >= since)
            if until:
                conditions.append(ObservabilityTrace.created_at <= until)

            statement = (
                select(ObservabilityTrace)
                .where(*conditions)
                .order_by(ObservabilityTrace.created_at.desc())
                .offset(params.offset)
                .limit(params.limit)
            )
            rows = list((await session.execute(statement)).scalars().all())
            total_statement = select(func.count(ObservabilityTrace.id)).where(*conditions)
            total = int((await session.execute(total_statement)).scalar_one())

            items = [self._trace_dict(row) for row in rows]
        return Page.build(items, page=params.page, size=params.size, total=total)

    async def get_trace(self, tenant: TenantContext, trace_id: str) -> dict[str, Any]:
        tenant.require(Permission.AGENT_READ)
        if tenant.workspace_id is None:
            raise ConflictError("Select a workspace first.", code="workspace_required")
        async with self._database.read_only() as session:
            trace_row = (
                await session.execute(
                    select(ObservabilityTrace).where(
                        ObservabilityTrace.trace_id == trace_id,
                        ObservabilityTrace.organization_id == tenant.organization_id,
                        ObservabilityTrace.workspace_id == tenant.workspace_id,
                    )
                )
            ).scalar_one_or_none()
            if trace_row is None:
                raise NotFoundError("Trace not found.", code="trace_not_found")
            spans = list(
                (
                    await session.execute(
                        select(ObservabilitySpan)
                        .where(ObservabilitySpan.trace_id == trace_id)
                        .order_by(ObservabilitySpan.started_at.asc())
                    )
                ).scalars().all()
            )
        return {
            "trace": self._trace_dict(trace_row),
            "spans": [self._span_dict(span) for span in spans],
        }

    async def list_errors(
        self,
        tenant: TenantContext,
        *,
        params: PageParams,
        category: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> Page[dict[str, Any]]:
        tenant.require(Permission.AGENT_READ)
        if tenant.workspace_id is None:
            raise ConflictError("Select a workspace first.", code="workspace_required")
        async with self._database.read_only() as session:
            conditions = [
                ObservabilityError.organization_id == tenant.organization_id,
                ObservabilityError.workspace_id == tenant.workspace_id,
            ]
            if category:
                conditions.append(ObservabilityError.category == category)
            if since:
                conditions.append(ObservabilityError.created_at >= since)
            if until:
                conditions.append(ObservabilityError.created_at <= until)
            statement = (
                select(ObservabilityError)
                .where(*conditions)
                .order_by(ObservabilityError.created_at.desc())
                .offset(params.offset)
                .limit(params.limit)
            )
            rows = list((await session.execute(statement)).scalars().all())
            total = int(
                (
                    await session.execute(
                        select(func.count(ObservabilityError.id)).where(*conditions)
                    )
                ).scalar_one()
            )
            items = [self._error_dict(row) for row in rows]
        return Page.build(items, page=params.page, size=params.size, total=total)

    async def list_alerts(
        self,
        tenant: TenantContext,
        *,
        params: PageParams,
        severity: str | None = None,
        status: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> Page[dict[str, Any]]:
        tenant.require(Permission.AGENT_READ)
        if tenant.workspace_id is None:
            raise ConflictError("Select a workspace first.", code="workspace_required")
        async with self._database.read_only() as session:
            conditions = [
                ObservabilityAlert.organization_id == tenant.organization_id,
                ObservabilityAlert.workspace_id == tenant.workspace_id,
            ]
            if severity:
                conditions.append(ObservabilityAlert.severity == severity)
            if status:
                conditions.append(ObservabilityAlert.status == status)
            if since:
                conditions.append(ObservabilityAlert.created_at >= since)
            if until:
                conditions.append(ObservabilityAlert.created_at <= until)
            statement = (
                select(ObservabilityAlert)
                .where(*conditions)
                .order_by(ObservabilityAlert.created_at.desc())
                .offset(params.offset)
                .limit(params.limit)
            )
            rows = list((await session.execute(statement)).scalars().all())
            total = int(
                (
                    await session.execute(
                        select(func.count(ObservabilityAlert.id)).where(*conditions)
                    )
                ).scalar_one()
            )
            items = [self._alert_dict(row) for row in rows]
        return Page.build(items, page=params.page, size=params.size, total=total)

    async def timeseries(
        self,
        tenant: TenantContext,
        *,
        metric: str = "http_request_duration_seconds",
        since: datetime | None = None,
        until: datetime | None = None,
        bucket: str = "hour",
    ) -> list[dict[str, Any]]:
        tenant.require(Permission.AGENT_READ)
        if tenant.workspace_id is None:
            raise ConflictError("Select a workspace first.", code="workspace_required")
        since = since or (datetime.now(UTC) - timedelta(days=1))
        until = until or datetime.now(UTC)
        async with self._database.read_only() as session:
            statement = select(ObservabilityMetricEvent).where(
                ObservabilityMetricEvent.organization_id == tenant.organization_id,
                ObservabilityMetricEvent.workspace_id == tenant.workspace_id,
                ObservabilityMetricEvent.name == metric,
                ObservabilityMetricEvent.created_at >= since,
                ObservabilityMetricEvent.created_at <= until,
            )
            rows = list((await session.execute(statement)).scalars().all())
        # Aggregate in Python to stay database-agnostic.
        buckets: dict[str, list[float]] = {}
        for row in rows:
            key = self._bucket_key(row.created_at, bucket)
            buckets.setdefault(key, []).append(row.value)
        result = []
        for key in sorted(buckets):
            values = buckets[key]
            result.append(
                {
                    "bucket": key,
                    "count": len(values),
                    "value": (sum(values) / len(values)) if values else 0.0,
                    "min": min(values) if values else 0.0,
                    "max": max(values) if values else 0.0,
                    "sum": sum(values),
                }
            )
        return result

    async def summary(self, tenant: TenantContext) -> dict[str, Any]:
        tenant.require(Permission.AGENT_READ)
        if tenant.workspace_id is None:
            raise ConflictError("Select a workspace first.", code="workspace_required")
        metrics = await self.metrics(tenant)
        traces_page = await self.list_traces(tenant, params=PageParams(page=1, size=100))
        errors_page = await self.list_errors(tenant, params=PageParams(page=1, size=100))
        alerts_page = await self.list_alerts(
            tenant, params=PageParams(page=1, size=100), status="active"
        )
        durations = [t["duration_ms"] for t in traces_page.items]
        error_rate = 0.0
        if traces_page.total:
            error_count = sum(1 for t in traces_page.items if t["status"] != "ok")
            error_rate = error_count / max(1, len(traces_page.items))
        percentiles = self._percentiles(durations)
        # Evaluate simple alerts based on recent data.
        await self._evaluate_alerts(tenant, traces_page.total, errors_page.total, percentiles)
        return {
            "metrics": metrics,
            "trace_count": traces_page.total,
            "error_count": errors_page.total,
            "active_alerts": len(alerts_page.items),
            "latency_ms": percentiles,
            "error_rate": round(error_rate, 4),
        }

    async def cleanup(self, retention_days: int = _TRACE_RETENTION_DAYS) -> dict[str, int]:
        cutoff = datetime.now(UTC) - timedelta(days=retention_days)
        deleted = {"traces": 0, "spans": 0, "metrics": 0, "errors": 0, "alerts": 0}
        async with self._database.transaction() as session:
            for model, key in (
                (ObservabilityTrace, "traces"),
                (ObservabilitySpan, "spans"),
                (ObservabilityMetricEvent, "metrics"),
                (ObservabilityError, "errors"),
                (ObservabilityAlert, "alerts"),
            ):
                stmt_cutoff = cutoff
                statement = delete(model)
                if hasattr(model, "created_at"):
                    statement = statement.where(model.created_at < stmt_cutoff)
                result = await session.execute(statement)
                deleted[key] = getattr(result, "rowcount", 0) or 0
        return deleted

    # ---------------------------------------------------------------- helpers

    def _trace_dict(self, row: ObservabilityTrace) -> dict[str, Any]:
        return {
            "id": str(row.id),
            "trace_id": row.trace_id,
            "request_id": row.request_id,
            "correlation_id": row.correlation_id,
            "organization_id": str(row.organization_id) if row.organization_id else None,
            "workspace_id": str(row.workspace_id) if row.workspace_id else None,
            "service": row.service,
            "operation": row.operation,
            "status": row.status,
            "started_at": row.started_at.isoformat() if row.started_at else None,
            "ended_at": row.ended_at.isoformat() if row.ended_at else None,
            "duration_ms": row.duration_ms,
            "error_category": row.error_category,
            "error_message": row.error_message,
            "metadata": row.extra or {},
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }

    def _span_dict(self, row: ObservabilitySpan) -> dict[str, Any]:
        return {
            "id": str(row.id),
            "trace_id": row.trace_id,
            "span_id": row.span_id,
            "parent_span_id": row.parent_span_id,
            "name": row.name,
            "operation": row.operation,
            "status": row.status,
            "started_at": row.started_at.isoformat() if row.started_at else None,
            "ended_at": row.ended_at.isoformat() if row.ended_at else None,
            "duration_ms": row.duration_ms,
            "attributes": row.attributes or {},
            "error_type": row.error_type,
        }

    def _error_dict(self, row: ObservabilityError) -> dict[str, Any]:
        return {
            "id": str(row.id),
            "error_id": row.error_id,
            "category": row.category,
            "message": row.message,
            "retryable": row.retryable,
            "trace_id": row.trace_id,
            "request_id": row.request_id,
            "organization_id": str(row.organization_id) if row.organization_id else None,
            "workspace_id": str(row.workspace_id) if row.workspace_id else None,
            "context": row.context or {},
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }

    def _alert_dict(self, row: ObservabilityAlert) -> dict[str, Any]:
        return {
            "id": str(row.id),
            "alert_id": row.alert_id,
            "rule": row.rule,
            "severity": row.severity,
            "message": row.message,
            "status": row.status,
            "fingerprint": row.fingerprint,
            "organization_id": str(row.organization_id) if row.organization_id else None,
            "workspace_id": str(row.workspace_id) if row.workspace_id else None,
            "metadata": row.extra or {},
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
        }

    def _bucket_key(self, value: datetime, bucket: str) -> str:
        if bucket == "minute":
            return value.replace(second=0, microsecond=0).isoformat()
        if bucket == "day":
            return value.date().isoformat()
        return value.replace(minute=0, second=0, microsecond=0).isoformat()

    def _percentiles(self, values: list[float]) -> dict[str, float]:
        if not values:
            return {"p50": 0.0, "p95": 0.0, "p99": 0.0, "max": 0.0}
        ordered = sorted(values)
        def pct(p: float) -> float:
            if not ordered:
                return 0.0
            index = min(len(ordered) - 1, round((p / 100.0) * (len(ordered) - 1)))
            return round(ordered[index], 2)
        return {
            "p50": pct(50),
            "p95": pct(95),
            "p99": pct(99),
            "max": round(ordered[-1], 2),
        }

    async def _evaluate_alerts(
        self, tenant: TenantContext, trace_count: int, error_count: int, percentiles: dict[str, float]
    ) -> None:
        # Evaluate simple thresholds and persist new alerts (deduplicated).
        error_rate = (error_count / trace_count) if trace_count else 0.0
        if trace_count >= 5 and error_rate >= 0.5:
            alert = self._alert_evaluator.fire(
                rule="high_error_rate",
                severity=AlertSeverity.ERROR,
                message="Elevated API error rate detected.",
                scope=f"{tenant.organization_id}:{tenant.workspace_id}",
                metadata={"error_rate": round(error_rate, 4), "trace_count": trace_count},
            )
            if alert is not None:
                await self.record_alert(
                    alert_id=alert.id,
                    rule=alert.rule,
                    severity=alert.severity.value,
                    message=alert.message,
                    fingerprint=alert.fingerprint,
                    organization_id=tenant.organization_id,
                    workspace_id=tenant.workspace_id,
                    metadata=alert.metadata,
                )
        if percentiles.get("p95", 0.0) >= 1000.0:
            alert = self._alert_evaluator.fire(
                rule="high_latency",
                severity=AlertSeverity.WARNING,
                message="High API latency detected.",
                scope=f"{tenant.organization_id}:{tenant.workspace_id}",
                metadata={"p95_ms": percentiles["p95"]},
            )
            if alert is not None:
                await self.record_alert(
                    alert_id=alert.id,
                    rule=alert.rule,
                    severity=alert.severity.value,
                    message=alert.message,
                    fingerprint=alert.fingerprint,
                    organization_id=tenant.organization_id,
                    workspace_id=tenant.workspace_id,
                    metadata=alert.metadata,
                )



__all__ = ["ObservabilityService"]
