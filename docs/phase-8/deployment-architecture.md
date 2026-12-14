# Phase 8 — Deployment architecture

This document describes the container architecture of NEXUS AI as the repository
requires it, not as a generic template would. Every service below maps to code
that exists.

## 1. Architecture overview

```mermaid
flowchart TB
    subgraph host["Host machine (Windows 11 / Linux / macOS)"]
        BR["Operator browser"]

        subgraph docker["Docker network: nexus-ai_default (bridge)"]
            WEB["frontend<br/>nexus-web:local<br/>node:22-alpine · port 3000<br/>next standalone, uid 1000"]
            API["api<br/>nexus-api:local<br/>python:3.12-slim · port 8000<br/>uvicorn, 1 worker, uid 10001"]
            MIG["migrate (one-shot)<br/>alembic upgrade head"]
            DB[("db<br/>pgvector/pgvector:pg16<br/>port 5432")]
            OLL["ollama (profile: ollama)<br/>optional · port 11434"]

            V1[("nexus_pgdata<br/>/var/lib/postgresql/data")]
            V2[("nexus_documents<br/>/data/documents")]
            V3[("nexus_agent<br/>/data/agent")]
            V4[("nexus_ollama<br/>/root/.ollama")]
        end

        HOSTOLL["Ollama installed on the host<br/>(recommended on 16 GB CPU machines)"]
    end

    BR -->|"HTTP :3000"| WEB
    WEB -->|"/api/* · /docs · /openapi.json<br/>server-side rewrite"| API
    API -->|"asyncpg SQL + pgvector"| DB
    API --> V2
    API --> V3
    DB --> V1
    API -.->|"LLM_PROVIDER=ollama<br/>host.docker.internal:11434"| HOSTOLL
    API -.->|"LLM_PROVIDER=ollama<br/>http://ollama:11434"| OLL
    OLL --> V4
    MIG -->|"same image, exits 0"| DB
    API -->|"depends_on: migrate completed"| MIG
```

## 2. Component responsibilities

| Component | Image | Responsibility | Scaling today |
| --- | --- | --- | --- |
| `db` | `pgvector/pgvector:pg16` | Schema, tenants, documents metadata, chunks, embeddings (`vector(384)`), audit, traces, approvals | Vertical only |
| `migrate` | `nexus-api:local` | Applies `alembic upgrade head` once, then exits | One-shot, `restart: "no"` |
| `api` | `nexus-api:local` | FastAPI gateway + nine bounded contexts in one process | **One replica** (in-process rate limiter and job runner) |
| `frontend` | `nexus-web:local` | Next.js standalone server; serves pages and proxies `/api/*` | Stateless, could scale |
| `ollama` | `ollama/ollama:latest` | Local generation, optional profile | Optional |

### Why there is no Redis and no worker

`requirements.txt` has no broker client, `INGESTION_RUN_MODE` is `inline` or
`background` (`asyncio` task), and `EMBEDDING_JOB_RUN_MODE` is the same. A Redis
container would have no producer and no consumer. See
`docs/phase-8/phase-8-infrastructure-audit.md` §1.6.

### Why there is no reverse proxy

Two services, one host, loopback ports, no TLS requirement for a local run. A
proxy (Caddy, Traefik, nginx) belongs to a real deployment, where it terminates
TLS and routes hostnames. Adding one now would add a container without a job.
The production section below says what to add when TLS matters.

## 3. Network communication

| From | To | Protocol | Port | Notes |
| --- | --- | --- | --- | --- |
| Browser | `frontend` | HTTP | 3000 (host) | Only published application port besides loopback 8000 |
| `frontend` | `api` | HTTP | 8000 (internal) | `API_PROXY_TARGET=http://api:8000`, resolved by Docker DNS |
| Operator (optional) | `api` | HTTP | 127.0.0.1:8000 | Direct access for `/docs` and `/metrics` on the same machine |
| `api` / `migrate` | `db` | PostgreSQL wire | 5432 (internal) | `pg_isready` health check |
| `api` | `ollama` | HTTP | 11434 (internal) | Only when the profile is enabled |
| `api` | host Ollama | HTTP | 11434 via `host.docker.internal` | `extra_hosts: host.docker.internal:host-gateway` |

