# Final Engineering Verification

Date: 2026-12-14
Branch: `freebuff/18e62f8fbdc762d9c82bfa6b`
Scope: Prompt 2 of 3 — testing, debugging, security and local execution.

Docker was not used. No image was built, no Compose file was executed, and no
cloud deployment was tested. Nothing was committed or pushed.

## 1. Environment

| Item | Value |
| --- | --- |
| Operating system | Linux cloud VM (the target is Windows 11; commands below are given for PowerShell) |
| Python | 3.12.3 (`.venv` in the repository root) |
| Node.js / npm | 24.22.1 / 11.19.1 |
| Backend dependencies | `requirements-dev.txt` installed in `.venv` |
| Frontend dependencies | `npm ci` from `apps/frontend/package-lock.json` |
| Database in use | SQLite `sqlite+aiosqlite:///./data/nexus.db` (34 tables, Alembic `0010`) |
| LLM provider in use | `extractive` (default, no model download) |
| Embedding provider in use | `hashing` (384 dimensions) |
| Ollama | Not installed; `http://127.0.0.1:11434/api/tags` not reachable |
| PostgreSQL / pgvector | Not installed; `psql` and `pg_isready` not found |
| Backend port | 8000 (`python scripts/dev_api.py`, `127.0.0.1:8000`) |
| Frontend port | 3000 (`npm run dev`, or `next start` for a production build) |

## 2. Commands executed and results

All commands ran in the repository root unless a `cd` is shown.

| # | Command | Result |
| --- | --- | --- |
| 1 | `.venv/bin/python -m pytest -q` | **315 passed** (32.57 s, then 44.76 s after the fixes) |
| 2 | `.venv/bin/python -m ruff check packages services tests scripts` | **2 errors found** first, then **All checks passed!** after fixes |
| 3 | `.venv/bin/python -m mypy packages services` | **Success: no issues found in 177 source files** |
| 4 | `.venv/bin/python -m bandit -q -r packages services -ll` | No findings (exit 0) |
| 5 | `.venv/bin/python -m pip_audit -r requirements.txt` | **No known vulnerabilities found** |
| 6 | `npm audit --omit=dev` (in `apps/frontend`) | **found 0 vulnerabilities** |
| 7 | `npm ci` (in `apps/frontend`) | exit 0 |
| 8 | `npm run lint` (in `apps/frontend`) | 0 errors, 4 warnings (React hook warnings in `lib/hooks.ts`, present before this task) |
| 9 | `npm run typecheck` (in `apps/frontend`) | exit 0 |
| 10 | `npm test` (in `apps/frontend`) | **6 passed** |
| 11 | `npm run build` (in `apps/frontend`) | **Compiled successfully** |
| 12 | `.venv/bin/python -m alembic current` | `0010 (head)` |
| 13 | `.venv/bin/python -m alembic check` | No new upgrade operations detected |
| 14 | `alembic upgrade head` → `downgrade base` → `upgrade head` on a temporary SQLite file | All three steps exit 0; 34 tables and `0010` after the round trip |
| 15 | `npm run dev` (in `apps/frontend`) | `/login` returns 200 on port 3000 |
| 16 | `next start` on port 3000 with `NEXT_PUBLIC_API_URL=/api/v1 API_PROXY_TARGET=http://127.0.0.1:8000` | `/login` 200, `/docs` 200, `/api/v1/health` 200 through the frontend proxy |

## 3. Backend test results

`pytest -q` covers the full suite: authentication, token rotation and reuse
detection, password policy, organization and workspace isolation, RBAC,
document upload and validation, extraction, chunking, embeddings, dense and
lexical retrieval, hybrid fusion, RRF, reranking, grounding and citations,
abstention, conversations, agent workflows, human approval, evaluation,
observability, audit and error handling.

Result: **315 passed, 0 failed, 0 skipped.**

Static and security checks: Ruff PASS, Mypy PASS (177 files), Bandit PASS,
pip-audit PASS.

## 4. Database test results

### SQLite — PASS

* Connection: `data/nexus.db` opens, Alembic revision `0010`.
* Table creation: 34 application tables exist.
* Migration status: `alembic current` = `0010 (head)`; `alembic check` reports no drift.
* Migration upgrade/downgrade/upgrade on a temporary copy: PASS.
* Relationships and constraints: covered by `tests/integration/test_database_models.py`.
* Transactions: covered by the integration suite and exercised by the live workflow.
* Data preservation: the demo user `demo@nexuslabs.io` still exists; the original
  3 demo documents and 1 evaluation run remain. Test data was added only
  (see section 11).
* Tenant isolation: a second organization could not read the first
  organization's document by ID (`404`) and its hybrid search returned no
  documents from the other tenant.

### PostgreSQL + pgvector — NOT VERIFIED

PostgreSQL and pgvector are not installed in this environment. No PostgreSQL
result is claimed. The pgvector SQL paths and `vector(384)` column were not
executed.

## 5. Ollama and local model results

