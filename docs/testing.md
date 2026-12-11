# Testing guide

## Quick command

```powershell
python -m pytest -q
```

The suite runs in about 15 seconds on a laptop, with SQLite and an in-memory file
store. It needs no network, no GPU, no Docker and no model download.

## Test layout

| Path | Purpose |
| --- | --- |
| `tests/conftest.py` | Settings, temporary database, container, app and HTTP client fixtures, account helpers, sample documents |
| `tests/integration/test_auth_api.py` | Registration, login, refresh rotation/reuse, logout, lockout, password change |
| `tests/integration/test_documents_and_rag.py` | Upload, dedupe, validation errors, deletion, search, grounded answers, citations |
| `tests/security/test_boundaries.py` | Cross-tenant, cross-workspace and role boundary attempts |
| `tests/integration/test_health_api.py` | Health, readiness (including 503), metrics, OpenAPI, 401 envelopes |
| `tests/integration/test_evaluation_and_audit.py` | Evaluation run, audit listing, permissions |
| `tests/unit/test_agents_graph.py` | Supervisor planning, each agent, routing, retries, loops, cancellation, interrupt/resume |
| `tests/integration/test_agents_api.py` | Agent API, approvals, replay/expiry, tenant isolation, policy, traces |
| `tests/unit/test_config.py` | Settings validation and unsafe production defaults |
| `tests/unit/test_ingestion_units.py` | Chunking limits, extractors, chunk metadata |
| `tests/unit/test_upload_and_storage.py` | File signatures, size limits, storage-key traversal |
| `tests/unit/test_security_primitives.py` | JWT, password policy, role matrix |
| `tests/unit/test_retrieval_and_metrics.py` | RRF fusion, metric maths |
| `tests/unit/test_orchestrator_units.py` | Context assembly, prompt building, citation validation |

## How isolation works

* Each test gets a temporary SQLite file and a temporary storage folder.
* `Container.build(...)` is called with those paths, so no test touches `./data`.
* Tables are created by `AUTO_CREATE_TABLES` in the test settings; migrations are
  verified separately by the `alembic` steps.
* Registration helpers create a real organization, workspace and user through the
  API, so tests exercise the same code path as clients.

## Adding a test

```python
async def test_document_is_scoped_to_workspace(client, register_account, upload_text):
    account = await register_account("admin@nexuslabs.io")
    document = await upload_text(account, "policy.txt", "retention is 365 days")
    assert document["status"] == "indexed"
```

Prefer asserting on status codes and response bodies. Do not patch internal
services unless the scenario is impossible through the API, and never weaken an
assertion to make a failing test pass.

## Frontend tests

```powershell
Set-Location apps\frontend
npm test
```

Vitest currently covers the formatting helpers. Page behaviour was checked in a
real browser against the running API (login, dashboard, library, documents, chat,
team, settings, health); those checks are manual and are not part of CI.

## Other checks

| Command | What it proves |
| --- | --- |
| `ruff check packages services tests scripts` | Style and common bugs |
| `mypy packages services` | Static types (127 modules) |
| `bandit -q -r packages services -ll` | Python security scan (medium and above) |
| `pip-audit -r requirements.txt` | No known CVEs in runtime dependencies |
| `alembic upgrade head && alembic check` | Migrations apply and match the models |
| `npm run lint`, `npm run typecheck`, `npm run build` | Frontend gates |

No coverage threshold is enforced. Coverage is reported by CI; raise it with new
tests rather than lowering the bar.

## What is not covered by automated tests

* PostgreSQL-specific retrievers (pgvector ANN, `ts_rank_cd`) need a real
  PostgreSQL instance.
* Ollama, OpenAI-compatible and sentence-transformers adapters need those services.
* Docker images and the GitHub Actions workflow were not executed locally.
* Load, concurrency and long-running ingestion behaviour.
