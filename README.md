# NEXUS AI — Enterprise Knowledge Intelligence Platform

NEXUS AI turns a company's documents into answers people can check. Upload files
into a workspace, and the platform extracts, chunks, embeds and indexes them.
Ask a question, and the answer comes from that workspace's content only, with a
quoted citation for every claim. If the documents do not cover the question, the
system says so instead of guessing.

It is a local-first, CPU-friendly platform: no paid API, no model download and
no Docker required for development.

---

## Table of contents

1. [Project vision](#project-vision)
2. [Problem statement](#problem-statement)
3. [Solution overview](#solution-overview)
4. [Key features](#key-features)
5. [Main capabilities](#main-capabilities)
6. [Architecture overview](#architecture-overview)
7. [Technology stack](#technology-stack)
8. [System requirements](#system-requirements)
9. [Complete local installation](#complete-local-installation)
10. [Environment configuration](#environment-configuration)
11. [Database setup](#database-setup)
12. [Ollama and local AI setup](#ollama-and-local-ai-setup)
13. [Start the backend](#start-the-backend)
14. [Start the frontend](#start-the-frontend)
15. [Access the application](#access-the-application)
16. [Demo account instructions](#demo-account-instructions)
17. [First-time user walkthrough](#first-time-user-walkthrough)
18. [Document upload and ingestion workflow](#document-upload-and-ingestion-workflow)
19. [RAG question answering workflow](#rag-question-answering-workflow)
20. [Citation and evidence workflow](#citation-and-evidence-workflow)
21. [Agentic research workflow](#agentic-research-workflow)
22. [Human-in-the-loop approval workflow](#human-in-the-loop-approval-workflow)
23. [Evaluation and observability](#evaluation-and-observability)
24. [API documentation](#api-documentation)
25. [Testing commands](#testing-commands)
26. [Project directory structure](#project-directory-structure)
27. [Security and privacy](#security-and-privacy)
28. [Troubleshooting](#troubleshooting)
29. [Current implementation limitations](#current-implementation-limitations)
30. [Deployment overview](#deployment-overview)
31. [Roadmap](#roadmap)
32. [Contributing](#contributing)
33. [License](#license)
34. [Documentation](#documentation)

---

## Project vision

Give every team a private, auditable knowledge assistant that answers only from
approved sources, shows the evidence, asks for human approval before risky
actions, and can be measured instead of trusted. The platform should run on a
normal laptop for development and on a normal server for a small company.

## Problem statement

Company knowledge is spread across PDFs, policies, handbooks and support notes.
General chat models answer confidently from general knowledge, cannot show where
an answer came from, and cannot prove which documents a user is allowed to see.
Building "chat with your documents" is easy to demo and hard to operate: access
control, ingestion failures, stale indexes, citations that do not match the text,
and answers with no evidence are the real work.

## Solution overview

NEXUS AI is a modular monolith with nine bounded contexts behind one FastAPI
gateway and one Next.js dashboard:

* **Identity and tenancy** — organizations, workspaces, roles, invitations,
  JWT access tokens and rotating refresh tokens.
* **Document intelligence** — validated upload, extraction, chunking, versions,
  hashing and storage.
* **Retrieval intelligence** — dense, lexical and hybrid search with RRF,
  diversification, parent expansion and optional reranking.
* **Grounded generation** — evidence assembly, citation validation, abstention
  and conversation history.
* **Agents and approval** — bounded research workflows with a checkpointed graph
  and human approval before results are released.
* **Evaluation** — dataset-driven retrieval and answer-quality metrics.
* **Observability and audit** — traces, metrics, errors, alerts and an
  append-only audit trail.
* **Frontend** — a typed Next.js dashboard for every workflow.

## Key features

| Area | What works |
| --- | --- |
| Identity | Registration, login, Argon2id hashing, JWT access tokens (15 min), rotating refresh tokens (7 days) with reuse detection, account lockout, password reset tokens |
| Tenancy | Organizations → workspaces → memberships, `super_admin`, `org_admin`, `workspace_admin`, `member`, `viewer` |
| Documents | PDF, DOCX, TXT, MD, CSV, HTML, XLSX, PPTX; signature and size validation; SHA-256 dedupe; versions; archive; soft delete; re-index; download |
| Ingestion | Extract → chunk → embed → index, job states, retries, idempotent jobs |
| Retrieval | Dense (pgvector or Python fallback) + BM25 lexical, weighted RRF, multi-query, parent expansion, filters, optional reranking |
| Answers | Grounded RAG, verbatim citations, verification, explicit abstention, SSE streaming, conversation history |
| Agents | Supervisor, planning, research, analysis, citation verification, critic and synthesis; bounded steps and retries |
| Approval | Policy-driven approval queue, approve, reject, request revision, resume or terminate the workflow |
| Evaluation | Precision@K, Recall@K, MRR, nDCG@K, Hit Rate@K, MAP@K, five-strategy comparison |
| Quality | Per-search quality events (no query text), three-class feedback, anonymized export |
| Observability | Database-backed traces, spans, metrics, errors, alerts, tenant-scoped queries |
| Audit | Append-only events bound to the caller's transaction |
| Operations | Health, readiness, metrics, structured logs with redaction, request and correlation IDs |
| Dashboard | Login, dashboard, library, documents, chat, research, approvals, evaluation, observability, audit, team, organization, settings |

## Main capabilities

* Multi-tenant by design: every query is scoped to the caller's organization and
  workspace, and access is enforced in the services, not only in the UI.
* Answers only from sources: the generation prompt forbids outside knowledge and
  the response carries evidence objects with verbatim quotes.
* Refuses honestly: weak or missing evidence produces an abstention, not a guess.
* Measurable: retrieval and answer quality can be measured with labelled
  datasets and compared across strategies.
* Observable: every request has a trace, and every workflow has a replayable
  trace of steps without storing prompts or document text.
* Local-first AI: the default provider is deterministic and extractive; Ollama
  is optional.

## Architecture overview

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
    GW --> AGT["Agents + approval"]
    GW --> OBS["Observability"]
    GEN --> ORC["AI orchestrator<br/>context · prompts · citations"]
    ORC --> RET
    ING --> AIC["ai-core<br/>LLM + embedding ports"]
    GEN --> AIC
    AGT --> ORC
    RET --> AIC
    ID & DOC & ING & AUD & EVA & AGT & OBS --> DB[("SQLite (development)<br/>PostgreSQL + pgvector (production target)")]
    DOC & ING --> FS[["Local file storage"]]
    AIC -.->|optional| OLL["Ollama / OpenAI-compatible"]
```

One FastAPI process composes the contexts; boundaries stay explicit through
packages and ports. See [architecture](docs/architecture/system-architecture.md).

## Technology stack

| Layer | Technology |
| --- | --- |
| Backend | Python 3.12, FastAPI, Pydantic v2, Uvicorn |
| Data | SQLAlchemy 2 (async), Alembic, SQLite (aiosqlite), PostgreSQL + pgvector (target) |
| Security | PyJWT, Argon2id (`argon2-cffi`), scoped permissions |
| Documents | PyMuPDF, python-docx, pandas, openpyxl, python-pptx, BeautifulSoup |
| AI | Provider ports; deterministic extractive provider; hashing embeddings; optional Ollama and sentence-transformers |
| Agents | Bounded in-process graph; optional LangGraph runtime |
| Observability | Structured JSON logs, Prometheus client, OpenTelemetry API/SDK, database-backed telemetry |
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, Vitest |

## System requirements

* Windows 11, macOS or Linux.
* Python 3.12.
* Node.js 20.9 or newer (tested with 24.x) and npm.
* 4 GB RAM free for development; 16 GB recommended for local models.
* About 1.5 GB disk for dependencies, plus space for documents.
* No Docker, PostgreSQL or Ollama is required for the default local setup.

## Complete local installation

Commands are for Windows PowerShell. Linux and macOS equivalents use
`source .venv/bin/activate` and `cp`.

```powershell
cd D:\Projects\NexusAI

# 1. Python environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt

# 2. Configuration
Copy-Item .env.example .env
# Edit .env: set SECRET_KEY (32+ random characters). SQLite works unchanged.

# 3. Database
python -m alembic upgrade head

# 4. Frontend dependencies
cd apps\frontend
npm ci
cd ..\..

# 5. Optional demo data (development only)
python scripts\seed_demo.py
```

If PowerShell blocks activation, run
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` once per session.

A full, beginner-oriented guide is in
[docs/setup/windows-installation.md](docs/setup/windows-installation.md).

## Environment configuration

The backend reads `.env` from the repository root. The frontend reads
`apps/frontend/.env.local`. `.env.example` is the authoritative list.

| Variable | Default | Purpose |
| --- | --- | --- |
| `ENVIRONMENT` | `development` | `development`, `test` or `production` |
| `SECRET_KEY` | dev placeholder | Signs JWTs; 32+ characters; required in production |
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/nexus.db` | Database connection |
| `AUTO_CREATE_TABLES` | `true` | Dev convenience; use Alembic in production |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Browser origins |
| `LLM_PROVIDER` | `extractive` | `extractive`, `ollama`, `openai_compatible` |
| `LLM_MODEL` | `extractive-baseline` | Model name for the provider |
| `LLM_BASE_URL` | `http://localhost:11434` | Ollama or compatible server |
| `EMBEDDING_PROVIDER` | `hashing` | `hashing`, `ollama`, `sentence_transformers` |
| `EMBEDDING_DIMENSIONS` | `384` | Fixed by the v1 schema |
| `RATE_LIMIT_ENABLED` | `true` | In-process rate limit |
| `NEXT_PUBLIC_API_URL` | `/api/v1` via proxy | Frontend API base URL |

The full reference is
[docs/setup/environment-variables.md](docs/setup/environment-variables.md).
Never commit `.env`.

## Database setup

**SQLite (default, verified).** Nothing to install. The table is created by
Alembic (`python -m alembic upgrade head`), or by `AUTO_CREATE_TABLES=true` in
development. Data lives in `data/nexus.db`; files live in `data/documents`.
Keep both out of Git.

**PostgreSQL + pgvector (production target, not verified in this environment).**

```powershell
# After installing PostgreSQL 16 and the pgvector extension:
#   CREATE DATABASE nexus;
#   CREATE EXTENSION vector;
# Then set in .env:
# DATABASE_URL=postgresql+asyncpg://nexus:<password>@localhost:5432/nexus
python -m alembic upgrade head
```

PostgreSQL and pgvector have not been executed here; this path is documented but
unverified. See [database architecture](docs/architecture/database-architecture.md).

## Ollama and local AI setup

The default `extractive` provider needs no model and no server. To use a local
LLM:

```powershell
# Install Ollama from https://ollama.com/download, then:
ollama pull llama3.2:3b
# In .env:
# LLM_PROVIDER=ollama
# LLM_MODEL=llama3.2:3b
# LLM_BASE_URL=http://localhost:11434
```

`llama3.2:3b` is a suggested CPU-friendly model for 16 GB RAM; it is not
downloaded or verified by this repository. If Ollama is unavailable, readiness
reports `llm_provider: down` and answers explain that the model is unavailable;
the rest of the application keeps working. Keep
`EMBEDDING_DIMENSIONS=384` — `nomic-embed-text` (768) is incompatible.

Full guide: [docs/setup/ollama-setup.md](docs/setup/ollama-setup.md).

## Start the backend

```powershell
cd D:\Projects\NexusAI
.\.venv\Scripts\Activate.ps1
python scripts\dev_api.py
```

This loads `.env`, adds the service packages to `sys.path` and runs Uvicorn on
`http://127.0.0.1:8000`. Use `--port 8010` to move it.

## Start the frontend

In a second terminal:

```powershell
cd D:\Projects\NexusAI\apps\frontend
npm run dev
```

The dashboard runs at `http://localhost:3000`. In development the Next.js
rewrites forward `/api`, `/docs` and `/openapi.json` to the backend.

## Access the application

| What | URL |
| --- | --- |
| Dashboard | http://localhost:3000 |
| Login | http://localhost:3000/login |
| API | http://127.0.0.1:8000/api/v1 |
| Swagger UI | http://127.0.0.1:8000/docs (also http://localhost:3000/docs) |
| OpenAPI JSON | http://127.0.0.1:8000/openapi.json |
| Health | http://127.0.0.1:8000/health |
| Readiness | http://127.0.0.1:8000/health/ready |

## Demo account instructions

The seeder creates a development-only demo organization, workspace, user and
indexed sample corpus. It generates a random password, hashes it, writes the
credentials once to the Git-ignored `.local-demo-credentials.txt`, and refuses
to run when `ENVIRONMENT=production`.

```powershell
.\.venv\Scripts\Activate.ps1
python scripts\seed_demo.py
Get-Content .local-demo-credentials.txt
```

Sign in with those credentials at http://localhost:3000/login. To rotate the
password: `python scripts\seed_demo.py --rotate-password`. To rebuild the local
database: `python scripts\seed_demo.py --reset` (deletes `./data`; development
only). Do not reuse demo credentials outside local development.

## First-time user walkthrough

1. Start the backend and the frontend (sections above).
2. Sign in with the demo account, or select **Create an organization** on the
   login page to register a new tenant.
3. The dashboard shows documents, ingestion jobs, conversations and readiness.
4. Open **Knowledge library** or **Documents** and upload a file.
5. Wait for the status badge to change from `uploaded` to `processing` and then
   `extracted` or `indexed`.
6. Open **AI workspace** and ask a question about the file.
7. Read the answer, then open the citation panel to see the quoted source.
8. Ask a question the file does not cover; the answer abstains.
9. Open **Research & agents** to run a bounded research task.
10. If the approval policy requires review, open **Approval center** and decide.
11. Open **Evaluation** to run a dataset and compare retrieval strategies.
12. Open **Observability** to see traces and latency.

## Document upload and ingestion workflow

```mermaid
sequenceDiagram
    participant U as User
    participant UI as Dashboard
    participant API as API gateway
    participant DS as Document service
    participant FS as File storage
    participant ING as Ingestion
    participant EM as Embeddings
    participant DB as Database
    U->>UI: choose file and workspace
    UI->>API: POST /documents (multipart)
    API->>DS: validate type, size, signature, SHA-256
    DS->>FS: store original
    DS->>DB: document + version + ingestion job
    DS->>ING: run job
    ING->>ING: extract → chunk → metadata → integrity checks
    ING->>EM: embed chunks
    EM->>DB: vectors and index records
    ING->>DB: job state, chunk count, status
    UI->>API: poll document status
    API-->>UI: extracted / indexed / failed
```

The upload returns `202`-style acceptance data with the document and job id.
Failures are recorded on the job with `attempts`, `max_attempts` and an error
message; retry is available from the ingestion API, and the last successful
version stays current.

## RAG question answering workflow

1. The user sends a question to `POST /chat/query` (or the streaming endpoint).
2. The gateway resolves the tenant, workspace and permissions.
3. The orchestrator normalizes the question, retrieves candidates (dense,
   lexical, hybrid), fuses them and selects up to `RAG_CONTEXT_MAX_ITEMS`
   diverse chunks.
4. Evidence objects are built with document, version, page, section and a
   verbatim quote.
5. The provider generates an answer constrained to the evidence.
6. Citation validation checks each marker against the evidence.
7. The response reports `grounded`, `insufficient_context`, citations,
   confidence, warnings and latency.
8. If evidence is missing or weak, the answer abstains and no citations are
   returned.

## Citation and evidence workflow

Every citation carries a stable evidence id, the document and version, an
optional page and section, the exact quote and a score. Stored answers can be
re-verified with `POST /chat/verify`, which checks that the quote still exists in
the stored chunk. The dashboard shows, for each citation, the document title,
chunk number, score and the quote. The model never invents citation text: the
quote is copied from the stored chunk.

## Agentic research workflow

```mermaid
flowchart LR
    Q["Research question"] --> S["Supervisor / planner"]
    S --> R["Research agents"]
    R --> A["Analysis"]
    A --> V["Citation verification"]
    V --> C["Critic"]
    C -->|approval required| P["Paused for human review"]
    C -->|not required| F["Final synthesis"]
    P -->|approved| F
    P -->|rejected| X["Rejected / revised"]
```

The workflow is bounded by `AGENT_MAX_STEPS`, `AGENT_MAX_ITERATIONS`,
`AGENT_MAX_SUBTASKS` and a timeout. State is checkpointed, retries are counted,
and the execution exposes a structured trace with no prompts or document text.
LangGraph is optional; the default runtime is an in-process graph with the same
nodes.

## Human-in-the-loop approval workflow

The workspace approval policy defines whether review is enabled, which risk
levels and action types need it, which roles may decide, and when a request
expires.

States: `pending` → `approved` / `rejected` / `revision_requested` / `expired` /
`cancelled`. Execution states: `awaiting_approval` → `completed` /
`needs_revision` / `rejected`.

A second decision on the same request returns `409`; an expired request returns
`409`; a cross-tenant or forged id returns `404`. Approval is enforced on the
server: the workflow does not release an approval-required result without a
recorded decision.

## Evaluation and observability

**Evaluation** runs labelled datasets through retrieval and computes
Precision@K, Recall@K, MRR, nDCG@K, Hit Rate@K and MAP@K, plus latency and
candidate counts. `POST /evaluation/compare` runs `semantic_only`,
`lexical_only`, `hybrid`, `hybrid_rerank` and `hybrid_multi_query` and reports
the best strategy per metric. Answer-quality checks are lexical heuristics, not
model judgements.

**Observability** stores traces, spans, metric events, errors and alerts in the
database. The dashboard shows trace counts, error counts, active alerts, latency
percentiles and recent traces, scoped to the tenant. Audit events are separate:
append-only records of who did what.

## API documentation

* Interactive Swagger UI: http://127.0.0.1:8000/docs
* ReDoc: http://127.0.0.1:8000/redoc
* OpenAPI JSON: http://127.0.0.1:8000/openapi.json
* Written reference: [docs/api/api-overview.md](docs/api/api-overview.md)

All success responses use `{"success": true, "data": ...}` and errors use
`{"success": false, "error": {"code", "message", "details"}}`. Send
`Authorization: Bearer <token>` and `X-Workspace-ID` for workspace-scoped calls.

## Testing commands

```powershell
# Backend
.\.venv\Scripts\Activate.ps1
python -m pytest -q
python -m ruff check packages services tests scripts
python -m mypy packages services
python -m bandit -q -r packages services -ll
python -m pip_audit -r requirements.txt

# Frontend
cd apps\frontend
npm run lint
npm run typecheck
npm test
npm run build
```

Documentation link check:

```powershell
python scripts\check_docs_links.py
```

Verified results for this release: 315 backend tests pass, frontend lint and
typecheck pass, 6 frontend unit tests pass, the production build passes. See
[final engineering verification](docs/releases/final-engineering-verification.md).

## Project directory structure

```text
nexus-ai-enterprise-rag/
├─ apps/frontend/            Next.js dashboard (App Router, TypeScript)
├─ services/                 Bounded contexts
│  ├─ api-gateway/           FastAPI app, routers, middleware, errors
│  ├─ identity-service/      Users, organizations, workspaces, RBAC
│  ├─ document-service/      Upload, validation, versions, storage
│  ├─ ingestion-service/     Extraction, chunking, jobs
│  ├─ embedding-service/     Vectors and index status
│  ├─ retrieval-service/     Dense, lexical, hybrid, quality
│  ├─ ai-orchestrator/       Context, prompts, citations, verification
│  ├─ generation-service/    Grounded answers and conversations
│  ├─ agent-service/         Research graph and approvals
│  ├─ evaluation-service/    Datasets and metrics
│  └─ audit-service/         Append-only audit trail
├─ packages/                 Shared common, contracts, security, observability, ai-core
├─ infrastructure/database/  Alembic environment and migrations
├─ tests/                    Unit, integration and security tests
├─ scripts/                  Dev server, seed, checks, benchmark
├─ benchmarks/datasets/      Evaluation dataset and seed corpus
├─ docs/                     Full documentation system
└─ data/                     Local SQLite database and uploads (Git-ignored)
```

## Security and privacy

* Passwords are hashed with Argon2id; access tokens are short-lived and refresh
  tokens rotate with reuse detection.
* Every request is scoped to an organization and workspace; cross-tenant reads
  return `404`.
* Permissions are enforced in the services, not only in the UI.
* Uploads are checked by extension, size and file signature; path traversal is
  blocked; storage keys are generated by the server.
* Documents are treated as untrusted data. Instructions inside a document do not
  change system behavior.
* Logs redact credentials and tokens; audit events record actions, not content.
* Rate limiting and a request body ceiling are enabled by default.
* `.env`, the local database, uploads and demo credentials are Git-ignored.

Report security issues privately. See [security guidelines](docs/operations/security-guidelines.md).
No penetration test or certification is claimed.

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `401` after 15 minutes | Access token expired | Sign in again; the dashboard refreshes automatically |
| `429` | Rate limit (120 requests/minute) | Wait about a minute, or raise `RATE_LIMIT_REQUESTS_PER_MINUTE` |
| `503` on `/health/ready` with `llm_provider: down` | Ollama selected but not running | Start Ollama, or set `LLM_PROVIDER=extractive` |
| `Cannot reach the API` | Backend stopped or wrong URL | Check `/health`, `NEXT_PUBLIC_API_URL` |
| Document stays `failed` | Unsupported content, scanned PDF, or a file below `MIN_CHUNK_CHARS` | Read the job error; enable OCR or upload a fuller file |
| `python` not found | Python not on PATH | Reinstall Python with "Add to PATH", or use `py -3.12` |
| Port already in use | Old process still running | Find the PID with `Get-NetTCPConnection -LocalPort 8000` and stop it |

More: [troubleshooting](docs/operations/troubleshooting.md).

## Current implementation limitations

* SQLite is the only executed database in this environment; PostgreSQL and
  pgvector are implemented but not verified here.
* The default AI provider is extractive; a real local LLM is optional and was
  not verified.
* OCR, the cross-encoder reranker and the LangGraph runtime are optional and
  were not executed.
* Model-based evaluation is not implemented; metrics are deterministic.
* SSO, MFA, SCIM, billing, email delivery and API keys are not implemented.
* Connectors (SharePoint, Drive, Confluence, Notion, S3) are not implemented.
* Docker Compose files exist but were not executed; Docker is not supported for
  local setup.
* No cloud deployment has been performed.

## Deployment overview

The application is a single API process plus a Next.js frontend. SQLite is fine
for a single-user local deployment; PostgreSQL + pgvector is the production
target for concurrent use. Docker Compose files and Dockerfiles are provided as
an **optional, unverified** path. A native Windows or Linux service deployment is
also possible; see [deployment overview](docs/operations/deployment-overview.md).
Always set a strong `SECRET_KEY`, disable `AUTO_CREATE_TABLES`, run migrations,
restrict `CORS_ORIGINS` and set `TRUSTED_HOSTS` before exposing the API.

## Roadmap

Planned, not implemented: connectors and incremental sync, OCR by default,
neural embeddings by default, query rewriting and decomposition, workflow and
evaluation scale-up, SSO/MFA, API keys, retention policies, backup automation,
and a verified container and cloud deployment path. See
[docs/roadmap.md](docs/roadmap.md).

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md). In short: create a branch, keep the
boundaries (routers do not hold business logic), add tests for behavior changes,
run the checks above, and keep tenant checks in the service layer. Do not commit
secrets, databases or uploads.

## License

MIT. See [LICENSE](LICENSE).

## Documentation

Start at [docs/README.md](docs/README.md) for the full index.

| Section | Entry point |
| --- | --- |
| Architecture | [system architecture](docs/architecture/system-architecture.md) |
| Phases 1–8 | [phase 1](docs/phases/phase-1-foundation.md) … [phase 8](docs/phases/phase-8-deployment-and-documentation.md) |
| Features | [feature index](docs/features/README.md) |
| Workflows | [workflow index](docs/workflows/README.md) |
| API | [API overview](docs/api/api-overview.md) |
| Windows setup | [Windows installation](docs/setup/windows-installation.md) |
| User guide | [getting started](docs/user-guide/getting-started.md) |
| Operations | [troubleshooting](docs/operations/troubleshooting.md) |
| Testing | [testing guide](docs/testing/testing-guide.md) |
| Releases | [Phase 8 release](docs/releases/phase-8-release.md) |
| Glossary | [glossary](docs/glossary.md) |
