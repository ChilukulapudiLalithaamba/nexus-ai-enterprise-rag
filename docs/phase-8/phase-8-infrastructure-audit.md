# Phase 8 — Infrastructure audit

Date: 2026-12-12
Scope: the repository as it is, before any Phase 8 change.
Evidence: every claim below comes from a file in this repository. Commands that
were executed are marked **verified**; everything else is marked **not run**.

## 1. What exists today

### 1.1 Layout

| Path | Purpose |
| --- | --- |
| `apps/frontend/` | Next.js 16.5.1 dashboard (React 19, TypeScript, Tailwind 4, `npm`, `package-lock.json`) |
| `services/api-gateway/` | FastAPI application: routers, middleware, DI container, config |
| `services/{identity,document,ingestion,embedding,retrieval,ai-orchestrator,generation,evaluation,audit,agent}-service/` | Bounded contexts, imported in-process (modular monolith) |
| `packages/{common,contracts,security,observability,ai-core}/` | Shared kernel, API schemas, auth primitives, logging/metrics/tracing, LLM and embedding ports |
| `infrastructure/database/migrations/` | Alembic migrations `0001` … `0010` |
| `infrastructure/docker/` | Pre-existing `Dockerfile.api`, `Dockerfile.frontend`, `docker-compose.yml` |
| `scripts/` | `dev_api.py`, `seed_demo.py`, `benchmark_retrieval.py`, `check_infra.py` (new) |
| `tests/` | Unit, integration and security-boundary tests |
| `benchmarks/` | Evaluation datasets and recorded reports |
| `docs/` | Architecture, ADRs, API, security, Phase 7 and Phase 8 documentation |

### 1.2 Backend entry point and configuration

* Entry point: `services/api-gateway/app/main.py` (`create_app()`, `app = create_app()`).
* Local launcher: `scripts/dev_api.py` adds 16 module roots to `sys.path` and runs
  `uvicorn.run(app, ...)`. Direct alternative: `uvicorn app.main:app` with
  `PYTHONPATH` set.
* Configuration: `services/api-gateway/app/core/config.py`, a Pydantic
  `BaseSettings` class. It reads `.env`, then `../../.env`. Names are
  case-insensitive; unknown keys are ignored.
* Cross-field validation runs at startup and **fails fast**: production refuses
  the development `SECRET_KEY`; `EMBEDDING_DIMENSIONS` must be `384`;
  `CHUNK_OVERLAP < CHUNK_SIZE`; a provider/model mismatch is rejected.
* No secrets are read outside `SECRET_KEY` and `LLM_API_KEY` (both `SecretStr`).

### 1.3 Frontend entry point and configuration

* `apps/frontend/next.config.ts`: rewrites `/api/:path*`, `/docs` and
  `/openapi.json` to `API_PROXY_TARGET`, plus `allowedDevOrigins`.
* Runtime API base: `NEXT_PUBLIC_API_URL` (browser, inlined at build time).
* Server proxy target: `API_PROXY_TARGET` (read by `next.config.ts` at build time).
* Scripts: `dev` (`next dev -p 3000`), `build`, `start` (`next start -p 3000`).
* `output: "standalone"` was **not** configured before Phase 8.

### 1.4 Dependencies

| File | Strategy | Observation |
| --- | --- | --- |
| `requirements.txt` | Version **ranges** (`fastapi>=0.115,<1.0`, …) | Reproducible per minor line, not byte-identical. No hashes. |
| `requirements-dev.txt` | `-r requirements.txt` + pytest, ruff, mypy, bandit, pip-audit | Development only |
| `pyproject.toml` | Project metadata, ruff/mypy/pytest settings | Packages are **not** installed as distributions; `PYTHONPATH` is used |
| `apps/frontend/package-lock.json` | `npm ci` lockfile (lockfileVersion 3) | Reproducible |

No dependency manager such as Poetry, uv or PDM is used. There is no
`requirements.lock` and no hash verification.

### 1.5 Database and pgvector

* SQLAlchemy 2 async engine; drivers: `asyncpg` (async) and `psycopg` (sync, for Alembic).
* Migrations `0001` … `0010`, single head. `0001` and `0004` run
  `CREATE EXTENSION IF NOT EXISTS vector` and create `vector(384)` columns plus
  HNSW cosine and GIN full-text indexes **on PostgreSQL only**.
* On SQLite the embedding column is JSON and ANN search falls back to Python
  cosine scoring. That path is a development/test fallback.
* `EMBEDDING_DIMENSIONS` is fixed at `384` by the schema.
* `AUTO_CREATE_TABLES` defaults to `true` (development convenience).

### 1.6 Redis and background workers

**Neither exists.** Evidence:

