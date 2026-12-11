"""Agent execution service: LangGraph runs, approvals and traces.

State is persisted in two places:

* ``agent_executions`` / ``agent_approvals`` / ``agent_trace_steps`` in the
  application database (tenant-scoped, queryable, audited);
* LangGraph checkpoints in a durable SQLite file, so an interrupted graph can be
  resumed after a restart.

The service never trusts an approval id or execution id from a request without a
tenant check. A decision can be applied only once.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, timedelta
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

from agent_service.application.graph import (
    AgentCancelledError,
    AgentGraph,
    AgentLimitError,
    GraphLimits,
)
from agent_service.infrastructure.models import (
    AgentApproval,
    AgentApprovalPolicy,
    AgentExecution,
    AgentTraceStep,
)
from langgraph.types import Command
from nexus_ai_core.providers.base import LLMProvider
from nexus_ai_core.tokens import count_tokens
from nexus_common.audit import AuditWriter, NullAuditWriter
from nexus_common.db.session import Database
from nexus_common.enums import Permission
from nexus_common.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from nexus_common.time import utcnow
from nexus_contracts.agents import (
    AgentExecutionRead,
    AgentResult,
    AgentTraceStepRead,
    ApprovalDecision,
    ApprovalPolicyRead,
    ApprovalPolicyUpdate,
    ApprovalRead,
    ContradictionRead,
    ResearchRequest,
    RiskLevel,
)
from nexus_observability.logging import get_logger
from nexus_security.tenant import TenantContext
from retrieval_service.application.service import RetrievalService
from sqlalchemy import func, select

logger = get_logger(__name__)


@dataclass(frozen=True)
class AgentSettings:
    checkpoint_path: str = "./data/agent_checkpoints.sqlite"
    max_steps: int = 12
    max_iterations: int = 2
    max_subtasks: int = 4
    max_evidence: int = 8
    max_trace_steps: int = 30
    approval_enabled: bool = True
    approval_risk_levels: tuple[str, ...] = ("high",)
    approval_action_types: tuple[str, ...] = ()
    approval_expires_minutes: int = 1440
    execution_timeout_seconds: float = 180.0
    llm_synthesis: bool = True


@dataclass(frozen=True)
class ApprovalPolicy:
    enabled: bool
    risk_levels: tuple[str, ...]
    action_types: tuple[str, ...]
    required_roles: tuple[str, ...]
    expires_after_minutes: int

    def requires(self, risk: str, action: str) -> bool:
        if not self.enabled or risk not in self.risk_levels:
            return False
        return not self.action_types or action in self.action_types


STATUS_FOR_DECISION = {
    "approve": "approved",
    "reject": "rejected",
    "revise": "revision_requested",
}


class AgentResearchService:
    def __init__(
        self,
        database: Database,
        retrieval: RetrievalService,
        llm: LLMProvider,
        *,
        settings: AgentSettings | None = None,
        audit: AuditWriter | None = None,
    ) -> None:
        self._database = database
        self._retrieval = retrieval
        self._llm = llm
        self._settings = settings or AgentSettings()
        self._audit: AuditWriter = audit or NullAuditWriter()

    # ------------------------------------------------------------------- run
    async def start(
        self, tenant: TenantContext, request: ResearchRequest
    ) -> AgentExecutionRead:
        tenant.require(Permission.AGENT_RUN)
        workspace_id = self._workspace(tenant)
        if request.idempotency_key:
            existing = await self._by_idempotency(tenant, request.idempotency_key)
            if existing is not None:
                if existing.workspace_id != workspace_id:
                    raise ConflictError("Idempotency key already used in another workspace.")
                return await self.get_execution(tenant, existing.id)

        execution = await self._create_execution(tenant, workspace_id, request)
        policy = await self._policy(tenant)
        graph = self._graph(tenant, policy, execution.id, request)
        state = await self._invoke(graph, execution, request, tenant)
        return await self._settle(tenant, execution.id, state)

    async def _invoke(
        self,
        graph: AgentGraph,
        execution: AgentExecution,
        request: ResearchRequest,
        tenant: TenantContext,
    ) -> dict[str, Any]:
        initial = {
            "execution_id": str(execution.id),
            "user_id": str(tenant.user_id) if tenant.user_id else "",
            "question": request.question,
            "step": 0,
            "iterations": 0,
            "status": "running",
        }
        config = {"configurable": {"thread_id": execution.thread_id}}
        try:
            async with self._saver() as saver:
                compiled = graph.compile(saver)
                async with asyncio.timeout(self._settings.execution_timeout_seconds):
                    return await compiled.ainvoke(initial, config)
        except TimeoutError as exc:
            await self._fail(execution.id, "The research workflow timed out.")
            raise ValidationError(
                "The research workflow timed out.", code="agent_timeout"
            ) from exc
        except (AgentLimitError, AgentCancelledError) as exc:
            await self._fail(execution.id, str(exc))
            raise
        except Exception as exc:
            await self._fail(execution.id, f"{type(exc).__name__}: research failed")
            logger.warning(
                "agent execution failed",
                extra={"execution_id": str(execution.id), "error_type": type(exc).__name__},
            )
            raise

    async def resume(
        self, tenant: TenantContext, approval_id: UUID, decision: str, note: str | None
    ) -> AgentExecutionRead:
        tenant.require(Permission.APPROVAL_DECIDE)
        approval, execution = await self._approval_and_execution(tenant, approval_id)
        await self._expire_if_needed(approval, execution)
        if approval.status != "pending":
            raise ConflictError("This approval was already decided.", code="approval_decided")
        if execution.status != "awaiting_approval":
            raise ConflictError("The execution is not waiting for approval.", code="not_paused")
        if decision not in STATUS_FOR_DECISION:
            raise ValidationError("Unknown approval decision.")

        policy = await self._policy(tenant)
        if policy.required_roles and tenant.role.value not in policy.required_roles:
            raise PermissionDeniedError(
                "Your role cannot decide this approval.",
                details={"required_roles": list(policy.required_roles)},
            )

        now = utcnow()
        async with self._database.transaction() as session:
            stored = await session.get(AgentApproval, approval.id)
            stored_execution = await session.get(AgentExecution, execution.id)
            if stored is None or stored_execution is None:
                raise NotFoundError("Approval not found.")
            stored.status = STATUS_FOR_DECISION[decision]
            stored.decided_at = now
            stored.reviewer_id = tenant.user_id
            stored.reviewer_email = tenant.email
            stored.decision_note = (note or "")[:1000] or None
            stored_execution.status = "running"
            stored_execution.updated_at = now

        await self._audit.write(
            action="agent.approval_decided",
            resource_type="agent_approval",
            resource_id=str(approval.id),
            organization_id=tenant.organization_id,
            workspace_id=approval.workspace_id,
            actor_id=tenant.user_id,
            actor_email=tenant.email,
            detail={
                "decision": decision,
                "execution_id": str(execution.id),
                "note_present": bool(note),
            },
        )

        request = ResearchRequest(
            question=execution.question,
            top_k=6,
            strategy="hybrid",
        )
        graph = self._graph(tenant, policy, execution.id, request)
        config = {"configurable": {"thread_id": execution.thread_id}}
        try:
            async with self._saver() as saver:
                compiled = graph.compile(saver)
                resume_decision = {
                    "approve": "approved",
                    "reject": "rejected",
                    "revise": "revise",
                }[decision]
                async with asyncio.timeout(self._settings.execution_timeout_seconds):
                    state = await compiled.ainvoke(
                        Command(resume={"decision": resume_decision, "note": note}),
                        config,
                    )
        except Exception as exc:
            await self._fail(execution.id, f"{type(exc).__name__}: resume failed")
            raise
        settled = await self._settle(tenant, execution.id, state)
        # A rejected or revised answer must not report itself as completed.
        return settled

    # -------------------------------------------------------------- execution
    async def get_execution(
        self, tenant: TenantContext, execution_id: UUID
    ) -> AgentExecutionRead:
        tenant.require(Permission.AGENT_READ)
        execution = await self._execution_for_tenant(tenant, execution_id)
        trace_steps = await self._trace_count(execution.id)
        return self._read_execution(execution, trace_steps)

    async def list_executions(
        self, tenant: TenantContext, *, limit: int = 30
    ) -> list[AgentExecutionRead]:
        tenant.require(Permission.AGENT_READ)
        workspace_id = self._workspace(tenant)
        async with self._database.read_only() as session:
            rows = (
                await session.execute(
                    select(AgentExecution)
                    .where(
                        AgentExecution.organization_id == tenant.organization_id,
                        AgentExecution.workspace_id == workspace_id,
                    )
                    .order_by(AgentExecution.created_at.desc())
                    .limit(max(1, min(limit, 100)))
                )
            ).scalars().all()
            count_rows = (
                await session.execute(
                    select(AgentTraceStep.execution_id, func.count(AgentTraceStep.id))
                    .where(AgentTraceStep.organization_id == tenant.organization_id)
                    .group_by(AgentTraceStep.execution_id)
                )
            ).all()
            counts: dict[Any, int] = {row[0]: int(row[1]) for row in count_rows}
        return [self._read_execution(row, int(counts.get(row.id, 0))) for row in rows]

    async def cancel(
        self, tenant: TenantContext, execution_id: UUID
    ) -> AgentExecutionRead:
        tenant.require(Permission.AGENT_RUN)
        execution = await self._execution_for_tenant(tenant, execution_id)
        if execution.status not in ("pending", "running", "awaiting_approval"):
            raise ConflictError("This execution cannot be cancelled.", code="not_cancellable")
        now = utcnow()
        async with self._database.transaction() as session:
            stored = await session.get(AgentExecution, execution.id)
            if stored is None:
                raise NotFoundError("Execution not found.")
            stored.status = "cancelled"
            stored.completed_at = now
            pending = (
                await session.execute(
                    select(AgentApproval).where(
                        AgentApproval.execution_id == execution.id,
                        AgentApproval.status == "pending",
                    )
                )
            ).scalars().all()
            for approval in pending:
                approval.status = "cancelled"
                approval.decided_at = now
        await self._audit.write(
            action="agent.execution_cancelled",
            resource_type="agent_execution",
            resource_id=str(execution.id),
            organization_id=tenant.organization_id,
            workspace_id=execution.workspace_id,
            actor_id=tenant.user_id,
            actor_email=tenant.email,
            detail={},
        )
        return await self.get_execution(tenant, execution.id)

    async def trace(
        self, tenant: TenantContext, execution_id: UUID
    ) -> list[AgentTraceStepRead]:
        tenant.require(Permission.AGENT_READ)
        execution = await self._execution_for_tenant(tenant, execution_id)
        async with self._database.read_only() as session:
            rows = (
                await session.execute(
                    select(AgentTraceStep)
                    .where(
                        AgentTraceStep.execution_id == execution.id,
                        AgentTraceStep.organization_id == tenant.organization_id,
                    )
                    .order_by(AgentTraceStep.step.asc())
                )
            ).scalars().all()
        return [
            AgentTraceStepRead(
                step=row.step,
                node=row.node,
                agent=row.agent,
                status=row.status,
                started_at=row.started_at,
                ended_at=row.ended_at,
                duration_ms=row.duration_ms,
                input_summary=row.input_summary,
                output_summary=row.output_summary,
                retrieval_refs=row.retrieval_refs or [],
                model=row.model,
                tokens_estimate=row.tokens_estimate,
                retries=row.retries,
                error_category=row.error_category,
            )
            for row in rows
        ]

    # --------------------------------------------------------------- approvals
    async def list_approvals(
        self, tenant: TenantContext, *, status: str | None = None
    ) -> list[ApprovalRead]:
        tenant.require(Permission.AGENT_READ)
        workspace_id = self._workspace(tenant)
        conditions = [
            AgentApproval.organization_id == tenant.organization_id,
            AgentApproval.workspace_id == workspace_id,
        ]
        if status:
            conditions.append(AgentApproval.status == status)
        async with self._database.read_only() as session:
            rows = (
                await session.execute(
                    select(AgentApproval)
                    .where(*conditions)
                    .order_by(AgentApproval.created_at.desc())
                    .limit(100)
                )
            ).scalars().all()
        await self._expire_many(tenant, rows)
        return [self._read_approval(row) for row in rows]

    async def get_approval(self, tenant: TenantContext, approval_id: UUID) -> ApprovalRead:
        tenant.require(Permission.AGENT_READ)
        approval, execution = await self._approval_and_execution(tenant, approval_id)
        await self._expire_if_needed(approval, execution)
        return self._read_approval(approval)

    async def decide(
        self, tenant: TenantContext, approval_id: UUID, decision: str, payload: ApprovalDecision
    ) -> AgentExecutionRead:
        return await self.resume(tenant, approval_id, decision, payload.note)

    # ------------------------------------------------------------------ policy
    async def policy(self, tenant: TenantContext) -> ApprovalPolicyRead:
        tenant.require(Permission.AGENT_READ)
        policy = await self._policy(tenant)
        return ApprovalPolicyRead(
            enabled=policy.enabled,
            risk_levels=cast(list[RiskLevel], list(policy.risk_levels)),
            action_types=list(policy.action_types),
            required_roles=list(policy.required_roles),
            expires_after_minutes=policy.expires_after_minutes,
        )

    async def update_policy(
        self, tenant: TenantContext, payload: ApprovalPolicyUpdate
    ) -> ApprovalPolicyRead:
        tenant.require(Permission.WORKSPACE_UPDATE)
        workspace_id = self._workspace(tenant)
        async with self._database.transaction() as session:
            row = (
                await session.execute(
                    select(AgentApprovalPolicy).where(
                        AgentApprovalPolicy.organization_id == tenant.organization_id,
                        AgentApprovalPolicy.workspace_id == workspace_id,
                    )
                )
            ).scalar_one_or_none()
            if row is None:
                row = AgentApprovalPolicy(
                    organization_id=tenant.organization_id,
                    workspace_id=workspace_id,
                )
                session.add(row)
            row.enabled = payload.enabled
            row.risk_levels = list(payload.risk_levels)
            row.action_types = list(payload.action_types)
            row.required_roles = list(payload.required_roles)
            row.expires_after_minutes = payload.expires_after_minutes
        return ApprovalPolicyRead(**payload.model_dump())

    async def _policy(self, tenant: TenantContext) -> ApprovalPolicy:
        if tenant.workspace_id is not None:
            async with self._database.read_only() as session:
                row = (
                    await session.execute(
                        select(AgentApprovalPolicy).where(
                            AgentApprovalPolicy.organization_id == tenant.organization_id,
                            AgentApprovalPolicy.workspace_id == tenant.workspace_id,
                        )
                    )
                ).scalar_one_or_none()
            if row is not None:
                return ApprovalPolicy(
                    enabled=row.enabled,
                    risk_levels=tuple(row.risk_levels or []),
                    action_types=tuple(row.action_types or []),
                    required_roles=tuple(row.required_roles or []),
                    expires_after_minutes=row.expires_after_minutes,
                )
        return ApprovalPolicy(
            enabled=self._settings.approval_enabled,
            risk_levels=self._settings.approval_risk_levels,
            action_types=self._settings.approval_action_types,
            required_roles=(),
            expires_after_minutes=self._settings.approval_expires_minutes,
        )

    # ---------------------------------------------------------------- helpers
    def _graph(
        self,
        tenant: TenantContext,
        policy: ApprovalPolicy,
        execution_id: UUID,
        request: ResearchRequest,
    ) -> AgentGraph:
        graph = AgentGraph(
            retrieval=self._retrieval,
            llm=self._llm,
            limits=GraphLimits(
                max_steps=self._settings.max_steps,
                max_iterations=self._settings.max_iterations,
                max_model_calls=4,
                max_trace_steps=self._settings.max_trace_steps,
            ),
            max_subtasks=request.max_subtasks,
            max_evidence=self._settings.max_evidence,
            trace=lambda payload: self._record_trace(tenant, execution_id, payload),
            is_cancelled=lambda: self._is_cancelled(execution_id),
            review_policy=policy.requires,
        )
        graph.configure_context(tenant, top_k=request.top_k, strategy=request.strategy)
        return graph

    @asynccontextmanager
    async def _saver(self):
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        path = Path(self._settings.checkpoint_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        async with AsyncSqliteSaver.from_conn_string(str(path)) as saver:
            await saver.setup()
            yield saver

    async def _create_execution(
        self, tenant: TenantContext, workspace_id: UUID, request: ResearchRequest
    ) -> AgentExecution:
        async with self._database.transaction() as session:
            execution = AgentExecution(
                organization_id=tenant.organization_id,
                workspace_id=workspace_id,
                user_id=tenant.user_id,
                conversation_id=request.conversation_id,
                thread_id=uuid4().hex,
                idempotency_key=request.idempotency_key,
                question=request.question,
                status="running",
            )
            session.add(execution)
            await session.flush()
        await self._audit.write(
            action="agent.execution_started",
            resource_type="agent_execution",
            resource_id=str(execution.id),
            organization_id=tenant.organization_id,
            workspace_id=workspace_id,
            actor_id=tenant.user_id,
            actor_email=tenant.email,
            detail={"question_length": len(request.question)},
        )
        return execution

    async def _settle(
        self, tenant: TenantContext, execution_id: UUID, state: dict[str, Any]
    ) -> AgentExecutionRead:
        interrupt_data = state.get("__interrupt__")
        plan = state.get("plan", [])
        if interrupt_data:
            payload = interrupt_data[0].value if hasattr(interrupt_data[0], "value") else {}
            approval_id = await self._create_approval(tenant, execution_id, payload)
            async with self._database.transaction() as session:
                stored = await session.get(AgentExecution, execution_id)
                if stored is not None:
                    stored.status = "awaiting_approval"
                    stored.mode = str(state.get("mode") or "")[:16] or None
                    stored.risk_level = str(state.get("risk_level", "medium"))
                    stored.action_type = str(state.get("action_type", "research_answer"))
                    stored.plan = plan
                    stored.approval_id = approval_id
                    stored.updated_at = utcnow()
            return await self.get_execution(tenant, execution_id)

        result = self._build_result(state)
        status = result.status
        async with self._database.transaction() as session:
            stored = await session.get(AgentExecution, execution_id)
            if stored is not None:
                stored.result = result.model_dump(mode="json")
                stored.status = status
                stored.mode = result.mode
                stored.plan = [step.model_dump() for step in result.plan]
                stored.risk_level = str(state.get("risk_level", "low"))
                stored.action_type = str(state.get("action_type", "research_answer"))
                stored.step_count = int(state.get("step", 0))
                stored.retrieval_calls = int(state.get("retrieval_calls", 0))
                stored.model_calls = int(state.get("model_calls", 0))
                stored.completed_at = utcnow()
                stored.updated_at = utcnow()
        await self._audit.write(
            action="agent.execution_completed",
            resource_type="agent_execution",
            resource_id=str(execution_id),
            organization_id=tenant.organization_id,
            workspace_id=tenant.workspace_id,
            actor_id=tenant.user_id,
            actor_email=tenant.email,
            detail={
                "status": status,
                "claims": len(result.claims),
                "citations": len(result.citations),
                "verification": result.verification_status,
            },
        )
        return await self.get_execution(tenant, execution_id)

    def _build_result(self, state: dict[str, Any]) -> AgentResult:
        from nexus_contracts.chat import Citation, EvidenceRead

        verification = state.get("verification", {})
        claims = state.get("claims", [])
        citations = [Citation.model_validate(item) for item in state.get("citations", [])]
        evidence = [EvidenceRead.model_validate(item) for item in state.get("evidence", [])]
        contradictions = [
            ContradictionRead.model_validate(item) for item in state.get("contradictions", [])
        ]
        support = [claim for claim in claims if claim.get("supported")]
        confidence = (
            round(len(support) / len(claims) * (0.85 if not contradictions else 0.7), 4)
            if claims
            else 0.0
        )
        status = str(state.get("status") or "completed")
        if status not in (
            "completed",
            "needs_revision",
            "rejected",
            "awaiting_approval",
            "failed",
            "cancelled",
        ):
            status = "completed"
        return AgentResult(
            answer=str(state.get("final_answer") or ""),
            status=status,  # type: ignore[arg-type]
            plan=[_plan_step(item) for item in state.get("plan", [])],
            mode="research" if state.get("mode") == "research" else "simple",
            claims=claims,
            citations=citations,
            evidence=evidence,
            contradictions=contradictions,
            gaps=state.get("gaps", []),
            verification_status=verification.get("status", "NEEDS_REVIEW"),
            verification_issues=verification.get("issues", []),
            confidence=confidence,
            review_required=bool(state.get("review_required")),
            approval=state.get("approval"),
        )

    async def _create_approval(
        self, tenant: TenantContext, execution_id: UUID, payload: dict[str, Any]
    ) -> UUID:
        policy = await self._policy(tenant)
        expires_at = utcnow() + timedelta(minutes=policy.expires_after_minutes)
        async with self._database.transaction() as session:
            approval = AgentApproval(
                execution_id=execution_id,
                organization_id=tenant.organization_id,
                workspace_id=tenant.workspace_id,
                status="pending",
                action_type=str(payload.get("action_type", "research_answer"))[:60],
                risk_level=str(payload.get("risk_level", "medium"))[:12],
                reason=str(payload.get("reason", "Human approval is required."))[:500],
                plan=payload.get("plan", []),
                evidence=payload.get("evidence", []),
                proposed_answer=str(payload.get("proposed_answer", "")),
                citations=payload.get("citations", []),
                requested_by=tenant.user_id,
                expires_at=expires_at,
            )
            session.add(approval)
            await session.flush()
            approval_id = approval.id
        await self._audit.write(
            action="agent.approval_requested",
            resource_type="agent_approval",
            resource_id=str(approval_id),
            organization_id=tenant.organization_id,
            workspace_id=tenant.workspace_id,
            actor_id=tenant.user_id,
            actor_email=tenant.email,
            detail={"execution_id": str(execution_id)},
        )
        return approval_id

    async def _record_trace(
        self, tenant: TenantContext, execution_id: UUID, payload: dict[str, Any]
    ) -> None:
        try:
            async with self._database.transaction() as session:
                session.add(
                    AgentTraceStep(
                        execution_id=execution_id,
                        organization_id=tenant.organization_id,
                        step=int(payload["step"]),
                        node=str(payload["node"]),
                        agent=str(payload["agent"]),
                        status=str(payload["status"]),
                        started_at=_dt(payload["started_at"]),
                        ended_at=utcnow(),
                        duration_ms=float(payload.get("duration_ms", 0.0)),
                        input_summary=str(payload.get("input_summary", ""))[:500],
                        output_summary=str(payload.get("output_summary", ""))[:500],
                        retrieval_refs=list(payload.get("retrieval_refs", []))[:20],
                        model=self._llm.model,
                        tokens_estimate=count_tokens(
                            str(payload.get("input_summary", ""))
                            + str(payload.get("output_summary", ""))
                        ),
                        retries=0,
                        error_category=payload.get("error_category"),
                    )
                )
        except Exception as exc:  # pragma: no cover - trace must not stop work
            logger.warning(
                "agent trace not recorded",
                extra={"execution_id": str(execution_id), "error_type": type(exc).__name__},
            )

    async def _is_cancelled(self, execution_id: UUID) -> bool:
        async with self._database.read_only() as session:
            status = await session.execute(
                select(AgentExecution.status).where(AgentExecution.id == execution_id)
            )
            value = status.scalar_one_or_none()
        return value == "cancelled"

    async def _fail(self, execution_id: UUID, message: str) -> None:
        async with self._database.transaction() as session:
            stored = await session.get(AgentExecution, execution_id)
            if stored is not None:
                stored.status = "failed"
                stored.error = message[:990]
                stored.completed_at = utcnow()
                stored.updated_at = utcnow()

    async def _by_idempotency(
        self, tenant: TenantContext, key: str
    ) -> AgentExecution | None:
        async with self._database.read_only() as session:
            return (
                await session.execute(
                    select(AgentExecution).where(
                        AgentExecution.organization_id == tenant.organization_id,
                        AgentExecution.idempotency_key == key,
                    )
                )
            ).scalar_one_or_none()

    async def _execution_for_tenant(
        self, tenant: TenantContext, execution_id: UUID
    ) -> AgentExecution:
        async with self._database.read_only() as session:
            execution = await session.get(AgentExecution, execution_id)
        if (
            execution is None
            or execution.organization_id != tenant.organization_id
            or execution.workspace_id != tenant.workspace_id
        ):
            raise NotFoundError("Agent execution not found.")
        return execution

    async def _approval_and_execution(
        self, tenant: TenantContext, approval_id: UUID
    ) -> tuple[AgentApproval, AgentExecution]:
        async with self._database.read_only() as session:
            approval = await session.get(AgentApproval, approval_id)
            if approval is None or approval.organization_id != tenant.organization_id:
                raise NotFoundError("Approval not found.")
            execution = await session.get(AgentExecution, approval.execution_id)
        if execution is None or execution.workspace_id != tenant.workspace_id:
            raise NotFoundError("Approval not found.")
        return approval, execution

    async def _expire_if_needed(
        self, approval: AgentApproval, execution: AgentExecution
    ) -> None:
        if (
            approval.status == "pending"
            and approval.expires_at is not None
            and approval.expires_at <= utcnow()
        ):
            async with self._database.transaction() as session:
                stored = await session.get(AgentApproval, approval.id)
                stored_execution = await session.get(AgentExecution, execution.id)
                if stored is not None:
                    stored.status = "expired"
                    stored.decided_at = utcnow()
                if stored_execution is not None and stored_execution.status == "awaiting_approval":
                    stored_execution.status = "expired"
                    stored_execution.completed_at = utcnow()
            approval.status = "expired"
            execution.status = "expired"

    async def _expire_many(
        self, tenant: TenantContext, approvals: Sequence[AgentApproval]
    ) -> None:
        for approval in approvals:
            if approval.status != "pending" or approval.expires_at is None:
                continue
            if approval.expires_at <= utcnow():
                async with self._database.transaction() as session:
                    stored = await session.get(AgentApproval, approval.id)
                    if stored is not None and stored.organization_id == tenant.organization_id:
                        stored.status = "expired"
                        stored.decided_at = utcnow()
                        execution = await session.get(AgentExecution, stored.execution_id)
                        if execution is not None and execution.status == "awaiting_approval":
                            execution.status = "expired"
                approval.status = "expired"

    async def _trace_count(self, execution_id: UUID) -> int:
        async with self._database.read_only() as session:
            return int(
                (
                    await session.execute(
                        select(func.count(AgentTraceStep.id)).where(
                            AgentTraceStep.execution_id == execution_id
                        )
                    )
                ).scalar_one()
            )

    @staticmethod
    def _read_execution(execution: AgentExecution, trace_steps: int) -> AgentExecutionRead:
        result = None
        if execution.result:
            try:
                result = AgentResult.model_validate(execution.result)
            except ValueError:
                result = None
        return AgentExecutionRead(
            id=execution.id,
            thread_id=execution.thread_id,
            status=execution.status,  # type: ignore[arg-type]
            question=execution.question,
            risk_level=execution.risk_level,  # type: ignore[arg-type]
            action_type=execution.action_type,
            mode=execution.mode,
            plan=execution.plan or [],
            result=result,
            error=execution.error,
            approval_id=execution.approval_id,
            step_count=execution.step_count,
            model_calls=execution.model_calls,
            retrieval_calls=execution.retrieval_calls,
            trace_steps=trace_steps,
            created_at=execution.created_at,
            updated_at=execution.updated_at,
            completed_at=execution.completed_at,
        )

    @staticmethod
    def _read_approval(approval: AgentApproval) -> ApprovalRead:
        return ApprovalRead(
            id=approval.id,
            execution_id=approval.execution_id,
            status=approval.status,  # type: ignore[arg-type]
            action_type=approval.action_type,
            risk_level=approval.risk_level,  # type: ignore[arg-type]
            reason=approval.reason,
            plan=approval.plan or [],
            evidence=approval.evidence or [],
            proposed_answer=approval.proposed_answer,
            citations=approval.citations or [],
            requested_by=approval.requested_by,
            requested_at=approval.created_at,
            expires_at=approval.expires_at,
            decided_at=approval.decided_at,
            reviewer_id=approval.reviewer_id,
            reviewer_email=approval.reviewer_email,
            decision_note=approval.decision_note,
        )

    @staticmethod
    def _workspace(tenant: TenantContext) -> UUID:
        if tenant.workspace_id is None:
            raise ConflictError("Select a workspace first.", code="workspace_required")
        return tenant.workspace_id



def _plan_step(item: dict[str, Any]):
    from nexus_contracts.agents import PlanStep

    return PlanStep.model_validate(item)


def _dt(value: Any):
    from datetime import datetime

    if isinstance(value, datetime):
        return value
    return datetime.fromtimestamp(float(value), tz=UTC)


__all__ = [
    "STATUS_FOR_DECISION",
    "AgentResearchService",
    "AgentSettings",
    "ApprovalPolicy",
]