* Ollama binary and server: absent (`ollama: not installed`,
  `http://127.0.0.1:11434/api/tags` not reachable).
* Configured provider and model: `LLM_PROVIDER=extractive`,
  `LLM_MODEL=extractive-baseline`. The documented Ollama target is
  `LLM_PROVIDER=ollama` with `LLM_BASE_URL=http://localhost:11434`.
* Live behaviour with `LLM_PROVIDER=ollama` and an unreachable server
  (second API instance on port 8010):
  * `/health/ready` returned `503` with `llm_provider: down`, database up.
  * `/health` stayed `ok`.
  * `/chat/query` returned `200` with a clear message instead of a crash:
    "The language model is not available, so no answer was generated. Start
    Ollama and pull the configured model, or set LLM_PROVIDER=extractive."
  * Document upload, ingestion and retrieval still worked.
* Model inference, timeout handling against a real server, invalid-model
  handling and RAG answer quality with a real LLM: **NOT VERIFIED**.
* Recommended model for a 16 GB CPU-only laptop when Ollama is installed:
  `llama3.2:3b` (about 2 GB download). Do not download it automatically; it
  is verified neither here nor by the project.
* Embeddings must keep `EMBEDDING_DIMENSIONS=384`. `nomic-embed-text` outputs
  768 dimensions and is incompatible with the v1 column.

## 6. Frontend results

* `npm ci`, ESLint, TypeScript, Vitest and the production build all pass.
* Browser checks were run in a real browser against the production build,
  served through the chat preview host, with the live API:
  * Login with the demo account succeeded and the dashboard rendered.
  * Documents page uploaded a synthetic TXT file; the toast reported success and
    the workspace count changed from 3 to 4 documents.
  * AI chat answered a question about the uploaded file, showed the
    `grounded` badge, a confidence value, inline `[1]` markers and the source
    panel with the document title, chunk number, score and quote.
  * An unrelated question produced `insufficient evidence` with the correct
    abstention message and no citations.
  * Approval center, Observability (906 traces, latency percentiles, recent
    traces) and the Evaluation page rendered live data.
* The development server (`npm run dev`) served `/login` with HTTP 200. Its
  cross-origin dev assets are blocked by the remote preview hostname, so the
  clickable checks used the production build. This is a preview-host
  limitation, not an application defect. On Windows localhost it does not occur;
  `NEXT_ALLOWED_DEV_ORIGINS` exists for remote hosts.

## 7. Local application run

* Backend: `python scripts/dev_api.py` on `127.0.0.1:8000` (documented script,
  no invented module name).
* Frontend: `npm run dev` on port 3000, and `next start` for the production build.
* Connectivity: `/health` 200, `/health/ready` 200, `/docs` 200,
  `/api/v1/health` reachable through the frontend proxy, CORS allows
  `http://localhost:3000`.

## 8. Security checks

| Check | Method | Result |
| --- | --- | --- |
| Unauthenticated access | `GET /api/v1/documents` without a token | `401` — PASS |
| Invalid token | `Bearer not-a-token` | `401` — PASS |
| Cross-tenant document read | Second organization requests the first document | `404` — PASS |
| Cross-tenant search | Second organization searches the first tenant's content | 0 results — PASS |
| Role permissions | Viewer uploads a document | `403` — PASS; viewer read returns `200` |
| Insecure file access | Unsupported `.exe` upload | `415` — PASS |
| Upload and file validation | PDF/DOCX/TXT/MD/CSV/HTML validation, size and signature checks | covered by the suite — PASS |
| Prompt injection | `test_prompt_injection_inside_document_is_treated_as_data` | passed — PASS |
| Approval bypass | Agent run with an approval policy that covers every risk level | status `awaiting_approval` until an approver acted — PASS |
| Sensitive logging | Grep of the API log for `Bearer`, `password`, `refresh_token` | no matches — PASS |
| Secret exposure | `.env` is git-ignored; `.env.example` holds only a documented dev placeholder | PASS |
| CORS | `OPTIONS` from `http://evil.example` and from `http://localhost:3000` | unknown origin rejected; configured origin allowed — PASS |
| Rate limiting | 130 invalid-token requests to `/api/v1/auth/me` | `401` first, then `429` (37 responses) — PASS |
| Input validation | Malformed payloads, empty queries, unknown strategy | covered by the suite — PASS |
| Dependency vulnerabilities | pip-audit and npm audit | none found — PASS |

No penetration test was performed. The checks above are automated and manual
API/browser tests only.

## 9. End-to-end workflow (synthetic data)

A 27-check API script and a browser session ran the full workflow. All 27 API
checks passed.

