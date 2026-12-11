# Multi-agent enterprise research (Phase 5.2)

Phase 5.2 adds a bounded, auditable and resumable LangGraph workflow on top of
the Phase 5.1 grounded RAG engine and the Phase 4 hybrid retrieval stack. It does
not replace `/chat/*`; the agent workflow is a separate surface under
`/api/v1/agents` and `/api/v1/approvals`.

```text
Question
   │
   ▼
Supervisor / Planner ── simple ────────────────────────────────┐
   │ research                                                  │
   ▼                                                           │
Research (Phase 4 hybrid retrieval, one call per subtask)      │
   │                                                           │
   ├── simple ──────────────────────────────► Citation ◄───────┘
   │                                             │
   ▼                                             │
Analysis (claims, comparisons, conflicts) ──────►┤
                                                 ▼
                                         Verification / Critic
                                           │            │
                              insufficient │            │ PASS / REVIEW
                                  evidence │            ▼
                                           └──► Research   Synthesis
                                                          │
                                                          ▼
                                              review policy requires?
                                                    │          │
                                                    │ no       │ yes
                                                    ▼          ▼
                                                   END     Human approval
                                                              (interrupt)
```

## State schema

`agent_service/application/graph.py` defines `ResearchState` as a `TypedDict`.
LangGraph serialises it into the checkpoint on every node transition.

| Field | Purpose |
| --- | --- |
| `execution_id`, `user_id` | Correlation with the API execution row and audit trail. |
| `question`, `rewritten_question` | Original request and whitespace-normalised copy. |
| `mode`, `intent` | `simple` or `research`; classified intent. |
| `risk_level`, `action_type` | Drive the approval policy. |
| `plan` | `PlanStep` subtasks and retrieval queries built by the supervisor. |
| `evidence` | Source-grounded `EvidenceRead` items with document/version metadata. |
| `claims`, `citations`, `contradictions` | Extract-and-verify output. |
| `gaps` | Parts of the question that no retrieved evidence covers. |
| `verification` | `PASS`, `FAIL` or `NEEDS_REVIEW` plus issue codes. |
| `approval` | Reviewer decision when a human gate ran. |
| `iterations`, `retrieval_calls`, `model_calls`, `step` | Bounds and metrics. |
| `final_answer`, `status`, `error` | Outcome. |

Tenant and workspace are **not** read from graph input. Every node receives the
`TenantContext` that the API resolved from the access token; retrieval is scoped
by that context and agents have no database or tool access of their own.

## Agents

| Agent | Node | Deterministic behaviour | Optional model use |
| --- | --- | --- | --- |
| Supervisor / Planner | `supervisor` | Keyword/term classification, plan up to `max_subtasks`, risk level, action type. | None. |
| Research | `research` | One hybrid retrieval per subtask, parent expansion, deduplication, gap reporting. | None. |
| Analysis | `analysis` | Sentence-level claims, numeric conflict pairs across different documents. | None. |
| Citation | `citation` | Claim → evidence mapping; a claim that is not a literal substring of its evidence is unsupported. | None. |
| Verification / Critic | `verification` | PASS/FAIL/NEEDS_REVIEW from evidence, support, citations, gaps and conflicts. | None. |
| Synthesis | `synthesis` | Template answer from verified claims, conflicts and gaps. | Shared `LLMProvider` prose only; rejected if it cites unknown evidence or invents markers. |

All outputs are Pydantic contracts (`nexus_contracts/agents.py`), so malformed
agent output fails validation rather than reaching the caller.

## Routing rules

* `supervisor → research` always.
* `research → analysis` only for `mode == "research"`; simple questions go
  straight to `citation` (which applies the shared claim extraction).
* `analysis → citation → verification` for complex research.
* `verification → research` only when the evidence set is empty and
  `iterations < AGENT_MAX_ITERATIONS`; otherwise `synthesis`.
* `synthesis → approval`; the approval node is a no-op when the policy does not
  require review, and calls `interrupt()` when it does.
* The step wrapper enforces `AGENT_MAX_STEPS`, checks cancellation before every
  node and writes a trace row.

## Human approval lifecycle

```text
            ┌───────── cancel ─────────┐
            ▼                          │
pending ──► approved ──► graph resumes ──► completed
   │
   ├──► rejected ──► graph resumes ──► rejected
   ├──► revision_requested ──► graph resumes ──► needs_revision
   ├──► expired (expires_at passed)
   └──► cancelled
```

* A paused execution has status `awaiting_approval` and an `agent_approvals` row
  that stores the plan, evidence, proposed answer, citations and reason.
* `POST /approvals/{id}/approve|reject|revise` requires `approval:decide`, checks
  tenant and workspace, applies the optional role list from the workspace
  policy, then resumes the **same thread** with `Command(resume=...)`.
* The reviewer id, email, note and timestamp are persisted and audited
  (`agent.approval_decided`). A second decision on the same approval returns
  `409 approval_decided` (replay protection).
* An approval whose `expires_at` has passed becomes `expired`; the execution
  becomes `expired` and can no longer be resumed.
* The frontend has no approval UI in this phase; an approval button must call
  these endpoints, never change local state only.

## Checkpointing and execution control

* `AsyncSqliteSaver` (`langgraph-checkpoint-sqlite`) writes the graph state to
  `AGENT_CHECKPOINT_PATH` (default `./data/agent_checkpoints.sqlite`). The file
  is durable across process restarts, unlike an in-memory saver.
