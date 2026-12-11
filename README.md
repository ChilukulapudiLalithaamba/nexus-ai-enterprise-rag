# NEXUS AI — Enterprise Knowledge Intelligence Platform

NEXUS AI turns a company's documents into answers people can check. You upload
files into a workspace, the platform extracts, chunks, embeds and indexes them,
and then answers questions **only** from that workspace's content — with a quote
for every claim. If the documents do not cover the question, it says so instead
of guessing.

It exists because most "chat with your documents" demos stop at a demo. This
repository is the engineering foundation: authentication, multi-tenancy, document
lifecycle, hybrid retrieval, citation validation, evaluation, audit, migrations,
tests, CI and a real dashboard. It runs on a CPU-only laptop with no paid API and
no model download.

## Features

| Area | What works today |
| --- | --- |
| Identity | Register, login, Argon2id passwords, JWT access tokens (15 min), rotating refresh tokens (7 days) with reuse detection, account lockout |
| Multi-tenancy | Organizations → workspaces → memberships, RBAC (`super_admin`, `org_admin`, `workspace_admin`, `member`, `viewer`), per-request tenant context |
| Documents | Upload PDF/DOCX/TXT/MD/CSV/HTML, signature and size validation, SHA-256 dedupe, versioning, soft delete, re-index |
| Ingestion | Extract → chunk → embed → index, job states, retries, idempotent jobs |
| Retrieval | Dense (pgvector) + lexical BM25 (PostgreSQL FTS or SQLite fallback), weighted RRF, reranking, multi-query, parent expansion, metadata and tenant filters |
| Answers | Grounded RAG with evidence objects, verified citations, strict "answer only from sources" prompt, explicit refusal when evidence is weak, SSE streaming |
| Conversations | Owner-scoped conversations with rename, delete, message history, expiry and re-verification of stored citations |
| Evaluation | Dataset-driven runs with Precision@K, Recall@K, MRR, nDCG@K, Hit Rate@K, MAP@K and a five-strategy comparison |
| Quality | Per-search quality events (no query text), empty-result and latency summaries, three-class feedback, anonymized export |
| Observability | Database-backed traces, spans, metrics, errors, alerts, tenant-scoped queries, admin retention cleanup |
| Audit | Append-only events bound to the caller's transaction |
| Operations | Health, readiness, metrics, structured logs with redaction, request and correlation IDs |
| Dashboard | Next.js 15 app: login, register, dashboard, library, documents, chat, team, settings, system health, light and dark themes |

## Architecture

```mermaid
flowchart LR
    UI["Next.js dashboard"] -->|JSON / Bearer token| GW["API gateway<br/>auth · limits · envelopes"]
    GW --> ID["Identity"]
    GW --> DOC["Documents"]
    GW --> ING["Ingestion"]
    GW --> RET["Retrieval"]
    GW --> GEN["Generation"]
    GW --> EVA["Evaluation"]
    GW --> AUD["Audit"]
    GEN --> ORC["AI orchestrator<br/>context · prompts · citations"]
    ORC --> RET
    ING --> AIC["ai-core<br/>LLM + embedding ports"]
    GEN --> AIC
    RET --> AIC
    ID & DOC & ING & AUD & EVA --> DB[("PostgreSQL + pgvector<br/>SQLite for development")]
    DOC & ING --> FS[["Local file storage"]]
    AIC -.->|optional| OLL["Ollama / OpenAI-compatible"]
```

One FastAPI process composes nine bounded contexts (a modular monolith), so the
laptop deployment stays simple while the boundaries stay explicit. Read
[docs/architecture/system-architecture.md](docs/architecture/system-architecture.md)
for the request path and the dependency rule.

## Technology stack

* **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic.
* **Data:** PostgreSQL 16 + pgvector + full-text search in production; SQLite for
  local development and tests.
* **AI:** provider ports for extractive (default, offline), Ollama and
  OpenAI-compatible APIs; hashing embeddings by default, Ollama or
  sentence-transformers when installed.