| Step | Result |
| --- | --- |
| Register, organization and workspace creation | PASS |
| Workspace context in `/auth/me` (20 permissions) | PASS |
| Upload a synthetic policy TXT | PASS (no duplicate) |
| Ingestion, chunk creation | PASS (status `extracted`, 1 chunk) |
| Grounded answer with citations | PASS (1 citation, confidence 0.4725) |
| Citation text matches the uploaded document | PASS ("retained for 180 days") |
| Unrelated question → abstention | PASS (`insufficient_context=true`, 0 citations) |
| Approval policy update | PASS |
| Agent research workflow | PASS (paused at `awaiting_approval`) |
| Human approval decision | PASS (200) |
| Execution completes after approval | PASS (`completed`) |
| Agent trace persisted | PASS (5 steps) |
| Evaluation run | PASS (11 metrics) |
| Observability summary and traces | PASS |
| Viewer member creation and RBAC | PASS |
| Cross-tenant read and search | PASS |
| Unsupported upload, CORS, unauthenticated and invalid-token checks | PASS |
| Browser: upload → chat citation → abstention | PASS |

## 10. Defects found and fixed

1. **Ruff ASYNC240 in `scripts/benchmark_retrieval.py`.**
   Cause: `Path.mkdir()` ran directly inside an async function.
   Fix: `await asyncio.to_thread(tmp.mkdir, parents=True, exist_ok=True)`.
   Re-check: Ruff passes; the script is not covered by pytest.
2. **Ruff I001 in `services/api-gateway/app/infrastructure/feedback.py`.**
   Cause: unsorted import block.
   Fix: `ruff check --fix`; order corrected. Re-check: Ruff passes, pytest passes.
3. **Dead code in `services/api-gateway/app/application/observability.py`.**
   Cause: a `retryable = ... if False else False` expression that was always
   overwritten. This hid the real value and confused the error path.
   Fix: removed the dead expression; `is_retryable(ErrorCategory(category))` is
   now the only source of the value. Re-check: Ruff, Mypy and the full suite pass.

No test was skipped, weakened or removed. No test was added, because no
behavioural defect was found that needed a new regression test.

## 11. Data and artifacts

* All work used synthetic data. No real personal or confidential data was used.
* The SQLite database gained test data: 2 test organizations (the Ollama check
  used a separate temporary database), 3 more users, 2 documents in the demo
  workspace (browser checks) and extra evaluation runs. The database now holds
  4 users, 3 organizations, 5 documents and 34 tables. The original demo user,
  its 3 documents and its evaluation run are intact.
* The temporary Ollama database and the temporary API script were deleted.
* `/tmp/nexus-before.db` holds a copy of the database from before the E2E run.

## 12. Status matrix

| Area | Status |
| --- | --- |
| Backend unit and integration tests | PASS (315) |
| Ruff, Mypy, Bandit, pip-audit | PASS |
| Frontend lint, typecheck, unit tests, build | PASS |
| SQLite runtime, migrations, isolation | PASS |
| Local API + frontend run and connectivity | PASS |
| Browser workflows (upload, chat, citations, abstention, observability) | PASS |
| Security checks (access control, CORS, rate limit, logging) | PASS |
| Ollama graceful failure | PASS (server absent, clean message, no crash) |
| Ollama inference and model quality | NOT VERIFIED (Ollama not installed) |
| PostgreSQL + pgvector runtime | NOT VERIFIED (not installed) |
| Docker build and Compose | NOT VERIFIED (not allowed in this task) |
| Cloud deployment | NOT VERIFIED (not attempted) |

## 13. Known limitations

* SQLite remains the only executed database. pgvector SQL was not run.
* No real LLM was executed; answers used the extractive provider.
* No OCR, no LangGraph runtime, no reranker model was executed.
* Model-based evaluation is not implemented (deterministic evaluators only).
* The frontend has 4 pre-existing React hook lint warnings.
* `REQUEST_TIMEOUT_SECONDS` exists in settings but no middleware reads it.
* The SQLite vector path is a Python fallback; it is not an ANN index.

## 14. Windows PowerShell instructions

```powershell
cd D:\Projects\NexusAI

# One-time setup
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cd apps\frontend; npm ci; cd ..\..
Copy-Item .env.example .env      # then edit SECRET_KEY and DATABASE_URL

# Database
.\.venv\Scripts\Activate.ps1
python -m alembic upgrade head

# Terminal 1: backend
.\.venv\Scripts\Activate.ps1
python scripts\dev_api.py
# http://127.0.0.1:8000/health, /health/ready, /docs

# Terminal 2: frontend
cd D:\Projects\NexusAI\apps\frontend
npm run dev
# http://localhost:3000/login

# Checks
.\.venv\Scripts\Activate.ps1
python -m pytest -q
python -m ruff check packages services tests scripts
python -m mypy packages services
python -m bandit -q -r packages services -ll
python -m pip_audit -r requirements.txt
cd apps\frontend; npm run lint; npm run typecheck; npm test; npm run build

# Optional local LLM (only after Ollama is installed)
ollama pull llama3.2:3b
# set in .env:  LLM_PROVIDER=ollama  LLM_MODEL=llama3.2:3b
```

Demo account from `scripts/seed_demo.py`: `demo@nexuslabs.io` / `NexusPlatform42`.
Change it before any shared deployment.
