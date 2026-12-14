# Phase 8 / Prompt 1 — completion report

Date: 2026-12-12
Scope: Dockerization, local environment, infrastructure configuration and
deployment foundation. No GitHub release, no deployment.

## 1. Environment used for verification

| Item | Value |
| --- | --- |
| Operating system | Linux container (not the Windows host `D:\Projects\NexusAI`) |
| Python | 3.12.3 (`.venv` from `requirements-dev.txt`) |
| Node.js / npm | 24.22.1 / 11.19.1 (`node_modules` from `npm ci`) |
| Docker | **Not installed** (`docker: command not found`) — no image was built, no container was run |
| PostgreSQL | Not available — the pgvector path was not executed |
| Ollama | Not installed — no model was downloaded |

Consequence: every Docker, PostgreSQL and Ollama command in this phase is
documented but **unverified**, and is labelled `[not run]` in the guides. Only the
items listed in §4 were executed.

## 2. Repository audit

See `docs/phase-8/phase-8-infrastructure-audit.md`.

Headline findings:

* One FastAPI process (modular monolith, nine bounded contexts), one Next.js app.
* 10 Alembic migrations, single head `0010`; `vector(384)` on PostgreSQL only.
* **No Redis and no worker process exist**, so the Compose stack has none.
* Ollama is optional; the default providers are `extractive` and `hashing`.
* Nine real defects were found in the pre-existing Docker files, including a
  frontend `COPY` of a directory that does not exist (the image could not build)
  and migrations run from a directory without `alembic.ini`.

## 3. Architecture

See `docs/phase-8/deployment-architecture.md`.

`db` (pgvector/pg16) → `migrate` (one-shot) → `api` (uvicorn, 1 worker) →
`frontend` (Next standalone), plus an optional `ollama` profile. One bridge
network, four named volumes, loopback-published database and API ports.

## 4. What was executed and what it returned

| Check | Command | Result |
| --- | --- | --- |
| Compose and Dockerfile static checks | `.venv/bin/python scripts/check_infra.py` | **97 checks, 0 failed** |
| Frontend production build with `output: "standalone"` | `next build` (env: `NEXT_PUBLIC_API_URL=/api/v1`, `API_PROXY_TARGET=http://127.0.0.1:8000`) | Success; every route generated; `.next/standalone/server.js` produced |
| Frontend standalone runtime, as the image runs it | `cp -a .next/standalone /tmp/runner`, copy `.next/static`, `node server.js` on port 3100 | `GET /login` → **200**, `GET /api/v1/health` through the rewrite → **200** (JSON from the API), `GET /docs` → **200** |
| API health after the frontend changes | `GET http://127.0.0.1:8000/health/ready` | `200`, database `up`, providers `up` |
| Development servers | `scripts/dev_api.py` on 8000, `npm run dev` on 3000 | Both listening; `/login` → 200 |
| `.dockerignore` content check | part of `check_infra.py` | Excludes `.env`, `.venv`, `node_modules`, `data` |
| Every `${VAR}` in Compose documented | part of `check_infra.py` | All documented in `.env.example` or `apps/frontend/.env.example` |
| Every `COPY` source exists | part of `check_infra.py` | All present (this is the check that the old frontend Dockerfile would have failed) |

**Not executed:** `docker build`, `docker compose config`, `docker compose up`,
`pg_isready`, migrations against PostgreSQL, Ollama install and inference, and
persistent-volume behaviour across restarts. Do not claim these pass.

## 5. Files created or modified

### Created

| File | Purpose |
| --- | --- |
| `docker-compose.yml` | Base stack: db, migrate, api, frontend, optional ollama |
| `docker-compose.dev.yml` | Development override: bind mounts, reload, readable logs |
| `.dockerignore` | Build-context filter |
| `scripts/check_infra.py` | Static infrastructure checks (no daemon needed) |
| `docs/phase-8/phase-8-infrastructure-audit.md` | Audit, dependency map, risks, plan |
| `docs/phase-8/deployment-architecture.md` | Architecture, network, storage, security, production path |
| `docs/setup/windows-local-setup.md` | PowerShell walkthrough |
| `docs/setup/docker-setup.md` | Docker Desktop and Compose walkthrough |
| `docs/setup/environment-variables.md` | Every variable, with scope and sensitivity |
| `docs/setup/database-setup.md` | SQLite, PostgreSQL, pgvector, migrations, backup/restore |
| `docs/setup/ollama-setup.md` | Optional local model, sizes, failure modes |
| `docs/setup/troubleshooting.md` | Symptom → cause → fix |
| `docs/releases/phase-8-prompt-1-report.md` | This report |