Published ports bind to **127.0.0.1** except the frontend, which is published on
all interfaces because a browser on another device may need it. The database is
never published beyond loopback.

The browser never calls the API container directly: `NEXT_PUBLIC_API_URL=/api/v1`
makes the browser use the same origin, the Next.js server rewrites the call, and
no CORS preflight is needed.

## 4. Service dependencies

```mermaid
flowchart LR
    DB["db<br/>health: pg_isready"] -->|service_healthy| MIG["migrate<br/>exit 0"]
    MIG -->|service_completed_successfully| API["api<br/>health: /health/live"]
    API -->|service_healthy| WEB["frontend<br/>health: GET /login"]
```

* `db` health: `pg_isready` every 5 s, 12 retries, 10 s start period.
* `migrate`: no health check, `restart: "no"`, exit code gates the API.
* `api` health: `HEALTHCHECK` in the image, `GET /health/live` (liveness only, so
  a slow database does not restart the container).
* `frontend` health: `HEALTHCHECK` in the image, `GET /login` must return `2xx`.
* Readiness (`/health/ready`, which checks the database) is for load balancers,
  not for container restart loops.

## 5. Persistent storage

| Volume | Mount | Contents | Lost if removed |
| --- | --- | --- | --- |
| `nexus_pgdata` | `db:/var/lib/postgresql/data` | All relational data, embeddings, audit, traces | Everything except uploads |
| `nexus_documents` | `api:/data/documents` | Uploaded files, addressed by SHA-256 path | The bytes behind every document row |
| `nexus_agent` | `api:/data/agent` | `agent_checkpoints.sqlite` (LangGraph state) | Paused research runs |
| `nexus_ollama` | `ollama:/root/.ollama` | Model weights | Re-pull the model |

Backups must cover the database **and** the documents volume: the database stores
paths, not file content.

## 6. Environment configuration

| Source | Read by | Rule |
| --- | --- | --- |
| `.env` (repository root) | `docker compose` for `${VAR}` substitution | Never committed (already in `.gitignore`) |
| `docker-compose.yml` `environment:` | Containers | Explicit list; overrides `.env` for the container |
| `apps/frontend/.env.local` | `next dev` on the host | Never committed |
| `Dockerfile` `ARG` | `next build` | `NEXT_PUBLIC_API_URL`, `API_PROXY_TARGET` |

No secret is written into an image layer: `SECRET_KEY`, `POSTGRES_PASSWORD` and
`LLM_API_KEY` are runtime values only. Build arguments are limited to two
non-secret URLs.

Details of every variable: `docs/setup/environment-variables.md`.

## 7. Health checks

| Endpoint / command | Meaning | Used by |
| --- | --- | --- |
| `GET /health/live` | Process answers. No dependency access. | Docker `HEALTHCHECK`, restart policy |
| `GET /health/ready` | Database reachable; remote LLM/embedding reachable if configured. Returns `503` with a reason. | Load balancer, operator, `docker compose` smoke test |
| `GET /health` | Component snapshot (providers, retrieval backend, features) | Operator |
| `GET /metrics` | Prometheus text | Monitoring |
| `GET /login` on 3000 | Next.js server rendered a page | Docker `HEALTHCHECK` |
| `pg_isready` | PostgreSQL accepts connections | Compose `db` health |
| `GET /api/v1/health` through port 3000 | Frontend → API path works end to end | Phase 8 verification |

## 8. Security boundaries

1. **Public surface**: the Next.js server on 3000. It renders pages and forwards
   `/api/*`. Nothing else is published to the network.
2. **Internal surface**: `api:8000` and `db:5432` are on the `nexus` bridge
   network. The host can reach them on loopback only.
3. **Unauthenticated API routes**: `/health*`, `/metrics`, `/docs` (when
   `DOCS_ENABLED=true`), register, login, token refresh, password reset request.
   Set `DOCS_ENABLED=false` for a deployment that must not publish the schema.
4. **Authentication**: HS256 JWT in `Authorization: Bearer`, Argon2id password
   hashes, rotating refresh tokens stored as hashes, account lockout.