* **Documents:** PyMuPDF, python-docx, pandas, BeautifulSoup; optional Tesseract OCR.
* **Frontend:** Next.js 16, React 19, TypeScript, Tailwind CSS 4.
* **Quality:** pytest, ruff, mypy, bandit, pip-audit, eslint, tsc, vitest, GitHub Actions.

## Project structure

```
apps/frontend            Next.js dashboard
services/api-gateway     FastAPI app, routers, middleware, DI container
services/identity-service
services/document-service
services/ingestion-service
services/retrieval-service
services/ai-orchestrator
services/generation-service
services/evaluation-service
services/audit-service
packages/common          shared kernel: errors, responses, DB session, time, ids
packages/contracts       API schemas (Pydantic v2)
packages/security        passwords, JWT, permissions, tenant context
packages/observability   logging, redaction, correlation, metrics, tracing
packages/ai-core         LLM and embedding provider ports and adapters
infrastructure/database  Alembic migrations
benchmarks/datasets      evaluation dataset and seed documents
benchmarks/reports       measured benchmark reports (JSON + Markdown)
docs/                    architecture, ADRs, API, security, testing, roadmap
scripts/                 dev_api.py, seed_demo.py, benchmark_retrieval.py
scripts/                 dev_api.py, seed_demo.py
tests/                   unit, integration and security-boundary tests
```

## Prerequisites

* Python 3.12
* Node.js 20.9+ or 22 LTS
* Optional: PostgreSQL 16 with pgvector, Ollama, Docker

## Installation

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Set `SECRET_KEY` in `.env` to a random value of 32+ characters:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

The full Windows walkthrough, including PostgreSQL and troubleshooting, is in
[docs/setup-windows.md](docs/setup-windows.md).

## Local startup

```powershell
# terminal 1 — API on http://127.0.0.1:8000
python scripts\dev_api.py

# terminal 2 — dashboard on http://localhost:3000
cd apps\frontend
npm install
npm run dev
```

Optional demo data (three indexed documents):

```powershell
python scripts\seed_demo.py
# demo@nexuslabs.io / NexusPlatform42
```

Interactive API documentation: <http://127.0.0.1:8000/docs> (OpenAPI JSON at
`/openapi.json`). An endpoint overview is in [docs/api/README.md](docs/api/README.md).

Database commands:

```powershell
python -m alembic upgrade head
python -m alembic check
python -m alembic downgrade -1
```

## Testing

```powershell
python -m pytest -q                  # 110 tests, ~22 s, SQLite
python -m ruff check packages services tests scripts
python -m mypy packages services
python -m bandit -q -r packages services -ll
python -m pip_audit -r requirements.txt

cd apps\frontend
npm run lint; npm run typecheck; npm test; npm run build
```

Details, fixtures and gaps are in [docs/testing.md](docs/testing.md).

## Security design

Short version: Argon2id passwords, HS256 JWTs with a fixed algorithm allowlist,
single-use refresh tokens stored as hashes, membership reloaded from the database
on every request, tenant filters on every query, validated uploads with traversal
protection, citation validation and prompt-injection defenses, redacted logs and a
generic 500 envelope. Production refuses to start with the development secret.

Read [docs/security.md](docs/security.md) for the threat model, the permission
matrix and the known gaps. Security-relevant decisions are recorded in
[docs/adr/](docs/adr/) and the requirements in
[docs/architecture/authentication.md](docs/architecture/authentication.md).

## Phase 7 documentation

- [Final system audit](docs/phase-7/final-system-audit.md)
- [Security review](docs/phase-7/security-review.md)
- [Performance benchmark](docs/phase-7/performance-benchmark.md)
- [Frontend manual QA](docs/phase-7/frontend-manual-qa.md)
- [Acceptance matrix](docs/phase-7/phase-7-acceptance.md)

## Implementation status