* `redis`, `celery`, `arq`, `rq`, `dramatiq` are absent from `requirements.txt`.
* `packages/contracts/nexus_contracts/events.py` mentions a broker only in a docstring.
* `services/api-gateway/app/core/middleware.py` notes that counters would move to
  Redis; today the rate limiter is in-process.
* Ingestion and embedding jobs run inline or as an `asyncio` task in the API
  process (`INGESTION_RUN_MODE`, `EMBEDDING_JOB_RUN_MODE`,
  `EMBEDDING_WORKER_CONCURRENCY`).
* `docs/roadmap.md` lists a worker queue as future work.

**Decision: no Redis service and no worker container in Phase 8.** Adding them
would not connect to any code path.

### 1.7 Ollama / local model integration

* `packages/ai-core/nexus_ai_core/providers/ollama.py` — `POST /api/chat`,
  `GET /api/tags`, streaming, retry, timeout, `format: json`.
* `packages/ai-core/nexus_ai_core/embeddings/ollama.py` — `POST /api/embeddings`.
* Defaults: `LLM_PROVIDER=extractive`, `EMBEDDING_PROVIDER=hashing`. So Ollama is
  **optional** and no model is downloaded by the project.
* `KNOWN_LLM_MODELS` in `packages/ai-core/nexus_ai_core/config.py` lists five
  CPU-friendly models with download sizes.
* Constraint: `nomic-embed-text` produces 768 dimensions, and the v1 schema is
  `vector(384)`. Ollama embeddings are therefore **not usable for retrieval in
  v1** without a migration. Ollama is usable for **generation** today.

### 1.8 Evaluation and observability

* Evaluation: `services/evaluation-service/`, `POST /evaluation/compare`,
  datasets in `benchmarks/datasets`, reports in `benchmarks/reports`.
* Observability: `/health`, `/health/live`, `/health/ready`, `/health/components`,
  `/metrics` (Prometheus text), database-backed traces/spans/errors, structured
  JSON logs with redaction, optional in-process OpenTelemetry spans
  (`OTEL_ENABLED`). There is **no** OTLP exporter; `OTEL_ENDPOINT` is parsed but
  not wired to an exporter.

### 1.9 Existing container and CI assets

| File | State before Phase 8 |
| --- | --- |
| `infrastructure/docker/Dockerfile.api` | Single stage, root-installed, `curl` added for the health check, non-root user, `/health/live` health check |
| `infrastructure/docker/Dockerfile.frontend` | Three stages, copies full `node_modules` into the runner and runs `npm run start` |
| `infrastructure/docker/docker-compose.yml` | `db` (pgvector/pgvector:pg16), `api`, `frontend`; inline `alembic upgrade head` in the API command |
| `.dockerignore` | **Missing** |
| `.github/workflows/ci.yml` | Backend (ruff, mypy, bandit, migrations, pytest), frontend (lint, types, tests, build), dependency audit (pip-audit, `npm audit --omit=dev`) |
| `.github/dependabot.yml` | Dependency updates |

### 1.10 Environment files

* `.env.example` (root): 25 groups, ~115 variables, all read by `Settings`.
* `apps/frontend/.env.example`: 3 variables plus the proxy alternative.
* `.gitignore` already excludes `.env`, `.env.*` (except the examples),
  `apps/frontend/.env.local`, `data/`, `*.db`, `node_modules/`, `.next/`.

## 2. Defects found in the pre-existing Docker files

These are real faults, not style notes. They are why the Compose stack could not
have worked before Phase 8.

| # | Defect | Effect |
| --- | --- | --- |
| 1 | `Dockerfile.frontend` copies `/app/public`, and the project has **no** `apps/frontend/public` directory | The image **cannot build** (`COPY failed: not found`) |
| 2 | `Dockerfile.frontend` copies the whole `node_modules` (including dev dependencies) into the runtime stage and runs `npm run start` | Large image, dev toolchain in production, no minimal runtime |
| 3 | Compose runs `alembic upgrade head` with the image `WORKDIR` at `/app/services/api-gateway`, where `alembic.ini` does not exist | The API container fails on start |
| 4 | Frontend has no health check | `depends_on` cannot wait for it |
| 5 | `api` had no `depends_on` health condition beyond the database | Race between migrations and application start |
| 6 | No `.dockerignore` | `.git`, `.venv`, `node_modules` and `data/` enter the build context; slower builds, possible data leak |
| 7 | Compose used `SECRET_KEY: ${SECRET_KEY:?…}` with `ENVIRONMENT: production`, while `.env.example` ships the development secret | `docker compose up` with a copied `.env` fails validation (correctly, but undocumented) |
| 8 | `API_PROXY_TARGET` was not a build argument | The frontend rewrite points at a host that does not exist inside the Compose network |
| 9 | Compose `LLM_BASE_URL` default `http://host.docker.internal:11434` had no `extra_hosts` entry | The host gateway is not resolvable on Linux |