* `thread_id` is generated per execution and stored in `agent_executions`. It is
  never accepted from the request body.
* `idempotency_key` is unique per organization; a retry with the same key returns
  the existing execution instead of starting a second run.
* Controls: `AGENT_MAX_STEPS`, `AGENT_MAX_ITERATIONS`, `AGENT_MAX_SUBTASKS`,
  `AGENT_MAX_EVIDENCE`, `AGENT_EXECUTION_TIMEOUT_SECONDS`.
* Cancellation is checked before each node and is also applied to a pending
  approval row.

PostgreSQL is the application database, but the LangGraph checkpointer used here
is SQLite. A PostgreSQL-native checkpointer (`langgraph-checkpoint-postgres`) is
not installed or verified in this environment; see "Limitations".

## Failure handling

| Failure | Behaviour |
| --- | --- |
| Retrieval error | Subtask is recorded as an evidence gap; other subtasks continue. |
| LLM unavailable / timeout | Deterministic synthesis fallback; one model call is recorded. |
| Invalid model prose or unknown citation | Prose is rejected; deterministic answer is used. |
| Bad structured output | Pydantic validation raises; execution is marked `failed` with a safe error. |
| Graph step limit | `AgentLimitError`; execution `failed`. |
| Insufficient evidence | One bounded extra retrieval; then `needs_revision` with gaps. |
| Duplicate request | Idempotency lookup returns the first execution. |
| Approval timeout | Approval and execution become `expired`. |
| Unauthorized / replayed approval | `403` or `404` / `409`; no resume. |
| Partial failure | Completed nodes stay in the checkpoint and trace for replay. |

## APIs

| Method | Path | Permission |
| --- | --- | --- |
| POST | `/api/v1/agents/research` | `agent:run` |
| GET | `/api/v1/agents/executions` | `agent:read` |
| GET | `/api/v1/agents/executions/{id}` | `agent:read` |
| POST | `/api/v1/agents/executions/{id}/cancel` | `agent:run` |
| GET | `/api/v1/agents/executions/{id}/trace` | `agent:read` |
| GET | `/api/v1/agents/approval-policy` | `agent:read` |
| PUT | `/api/v1/agents/approval-policy` | `workspace:update` |
| GET | `/api/v1/approvals?status=pending` | `agent:read` |
| GET | `/api/v1/approvals/{id}` | `agent:read` |
| POST | `/api/v1/approvals/{id}/approve` | `approval:decide` |
| POST | `/api/v1/approvals/{id}/reject` | `approval:decide` |
| POST | `/api/v1/approvals/{id}/revise` | `approval:decide` |

### Example trace

```text
step node         agent       status duration_ms  input_summary           output_summary
1    supervisor   supervisor  ok     2.1          evidence=0 mode=?        evidence=0 mode=research
2    research     research    ok     41.8         evidence=0 mode=research evidence=3 mode=research
3    analysis     analysis    ok     1.4          evidence=3 mode=research evidence=3 claims=4
4    citation     citation    ok     0.6          evidence=3 mode=research claims=4 citations=4
5    verification verifier    ok     0.3          evidence=3 claims=4      evidence=3 contradictions=1
6    synthesis    synthesis   ok     0.9          evidence=3 claims=4      evidence=3 claims=4
```

Trace rows store summaries and evidence ids only: no full prompts, no document
text, no access tokens. `tokens_estimate` counts the stored summaries, not the
hidden prompt.

## Windows setup (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
$env:PYTHONPATH = "packages/common;packages/contracts;packages/security;packages/observability;packages/ai-core;services/api-gateway;services/identity-service;services/document-service;services/ingestion-service;services/embedding-service;services/retrieval-service;services/ai-orchestrator;services/generation-service;services/evaluation-service;services/audit-service;services/agent-service"
alembic upgrade head
python scripts/dev_api.py --port 8000
```

Without activating the venv, call `.\.venv\Scripts\python.exe -m pip ...` and
`.\.venv\Scripts\python.exe scripts\dev_api.py`. Use `;` as the `PYTHONPATH`
separator on Windows (not `:`).

```powershell
$env:AGENT_CHECKPOINT_PATH = ".\data\agent_checkpoints.sqlite"
$env:AGENT_MAX_STEPS = "12"
$env:AGENT_MAX_ITERATIONS = "2"
$env:AGENT_EXECUTION_TIMEOUT_SECONDS = "180"
$env:AGENT_APPROVAL_ENABLED = "true"
$env:AGENT_APPROVAL_RISK_LEVELS = "high"
```

## Limitations

* The checkpointer is SQLite, not PostgreSQL. It is durable on one host; a
  multi-instance deployment needs a shared checkpointer before horizontal scale.
* The offline extractive provider cannot produce fluent prose; deterministic
  synthesis is used and verified end to end. Real Ollama prose was not executed
  in this environment.
* Conflict detection is numeric/definitional and conservative; it is not a
  general natural-language contradiction model.
* Approval expiry is evaluated lazily on read/decision, not by a background job.
* Approval policy is stored per workspace, with environment defaults as the
  fallback; an organization-wide policy row is not implemented.
* No frontend approval screen, email/Slack delivery or autonomous tool use is in
  scope for this phase.