| Capability | Status |
| --- | --- |
| Authentication, RBAC, tenant isolation | Implemented, tested |
| Document upload, validation, dedupe, delete | Implemented, tested |
| Ingestion pipeline and job lifecycle | Implemented, tested |
| Hybrid retrieval, RRF, BM25, reranking, parent and temporal retrieval | Implemented, tested |
| Grounded RAG, evidence, citation verification, streaming | Implemented, tested with the extractive provider |
| Ollama provider, retries, timeouts, model discovery | Implemented; mocked HTTP tests only, no real model call here |
| Evaluation harness, metrics and strategy comparison | Implemented, tested; small 3-document dataset |
| Quality events, feedback and anonymized export | Implemented, tested |
| Audit trail | Implemented, tested |
| Health, readiness, metrics, logs | Implemented, tested |
| Alembic migration | Implemented; upgrade, downgrade and `check` verified (10 migrations) |
| Next.js dashboard (9 pages) | Implemented; lint, types, tests and build pass; checked in a browser |
| PostgreSQL + pgvector path | Code complete, not executed here (no PostgreSQL in the audit environment) |
| Ollama / sentence-transformers / LangGraph / OCR | Optional adapters, not installed by default |
| Docker Compose, image builds | Prepared, never executed |
| SSO, MFA, email delivery, billing | Not implemented |

Screenshots from a verified local run: [dashboard](docs/screenshots/dashboard.png),
[chat with citations](docs/screenshots/chat.png), [system health](docs/screenshots/health.png).

## Configuration

All settings are environment variables, documented in `.env.example`. The ones
that matter most:

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/nexus.db` | Database connection |
| `SECRET_KEY` | dev placeholder | JWT signing key, 32+ chars, required in production |
| `STORAGE_PATH` | `./data/documents` | Uploaded file root |
| `LLM_PROVIDER` | `extractive` | `extractive`, `ollama`, `openai_compatible` |
| `EMBEDDING_PROVIDER` | `hashing` | `hashing`, `ollama`, `sentence_transformers` |
| `EMBEDDING_DIMENSIONS` | `384` | Fixed by the v1 migration |
| `CORS_ORIGINS` | `http://localhost:3000,...` | Browser origins |
| `AUTO_CREATE_TABLES` | `true` | Development convenience; `false` in production |
| `NEXT_PUBLIC_API_URL` | `http://127.0.0.1:8000/api/v1` | Frontend → API, or `/api/v1` to use the Next.js proxy |
| `API_PROXY_TARGET` | `http://127.0.0.1:8000` | Server-side proxy target |

## Honest limitations

* The default answer model is **extractive**: it selects verbatim sentences, so it
  cannot paraphrase and may include a weakly related sentence.
* Default embeddings are **lexical feature hashing**, not neural. Semantic recall
  needs Ollama or sentence-transformers plus a re-index.
* SQLite retrieval uses Python scoring, not pgvector ANN; PostgreSQL is the
  production path and was not exercised in this environment.
* Rate limiting and the ingestion runner are in-process: one API replica only.
* No email delivery, SSO, MFA, OCR by default, or object storage adapter.
* The evaluation dataset has three documents; its metrics show the pipeline works,
  not that answer quality is good. On this dataset lexical, hybrid and multi-query
  tie, so the benchmark does not show that hybrid search is better.
* The cross-encoder reranker is optional and was not installed for the recorded
  benchmark; its row reports `reranked_results: false`.
* Quality events add one database write per search. Measure this on your hardware
  before enabling it at high request rates.
* A real Ollama generation was not run in the audit environment. The provider is
  tested with mocked HTTP responses; token counts are estimated when the server
  does not return them.
* Citation verification uses lexical verbatim matching, not semantic entailment.
  A paraphrase in a quote fails verification by design.
* Development toolchain advisories (vitest/vite) require a major version bump.

## Phase 2 additions