5. **Tenant isolation**: every query is filtered by organization/workspace from
   the token; the API never trusts a client-supplied tenant id.
6. **Upload path**: extension allowlist, size ceiling (`MAX_UPLOAD_BYTES`),
   signature check, SHA-256 dedupe, no path traversal.
7. **Container hardening**: both application images run as a non-root user, with
   no compiler, no shell tooling added beyond the base image, and no secrets in
   layers.
8. **Not provided**: TLS, WAF, SSO, MFA, per-tenant database roles, secret
   manager integration.

## 9. Local development architecture

### 9.1 Without Docker (the documented primary path)

```powershell
python scripts\dev_api.py                 # API on 127.0.0.1:8000, SQLite
cd apps\frontend; npm run dev             # dashboard on localhost:3000
```

SQLite means zero setup, and `AUTO_CREATE_TABLES=true` creates tables on the
first start. This is the path that was executed and verified in Phase 7 and
Phase 8.

### 9.2 With Docker

```powershell
docker compose up --build                 # db + migrate + api + frontend
docker compose -f docker-compose.yml -f docker-compose.dev.yml up
```

The dev override bind-mounts `packages/`, `services/` and `apps/frontend/`,
runs `uvicorn --reload` and `next dev`, and keeps `node_modules` inside the image
through an anonymous volume.

### 9.3 Resource profile

| Mode | Containers | Approximate RAM |
| --- | --- | --- |
| Host-only, SQLite, extractive | none | ~350–600 MB (API + Node) |
| Compose, no Ollama | 4 (db, migrate exits, api, frontend) | ~700 MB–1.1 GB |
| Compose + host Ollama, `llama3.2:3b` | 4 + host process | ~2.5–3.5 GB while generating |
| Compose + containerised Ollama, `llama3.2:3b` | 5 | ~3–4 GB |

Measured values for the host-only mode come from the Phase 7 run in this
environment. Container figures are estimates and are labelled as such.

## 10. Production deployment architecture

Prompt 1 does not deploy anything. This is the shape to follow later.

```mermaid
flowchart LR
    INET["Internet"] --> RP["Reverse proxy / TLS<br/>Caddy or nginx"]
    RP -->|"hostname: app"| WEB["frontend (N replicas)"]
    RP -->|"hostname: api (optional)"| API["api (1 replica today)"]
    WEB --> API
    API --> PG[("Managed PostgreSQL 16<br/>+ pgvector extension")]
    API --> OBJ[("Object storage<br/>for uploads")]
    API -.-> LLM["Hosted or self-hosted LLM"]
    SEC["Secret manager"] -.-> API
    LOG["Log / metrics / trace sink"] -.-> API
```

Required changes before a real deployment, in order:

1. **Object storage adapter** — `LocalFileStorage` is the only backend; a
   container without the documents volume loses uploads.
2. **Single API replica** — the rate limiter and the job runner are in process.
   Either keep one replica or move both to a shared store before scaling.
3. **TLS + proxy** — terminate TLS, forward `X-Forwarded-*` (the image already
   runs uvicorn with `--proxy-headers`), set `TRUSTED_HOSTS` and `CORS_ORIGINS`
   to real hostnames.
4. **Secret manager** — inject `SECRET_KEY`, `POSTGRES_PASSWORD`, `LLM_API_KEY`
   at runtime; never bake them.
5. **`ENVIRONMENT=production`** — this activates the guard that refuses the
   development secret, and `AUTO_CREATE_TABLES` must be `false`.
6. **Backups** — database dump plus object retention. Restore steps:
   `docs/setup/database-setup.md`.
7. **Shared rate limiter and queue** — Redis (or PostgreSQL advisory locks) before
   more than one API replica.
8. **Observability export** — add an OTLP exporter; `OTEL_ENDPOINT` is parsed but
   not connected to one today.

## 11. What this architecture deliberately does not include

| Not included | Reason |
| --- | --- |
| Redis | No code uses it |
| Worker / Celery / arq | No worker process exists |
| Nginx sidecar in Compose | No TLS or hostname routing on a laptop |
| Kubernetes manifests | No orchestration target was requested or tested |
| pgAdmin | Not needed; `psql` inside the container is enough |
| A second API replica | In-process state would break |