## 3. Dependency map

```mermaid
flowchart TD
    subgraph Browser
        U["Operator browser"]
    end
    U --> WEB["Next.js 3000"]
    WEB -->|"rewrite /api/* → API_PROXY_TARGET"| API["FastAPI 8000 (1 uvicorn worker)"]
    API --> DB[("PostgreSQL 16 + pgvector")]
    API --> FS[("Volume: uploaded documents")]
    API --> CP[("Volume: agent checkpoints (SQLite file)")]
    API -.->|"optional, LLM_PROVIDER=ollama"| OLL["Ollama 11434"]
    API --> BENCH["benchmarks/datasets (baked into image)"]
    subgraph One process
        API --> ID[identity]
        API --> DOC[document]
        API --> ING[ingestion]
        API --> EMB[embedding]
        API --> RET[retrieval]
        API --> GEN[generation]
        API --> ORC[ai-orchestrator]
        API --> AGT[agent]
        API --> EVA[evaluation]
        API --> AUD[audit]
    end
```

## 4. Startup dependencies

1. `db` must be healthy (`pg_isready`).
2. `migrate` must exit `0` (`alembic upgrade head`). It needs `db` only.
3. `api` needs a migrated schema (`AUTO_CREATE_TABLES=false` in containers) and
   therefore starts after `migrate` completes.
4. `frontend` needs `api` healthy, because every page calls the API.
5. `ollama` is independent and optional. Nothing waits for it: a missing model is
   reported per request, not at startup.

## 5. Configuration gaps found

| Gap | Consequence | Phase 8 action |
| --- | --- | --- |
| No `POSTGRES_*` names in `.env.example` | Compose credentials were hard-coded (`nexus/nexus`) | Added a documented Docker-only section |
| `API_PROXY_TARGET` and `NEXT_PUBLIC_API_URL` not build arguments | Broken proxy inside Compose | Both are build arguments now |
| No documented Compose variables at all | Users guessed | `docs/setup/environment-variables.md` marks scope and sensitivity |
| `OTEL_ENDPOINT` unused by the exporter layer | A user could believe a collector is connected | Documented as not wired; no compose service added |
| No health check on the frontend | Weak `depends_on` | Added to the image |
| No lock file | Non-identical rebuilds across time | Strategy documented; ranges kept to stay compatible with the security-audit gate |

## 6. Risks

| Risk | Severity | Note |
| --- | --- | --- |
| One uvicorn worker only | Medium | Rate limiting and background jobs are in-process. `--workers 2` would give each worker its own limiter and job runner. |
| SQLite is the default | Medium | Correct for a laptop; the pgvector path was never executed in the audit environment. |
| `EMBEDDING_DIMENSIONS` frozen at 384 | Medium | A different embedding model needs a new migration and a re-index. |
| Local file storage | Medium | No object-storage adapter; a lost volume loses documents. |
| Development `SECRET_KEY` in `.env.example` | High if deployed | Production validation blocks startup, which is the intended guard. |
| No TLS, no reverse proxy | High in production | Compose publishes plain HTTP on loopback only. |
| Ground-truth gap: Docker never ran here | High for this phase | Every Docker statement in these documents is labelled `not run`. |
| 16 GB RAM, CPU only | Medium | Running PostgreSQL + Next + API + a 3B model at once is tight; guidance in `docs/setup/ollama-setup.md`. |

## 7. Implementation plan (this phase, Prompt 1 only)

1. Rewrite `infrastructure/docker/Dockerfile.api`: multi-stage, virtualenv in a
   builder stage, no compiler in the runtime image, no `curl` (Python health
   check), non-root, exec-form `CMD`, `STOPSIGNAL SIGTERM`, `HEALTHCHECK`.
2. Rewrite `infrastructure/docker/Dockerfile.frontend`: `standalone` output,
   `node server.js`, non-root `node` user, health check, no dev dependencies in
   the runner, optional `dev` stage for hot reload.
3. Add `output: "standalone"` to `apps/frontend/next.config.ts`.
4. Add a root `.dockerignore`.
5. Add a root `docker-compose.yml` with `db`, `migrate`, `api`, `frontend`, an
   optional `ollama` profile, named volumes, a named network, health-gated
   dependencies and loopback-published ports.
6. Add `docker-compose.dev.yml` with source mounts and reload.
7. Extend `.env.example` with the Docker-only variables.
8. Add `scripts/check_infra.py`: static verification that runs without a daemon.
9. Write the Phase 8 documents and the six setup guides.
10. Do **not** add Redis, a worker, a reverse proxy or a Kubernetes manifest:
    none of them connect to existing code.

Out of scope for Prompt 1: the Phase 8 GitHub release, a public deployment, a CI
job that builds images (recorded as a follow-up).