* Organization, workspace and invitation management APIs.
* Strict tenant isolation checks backed by membership validation.
* Password reset flow with hashed, single-use, expiring tokens.
* Logout-all and session revocation.
* Rate limiting and security headers (in-process limiter for development).
* Integration tests for organization, workspace, invitation and cross-tenant access.

## Phase 5 grounded RAG

Ask questions and get cited answers, or an explicit "not enough evidence".

```powershell
# Optional: real local generation (CPU)
ollama pull llama3.2:3b
$env:LLM_PROVIDER = "ollama"
$env:LLM_MODEL = "llama3.2:3b"
python scripts\dev_api.py
```

Endpoints: `POST /chat/query`, `POST /chat/stream`, `POST /chat/verify`,
`GET /chat/model` and conversation CRUD under `/chat/conversations`.
Each answer returns `evidence`, `citations`, `retrieval_summary`,
`model_information`, `grounding_status`, `verification_status`, `warnings` and
`latency_information`.

Read [docs/architecture/grounded-rag.md](docs/architecture/grounded-rag.md) for
the pipeline, Ollama setup, model choice, citation format, security rules and
troubleshooting. Migration `0007` adds conversation expiry and stored evidence.

## Phase 4 retrieval quality

Measure retrieval instead of assuming it works:

```powershell
.venv\Scripts\python scripts\benchmark_retrieval.py
```

The script compares five strategies on the labelled dataset and runs a scale test
at 20, 100 and 300 synthetic documents. It writes
[benchmarks/reports/retrieval-benchmark.md](benchmarks/reports/retrieval-benchmark.md)
and prints the same numbers. On the recorded run, hybrid retrieval averaged
7.3 ms per search at k=3 and 1675 ms at 300 SQLite documents; PostgreSQL was not
available, so pgvector numbers are not claimed.

API surface: `POST /evaluation/compare`, `POST /retrieval/feedback`,
`GET /retrieval/quality`, `GET /retrieval/feedback/export`.

Read [docs/architecture/retrieval-evaluation.md](docs/architecture/retrieval-evaluation.md)
for the formulas, dataset format and results, and
[docs/architecture/retrieval-security.md](docs/architecture/retrieval-security.md)
for the isolation tests. The 30-item acceptance matrix is in
[docs/architecture/phase-4-acceptance.md](docs/architecture/phase-4-acceptance.md).

## Phase 5.2 multi-agent research and approvals

A bounded LangGraph workflow plans a question, retrieves evidence per subtask,
compares documents, verifies claims, and pauses for a human when the workspace
approval policy requires it. Checkpoints are durable, so a paused run resumes on
the same thread after a restart.

```powershell
$env:AGENT_CHECKPOINT_PATH = ".\data\agent_checkpoints.sqlite"
$env:AGENT_APPROVAL_RISK_LEVELS = "high"
$env:AGENT_MAX_STEPS = "12"
python scripts\dev_api.py
```

Endpoints: `POST /agents/research`, `GET /agents/executions`,
`GET /agents/executions/{id}` and `/trace`, `POST /agents/executions/{id}/cancel`,
`GET /agents/approval-policy`, `PUT /agents/approval-policy`, and
`GET /approvals`, `GET /approvals/{id}`, `POST /approvals/{id}/approve|reject|revise`.

Read [docs/architecture/multi-agent-research.md](docs/architecture/multi-agent-research.md)
for the state schema, each agent, routing, approval lifecycle, checkpointing,
failure handling, Mermaid diagrams and Windows setup. Migration `0008` adds the
execution, approval, trace and policy tables plus the new permissions.

## Roadmap

[docs/roadmap.md](docs/roadmap.md) lists the phased plan: enterprise connectors and
a real ingestion worker, neural embeddings and better retrieval, answer
verification, SSO and enterprise controls, then operations and product surface.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Run the checks above before opening a pull
request; do not commit `.env`, data files or build output.

## License

MIT — see [LICENSE](LICENSE).
