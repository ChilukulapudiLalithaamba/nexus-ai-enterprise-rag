# Phase 5 — Grounded RAG, agentic research and human approval

## Objective

Answer questions with evidence, then support multi-step research that pauses for
a human before releasing risky results.

## Problem being solved

Single-shot RAG cannot compare documents or verify its own claims. Automation is
also unsafe without a review gate.

## Features implemented

* Grounded answer path with evidence objects and verbatim citations.
* Citation verification and re-verification of stored answers.
* Explicit abstention.
* Conversation history, rename, delete and message feedback.
* Streaming answers (SSE).
* Bounded agent graph: supervisor, plan, research, analysis, citation
  verification, critic, synthesis.
* Approval policies, approval queue, approve, reject and revise.
* Execution traces and step records.
* Prompt-injection handling: document text is data, not instructions.

## Architecture and components

`ai_orchestrator` builds context, prompts, citations and verification.
`generation_service` owns answers and conversations. `agent_service` owns the
graph, executions, steps and approvals. The provider registry in
`nexus_ai_core` supplies extractive, Ollama or OpenAI-compatible models.

## Backend implementation

The answer path retrieves, assembles evidence, calls the provider, parses and
validates citation markers and returns a status with warnings. The agent service
runs nodes with bounds and persists each step; when policy requires review it
returns `awaiting_approval` and does not release the answer.

## Frontend implementation

Chat with citation panel and feedback; research page with executions and trace;
approval center with evidence and decisions.

## Database models and migrations

`0007_rag_conversations.py` adds citations and conversation data;
`0008_agents_and_approvals.py` adds executions, steps, approvals and policies;
`0009` adds feedback.

## APIs involved

`/chat/*`, `/agents/*`, `/approvals/*`, `/feedback`.

## Security and permissions

`chat:execute`, `chat:read`, `agent:run`, `agent:read`, `approval:decide`.
Approval ownership and tenant scope are checked before a decision is accepted.

## Dependencies

httpx for providers; LangGraph is optional.

## User-facing functionality

Ask questions, read citations, rate answers, run research, review approvals.

## Input and output

Input: question, top_k, strategy, conversation id; research question; approval
decision and note. Output: answer with citations and status; execution with plan,
result and trace; approval record.

## How the feature connects to later phases

Evaluation measures this path; observability records it.

## How to run or test it

`python -m pytest tests/unit/test_rag_context_and_citations.py tests/integration/test_rag_engine.py tests/integration/test_agents_api.py tests/unit/test_agents_graph.py -q`

## Verification status

Verified with the extractive provider: grounded answer with citation, abstention,
approval pause, approval decision, completion and 5-step trace. A real LLM and
LangGraph runtime were not run.

## Known limitations

Real model quality and latency are unverified. The cross-encoder reranker and OCR
remain optional.

## Related

* [RAG architecture](../architecture/rag-architecture.md)
* [Agent architecture](../architecture/agent-architecture.md)
* [Approval workflow](../workflows/approval-workflow.md)
* [Phase 6](phase-6-enterprise-frontend.md)
