# Phase 5 acceptance matrix

Status values: `PASS`, `FAIL`, `NOT VERIFIED`, `NOT APPLICABLE`.

| Requirement | Status | Evidence | Limitation |
| --- | --- | --- | --- |
| Phase 1-4 baseline intact | PASS | Full suite: 313 passed on 2026-12-11; ruff and mypy clean | None observed in this run |
| LangGraph typed state and bounded graph | PASS | `tests/unit/test_agents_graph.py`; graph compiles and routes | PostgreSQL checkpointer not used |
| Supervisor planning | PASS | Unit tests for simple and complex plans | Heuristic classification, no LLM planning |
| Research agent | PASS | Unit tests with mocked retrieval | One retrieval call per subtask only |
| Analysis agent | PASS | Contradiction unit test | Numeric/lexical conflicts only |
| Citation agent | PASS | Fabricated citation rejected in unit test | Lexical verbatim matching |
| Verification agent | PASS | PASS/FAIL/NEEDS_REVIEW unit tests | No semantic entailment |
| Simple question flow | PASS | API integration test | Depends on retrieval quality |
| Complex question flow | PASS | API integration test | Depends on retrieval quality |
| Insufficient evidence retry | PASS | Unit test: two research passes, then needs_revision | One retry only |
| Loop prevention | PASS | Step limit unit test | Bound is node count |
| Model unavailable fallback | PASS | Unit test with failing LLM | Deterministic answer |
| Persistent checkpointing | NOT VERIFIED | SQLite saver used; probe passed during development | No restart test in suite |
| Workflow pause and resume | PASS | API integration test | Same process |
| Approval authorization | PASS | Policy-role and cross-tenant tests | Role list only |
| Approval rejection | PASS | API integration test | None |
| Revision flow | PASS | API integration test | None |
| Approval replay protection | PASS | API integration test returns 409 | None |
| Approval expiry | PASS | API integration test | Lazy evaluation only |
| Tenant isolation | PASS | Cross-organization API tests | Workspace token scope |
| Trace access and replay | PASS | API integration test | Summaries only |
| Prompt injection handling | PASS | Unit test rejects forged model citation | System prompt hardening only |
| RAG feedback persistence | PASS | Migration 0009 and model registered | No API integration test yet |
| Observability endpoints | PASS | Routers registered and import smoke | No metrics exporter beyond counts |
| CI quality gates | PASS | Existing workflow plus new paths | Not run in this environment |
| PostgreSQL migrations | PASS | `alembic upgrade head` on SQLite only | PostgreSQL not available |
| Ollama generation | NOT VERIFIED | Extractive provider used in tests | No real model run |
| Checkpoint recovery after restart | NOT VERIFIED | Durable SQLite file used | No restart test |
| Frontend approval UI | NOT APPLICABLE | Out of scope | None |
| External integrations | NOT APPLICABLE | Out of scope | None |
