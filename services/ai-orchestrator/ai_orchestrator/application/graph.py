"""Agent orchestration.

The foundation ships a **sequential** orchestrator that is always available.
LangGraph is an optional dependency: when it is installed, the same four nodes
are compiled into a ``StateGraph`` so agent workflows can grow (tool use,
multi-step retrieval, self-critique) without changing the API.

Status is reported by ``/health`` (field ``orchestrator``) so nobody has to
guess which runtime is active.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from nexus_ai_core.exceptions import ProviderUnavailableError
from nexus_contracts.retrieval import RetrievedChunk

LANGGRAPH_AVAILABLE = importlib.util.find_spec("langgraph") is not None
ORCHESTRATOR_MODE = "langgraph" if LANGGRAPH_AVAILABLE else "sequential"


@dataclass
class RagState:
    """Mutable state passed between orchestration nodes."""

    question: str
    rewritten_question: str = ""
    chunks: list[RetrievedChunk] = field(default_factory=list)
    answer: str = ""
    citations: list[dict[str, Any]] = field(default_factory=list)
    trace: list[str] = field(default_factory=list)


class OrchestratorGraph(Protocol):
    mode: str

    async def run(self, question: str) -> RagState: ...


class SequentialOrchestrator:
    """Explicit, readable pipeline: rewrite → retrieve → assemble → generate."""

    mode = "sequential"

    def __init__(
        self,
        *,
        rewrite: Callable[[str], Awaitable[str]],
        retrieve: Callable[[str], Awaitable[list[RetrievedChunk]]],
        generate: Callable[[RagState], Awaitable[RagState]],
    ) -> None:
        self._rewrite = rewrite
        self._retrieve = retrieve
        self._generate = generate

    async def run(self, question: str) -> RagState:
        state = RagState(question=question)
        state.rewritten_question = await self._rewrite(question)
        state.trace.append("rewrite")
        state.chunks = await self._retrieve(state.rewritten_question)
        state.trace.append("retrieve")
        state = await self._generate(state)
        state.trace.append("generate")
        return state


class LangGraphOrchestrator:
    """Compiles the same nodes into a LangGraph ``StateGraph``."""

    mode = "langgraph"

    def __init__(
        self,
        *,
        rewrite: Callable[[str], Awaitable[str]],
        retrieve: Callable[[str], Awaitable[list[RetrievedChunk]]],
        generate: Callable[[RagState], Awaitable[RagState]],
    ) -> None:
        from langgraph.graph import END, StateGraph  # optional dependency

        graph: StateGraph = StateGraph(RagState)

        async def rewrite_node(state: RagState) -> RagState:
            state.rewritten_question = await rewrite(state.question)
            state.trace.append("rewrite")
            return state

        async def retrieve_node(state: RagState) -> RagState:
            state.chunks = await retrieve(state.rewritten_question)
            state.trace.append("retrieve")
            return state

        async def generate_node(state: RagState) -> RagState:
            updated = await generate(state)
            updated.trace.append("generate")
            return updated

        graph.add_node("rewrite", rewrite_node)
        graph.add_node("retrieve", retrieve_node)
        graph.add_node("generate", generate_node)
        graph.set_entry_point("rewrite")
        graph.add_edge("rewrite", "retrieve")
        graph.add_edge("retrieve", "generate")
        graph.add_edge("generate", END)
        self._compiled = graph.compile()

    async def run(self, question: str) -> RagState:
        result = await self._compiled.ainvoke(RagState(question=question))
        return result if isinstance(result, RagState) else RagState(**result)


def build_orchestrator(
    *,
    rewrite: Callable[[str], Awaitable[str]],
    retrieve: Callable[[str], Awaitable[list[RetrievedChunk]]],
    generate: Callable[[RagState], Awaitable[RagState]],
    prefer_langgraph: bool = False,
) -> OrchestratorGraph:
    """Return a LangGraph orchestrator when requested and installed."""
    if prefer_langgraph:
        if not LANGGRAPH_AVAILABLE:
            raise ProviderUnavailableError(
                "LangGraph orchestration was requested but the package is not installed.",
                details={"install": "pip install langgraph", "fallback": "sequential"},
            )
        return LangGraphOrchestrator(rewrite=rewrite, retrieve=retrieve, generate=generate)
    return SequentialOrchestrator(rewrite=rewrite, retrieve=retrieve, generate=generate)


def orchestrator_status() -> dict[str, Any]:
    return {
        "mode": ORCHESTRATOR_MODE,
        "langgraph_installed": LANGGRAPH_AVAILABLE,
        "langgraph_requested": False,
    }


__all__ = [
    "LANGGRAPH_AVAILABLE",
    "ORCHESTRATOR_MODE",
    "LangGraphOrchestrator",
    "OrchestratorGraph",
    "RagState",
    "SequentialOrchestrator",
    "build_orchestrator",
    "orchestrator_status",
]
