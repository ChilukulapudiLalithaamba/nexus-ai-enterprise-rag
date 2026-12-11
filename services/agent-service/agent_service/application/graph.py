"""LangGraph state machine for bounded enterprise research.

The graph is explicit and typed. It never runs every agent for every question:

simple question:      supervisor → research → citation → verification → synthesis → [approval]
complex question:     supervisor → research → analysis → citation → verification → synthesis → [approval]
insufficient evidence: verification → research (bounded retry) → … → synthesis
approval needed:      synthesis → approval (LangGraph interrupt) → END

Every node is wrapped with limit, cancellation and trace handling. The graph
itself has no database or HTTP access; it calls the injected agents only.
"""

from __future__ import annotations

import inspect
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, TypedDict

from agent_service.application.agents import (
    AnalysisAgent,
    CitationAgent,
    ResearchAgent,
    SupervisorAgent,
    SynthesisAgent,
    VerifierAgent,
)
from langgraph.graph import END, StateGraph
from langgraph.types import interrupt
from nexus_contracts.agents import ClaimRead, ContradictionRead, PlanStep
from nexus_contracts.chat import Citation, EvidenceRead
from nexus_security.tenant import TenantContext

TraceHook = Callable[[dict[str, Any]], Awaitable[None] | None]
CancelCheck = Callable[[], Awaitable[bool]]
ReviewPolicy = Callable[[str, str], bool]


class AgentLimitError(RuntimeError):
    """Raised when a graph bound is exceeded."""


class AgentCancelledError(RuntimeError):
    """Raised when the caller cancelled the execution."""


class ResearchState(TypedDict, total=False):
    execution_id: str
    user_id: str
    question: str
    rewritten_question: str
    mode: str
    intent: str
    risk_level: str
    action_type: str
    review_required: bool
    plan: list[dict[str, Any]]
    evidence: list[dict[str, Any]]
    claims: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    contradictions: list[dict[str, Any]]
    gaps: list[str]
    verification: dict[str, Any]
    approval: dict[str, Any]
    iterations: int
    retrieval_calls: int
    model_calls: int
    step: int
    final_answer: str
    status: str
    error: dict[str, Any] | None


@dataclass(frozen=True)
class GraphLimits:
    max_steps: int = 12
    max_iterations: int = 2
    max_model_calls: int = 4
    max_trace_steps: int = 30


def _evidence(values: list[dict[str, Any]]) -> list[EvidenceRead]:
    return [EvidenceRead.model_validate(value) for value in values]


def _claims(values: list[dict[str, Any]]) -> list[ClaimRead]:
    return [ClaimRead.model_validate(value) for value in values]


def _contradictions(values: list[dict[str, Any]]) -> list[ContradictionRead]:
    return [ContradictionRead.model_validate(value) for value in values]


def _citations(values: list[dict[str, Any]]) -> list[Citation]:
    return [Citation.model_validate(value) for value in values]


def _output_summary(state: ResearchState, updates: dict[str, Any]) -> str:
    if not updates:
        return ""
    combined: dict[str, Any] = dict(state)
    combined.update(updates)
    return _summarize(combined)  # type: ignore[arg-type]


def _summarize(state: ResearchState) -> str:
    return (
        f"evidence={len(state.get('evidence', []))} "
        f"claims={len(state.get('claims', []))} "
        f"contradictions={len(state.get('contradictions', []))} "
        f"mode={state.get('mode', '?')}"
    )