### Modified

| File | Change |
| --- | --- |
| `infrastructure/docker/Dockerfile.api` | Multi-stage virtualenv build, no compiler or `curl` in the runtime image, non-root uid 10001, Python health check on `/health/live`, `STOPSIGNAL SIGTERM`, exec-form `CMD`, `--proxy-headers` |
| `infrastructure/docker/Dockerfile.frontend` | Added a `dev` stage; builder runs `next build` with standalone output; runner is `node:22-alpine` with only `server.js` and `.next/static`, non-root `node` user, capacity health check on `/login`, `STOPSIGNAL SIGTERM` |
| `apps/frontend/next.config.ts` | Added `output: "standalone"` |
| `.env.example` | Added a documented Docker Compose section (`POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`) |
| `README.md` | Added a pointer to the Phase 8 documents |

Unchanged on purpose: `infrastructure/docker/docker-compose.yml` (kept for
history, superseded by the root file), `.github/workflows/ci.yml` (no image
build job was added), `requirements.txt` (range pinning kept).

## 6. Database status

* Development database `data/nexus.db` unchanged: Alembic `0010`, no schema
  change, no data deleted.
* No migration was added or modified. `alembic check` reports no differences
  (verified in the previous phase and re-used here).
* PostgreSQL/pgvector: not executed. Migration `0001`/`0004` create the extension
  and the `vector(384)` column themselves, which is why the Compose stack needs no
  init SQL script.

## 7. Backend and frontend startup status

| Service | Status in this environment |
| --- | --- |
| API (`scripts/dev_api.py`, port 8000) | Running; `/health` and `/health/ready` return 200 |
| Frontend (`npm run dev`, port 3000) | Running; `/login` returns 200 |
| Frontend standalone (`node server.js`, port 3100) | Verified; returns 200 and proxies to the API |
| Compose stack | **Not started** — Docker is unavailable |

Local URLs verified here: `http://127.0.0.1:8000/health`, `/health/ready`,
`/docs`, `http://localhost:3000/login`, `http://localhost:3000/api/v1/health`.
These are local URLs on the machine that ran the check, not public links.

## 8. Resource requirements

| Mode | RAM (API + UI only, measured in Phase 7) | Note |
| --- | --- | --- |
| Host, SQLite, extractive | ~350–600 MB | Verified working configuration |
| Compose without Ollama | ~700 MB–1.1 GB (estimate) | 4 containers, one exits after migrations |
| Compose + host Ollama, `llama3.2:3b` | ~2.5–3.5 GB (estimate) | Do not also run a 7B model |

Image sizes are estimates until the builds are run: about 900 MB for the API
(image plus Python dependencies) and about 250 MB for the frontend.

## 9. Known limitations

1. **Docker was never executed.** Builds, Compose validation, health checks,
   volume persistence, restart behaviour and shutdown are unverified. `docker
   compose config --quiet` and `docker compose build` are the first things to run
   on a machine with Docker.
2. PostgreSQL + pgvector was not executed; the pgvector path has never run in any
   audit environment.
3. Ollama was not executed; no model was downloaded. The provider is covered by
   mocked HTTP tests only.
4. One API replica only: the rate limiter, ingestion runner and job runner are
   in-process.
5. No reverse proxy, TLS, Redis, worker, object storage or Kubernetes manifests
   exist. Reasons are in the architecture document.
6. `requirements.txt` uses ranges, not hashes, so a rebuild months later may
   resolve different patch versions. `npm ci` is reproducible.
7. `REQUEST_TIMEOUT_SECONDS` is defined but unread; `OTEL_ENDPOINT` is logged but
   no exporter uses it.
8. No CI job builds the images yet. Recommended follow-up: a `docker` job in
   `.github/workflows/ci.yml` that runs `docker compose build` and a smoke test.

## 10. Next steps (Prompt 2 and later, not done here)

1. Run the stack on a machine with Docker and record real build logs and
   `docker compose ps` output.
2. Add a CI job that builds both images and runs `docker compose config`.
3. Run the migrations against PostgreSQL and confirm the HNSW index exists.
4. Add an object-storage adapter before any real deployment.
5. Replace the in-process rate limiter and job runner before scaling the API.