class AgentGraph:
    """Builds and runs the compiled LangGraph workflow."""

    def __init__(
        self,
        *,
        retrieval: Any,
        llm: Any,
        limits: GraphLimits | None = None,
        max_subtasks: int = 4,
        max_evidence: int = 8,
        trace: TraceHook | None = None,
        is_cancelled: CancelCheck | None = None,
        review_policy: ReviewPolicy | None = None,
    ) -> None:
        self._limits = limits or GraphLimits()
        self._trace = trace
        self._is_cancelled = is_cancelled
        self._review_policy = review_policy or (lambda risk, action: False)
        self._supervisor = SupervisorAgent(max_subtasks=max_subtasks)
        self._research = ResearchAgent(retrieval, max_evidence=max_evidence)
        self._analysis = AnalysisAgent()
        self._citation = CitationAgent()
        self._verifier = VerifierAgent()
        self._synthesis = SynthesisAgent(llm)
        self._tenant: TenantContext | None = None
        self._top_k = 6
        self._strategy = "hybrid"

    # ------------------------------------------------------------------ graph
    def compile(self, checkpointer: Any):
        graph: StateGraph = StateGraph(ResearchState)
        graph.add_node("supervisor", self._node("supervisor", "supervisor", self._supervise))
        graph.add_node("research", self._node("research", "research", self._research_node))
        graph.add_node("analysis", self._node("analysis", "analysis", self._analysis_node))
        graph.add_node("citation", self._node("citation", "citation", self._citation_node))
        graph.add_node("verification", self._node("verification", "verifier", self._verify_node))
        graph.add_node("synthesis", self._node("synthesis", "synthesis", self._synthesize_node))
        graph.add_node("approval", self._approval_node)

        graph.set_entry_point("supervisor")
        graph.add_edge("supervisor", "research")
        graph.add_conditional_edges(
            "research",
            lambda state: "analysis" if state.get("mode") == "research" else "citation",
            {"analysis": "analysis", "citation": "citation"},
        )
        graph.add_edge("analysis", "citation")
        graph.add_edge("citation", "verification")
        graph.add_conditional_edges(
            "verification",
            self._after_verification,
            {"research": "research", "synthesis": "synthesis"},
        )
        graph.add_edge("synthesis", "approval")
        graph.add_edge("approval", END)
        return graph.compile(checkpointer=checkpointer)

    def _node(self, name: str, agent: str, fn: Callable[[ResearchState], Awaitable[dict]]) -> Any:
        async def wrapped(state: ResearchState) -> dict:
            step = int(state.get("step", 0)) + 1
            if step > self._limits.max_steps:
                raise AgentLimitError(f"graph step limit reached ({self._limits.max_steps})")
            if self._is_cancelled is not None and await self._is_cancelled():
                raise AgentCancelledError("execution cancelled")
            started_at = time.time()
            outcome = "ok"
            error_category: str | None = None
            updates: dict[str, Any] = {}
            try:
                updates = await fn(state)
            except (AgentLimitError, AgentCancelledError):
                outcome = "cancelled"
                raise
            except Exception as exc:
                outcome = "error"
                error_category = type(exc).__name__
                raise
            finally:
                if self._trace is not None and step <= self._limits.max_trace_steps:
                    emitted = self._trace(
                        {
                            "step": step,
                            "node": name,
                            "agent": agent,
                            "status": outcome,
                            "started_at": started_at,
                            "duration_ms": round((time.time() - started_at) * 1000, 2),
                            "input_summary": _summarize(state)[:480],
                            "output_summary": _output_summary(state, updates),
                            "retrieval_refs": [
                                item.get("evidence_id", "")
                                for item in updates.get("evidence", []) or []
                            ][:12],
                            "error_category": error_category,
                        }
                    )
                    if inspect.isawaitable(emitted):
                        await emitted
            updates["step"] = step
            return updates

        return wrapped

    # ------------------------------------------------------------------ nodes
    async def _supervise(self, state: ResearchState) -> dict:
        decision = self._supervisor.plan(state["question"])
        review_required = self._review_policy(decision.risk_level, decision.action_type)
        return {
            "rewritten_question": " ".join(state["question"].split()),
            "mode": decision.mode,
            "intent": decision.intent,
            "risk_level": decision.risk_level,
            "action_type": decision.action_type,
            "review_required": review_required,
            "plan": [step.model_dump() for step in decision.plan],
            "status": "running",
        }

    async def _research_node(self, state: ResearchState) -> dict:
        plan = [PlanStep.model_validate(item) for item in state.get("plan", [])]
        if not plan:
            plan = [PlanStep(step=1, subtask=state["question"], query=state["question"])]
        result = await self._research.research(
            self._tenant, plan, top_k=self._top_k, strategy=self._strategy
        )
        existing = _evidence(state.get("evidence", []))
        known = {str(item.chunk_id) for item in existing}
        merged = list(existing)
        for item in result.evidence:
            if str(item.chunk_id) in known:
                continue
            known.add(str(item.chunk_id))
            if len(merged) >= self._research.max_evidence:
                break
            merged.append(
                item.model_copy(update={"evidence_id": f"E{len(merged) + 1}"})
            )
        gaps = list(dict.fromkeys([*state.get("gaps", []), *result.gaps]))
        return {
            "evidence": [item.model_dump(mode="json") for item in merged],
            "gaps": gaps,
            "iterations": int(state.get("iterations", 0)) + 1,
            "retrieval_calls": int(state.get("retrieval_calls", 0)) + result.retrieval_calls,
        }

    async def _analysis_node(self, state: ResearchState) -> dict:
        result = self._analysis.analyze(
            state["question"],
            _evidence(state.get("evidence", [])),
            state.get("gaps", []),
        )
        return {
            "claims": [claim.model_dump(mode="json") for claim in result.claims],
            "contradictions": [
                item.model_dump(mode="json") for item in result.contradictions
            ],
            "gaps": result.gaps,
        }

    async def _citation_node(self, state: ResearchState) -> dict:
        claims = _claims(state.get("claims", []))
        evidence = _evidence(state.get("evidence", []))
        if not claims and evidence:
            # Simple questions skip the analysis node; the citation node still
            # needs real claims, so it applies the same evidence extraction.
            fallback = self._analysis.analyze(
                state["question"], evidence, state.get("gaps", [])
            )
            claims = fallback.claims[:3]
        mapped, citations, issues = self._citation.map_claims(claims, evidence)
        return {
            "claims": [claim.model_dump(mode="json") for claim in mapped],
            "citations": [citation.model_dump(mode="json") for citation in citations],
            "gaps": list(dict.fromkeys([*state.get("gaps", []), *issues])),
        }

    async def _verify_node(self, state: ResearchState) -> dict:
        result = self._verifier.verify(
            claims=_claims(state.get("claims", [])),
            citations=_citations(state.get("citations", [])),
            evidence=_evidence(state.get("evidence", [])),
            contradictions=_contradictions(state.get("contradictions", [])),
            gaps=state.get("gaps", []),
        )
        return {
            "verification": {
                "status": result.status,
                "issues": result.issues,
                "needs_more_evidence": result.needs_more_evidence,
            }
        }

    def _after_verification(self, state: ResearchState) -> str:
        verification = state.get("verification", {})
        if (
            verification.get("needs_more_evidence")
            and int(state.get("iterations", 0)) < self._limits.max_iterations
        ):
            return "research"
        return "synthesis"

    async def _synthesize_node(self, state: ResearchState) -> dict:
        claims = _claims(state.get("claims", []))
        contradictions = _contradictions(state.get("contradictions", []))
        answer, model_calls = await self._synthesis.synthesize(
            question=state["question"],
            claims=claims,
            contradictions=contradictions,
            gaps=state.get("gaps", []),
            evidence=_evidence(state.get("evidence", [])),
            use_model=int(state.get("model_calls", 0)) < self._limits.max_model_calls,
        )
        verification = state.get("verification", {})
        status = "completed"
        if verification.get("status") == "FAIL":
            status = "needs_revision"
        if state.get("review_required"):
            status = "awaiting_approval"
        return {
            "final_answer": answer,
            "status": status,
            "model_calls": int(state.get("model_calls", 0)) + model_calls,
        }

    async def _approval_node(self, state: ResearchState) -> dict:
        if not state.get("review_required"):
            return {}
        payload = {
            "reason": (
                "This answer touches a policy decision or a document conflict and the "
                "workspace policy requires a human decision."
            ),
            "risk_level": state.get("risk_level", "medium"),
            "action_type": state.get("action_type", "research_answer"),
            "plan": state.get("plan", []),
            "evidence": state.get("evidence", []),
            "proposed_answer": state.get("final_answer", ""),
            "citations": state.get("citations", []),
            "contradictions": state.get("contradictions", []),
        }
        decision = interrupt(payload)
        if not isinstance(decision, dict):
            decision = {"decision": "rejected", "note": "invalid decision"}
        choice = str(decision.get("decision", "rejected"))
        note = str(decision.get("note") or "")
        if choice == "approved":
            return {"approval": decision, "status": "completed"}
        if choice == "revise":
            return {
                "approval": decision,
                "status": "needs_revision",
                "final_answer": (
                    state.get("final_answer", "")
                    + "\n\nReviewer requested changes"
                    + (f": {note}" if note else ".")
                ),
            }
        return {
            "approval": decision,
            "status": "rejected",
            "final_answer": (
                "A reviewer rejected this answer"
                + (f": {note}" if note else ".")
            ),
        }

    # ---------------------------------------------------------------- helpers
    def configure_context(
        self, tenant: TenantContext, *, top_k: int = 6, strategy: str = "hybrid"
    ) -> None:
        self._tenant = tenant
        self._top_k = top_k
        self._strategy = strategy


__all__ = [
    "AgentCancelledError",
    "AgentGraph",
    "AgentLimitError",
    "GraphLimits",
    "ResearchState",
]
