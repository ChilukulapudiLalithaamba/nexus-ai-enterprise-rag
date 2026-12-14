# Phase 1 — Foundation

## Objective

Create a runnable modular monolith with a clean package layout, a database
schema, health endpoints and a working dashboard, so later phases add behaviour
instead of restructuring the project.

## Problem being solved

Document-AI demos usually start as a single script. That cannot support access
control, background ingestion, migrations or tests. Phase 1 established the
boundaries and the engineering rules first.

## Features implemented

* FastAPI gateway with routers, middleware, error envelope and OpenAPI.
* Shared packages: `common`, `contracts`, `security`, `observability`, `ai-core`.
* Service skeletons with application and infrastructure layers.
* SQLAlchemy models, Alembic environment and the initial migration.
* Health, liveness, readiness and metrics endpoints.
* Dockerfiles and Compose files (never executed).
* Initial Next.js dashboard shell.

## Architecture and components

One process composes the contexts. `app/core/container.py` wires services to a
shared database, storage, provider registry and metrics object. Services never
import each other's internals.

## Backend implementation

`services/api-gateway/app/main.py` builds the app, registers middleware and
routers, and installs error handlers. `packages/common` holds enums, responses,
pagination, time and database base classes. `packages/contracts` holds Pydantic
request and response models.

## Frontend implementation

The App Router shell with a login page, dashboard layout, navigation and a
Tailwind theme. The typed API client and the auth provider were added in this
phase and extended later.

## Database models and migrations

Migration `0001_initial_schema.py` creates the core tables: users,
organizations, workspaces, memberships, refresh tokens, documents, document
versions, chunks, ingestion jobs, events, conversations, messages, citations,
agent tables, evaluation tables and audit events. Later migrations add columns
and tables; none rewrite the core.

## APIs involved

`/health`, `/health/live`, `/health/ready`, `/metrics`, `/openapi.json` and the
first service routes.

## Security and permissions

JWT verification and tenant resolution existed from the start, so every later
route uses the same identity path.

## Dependencies

FastAPI, Pydantic, SQLAlchemy, Alembic, aiosqlite, PyJWT, Argon2, PyMuPDF,
pandas, Next.js, React, Tailwind.

## User-facing functionality

Login, the dashboard shell and a health page.

## Input and output

Input: HTTP requests with JSON or multipart bodies. Output: the standard
`{"success": ...}` envelope, or `/health` probes without an envelope.

## How the feature connects to later phases

Every later service is a package that the container already knows how to build.
The schema in `0001` is the base for all subsequent migrations.

## How to run or test it

```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest -q
python scripts\dev_api.py
```

## Verification status

Implemented and covered by the current test suite (315 tests pass). The original
Phase 1 acceptance evidence is not stored in this repository; treat early
historical details as not independently verified.

## Known limitations

The initial frontend was thin. Docker was never executed.

## Related

* [System architecture](../architecture/system-architecture.md)
* [Phase 2](phase-2-security-and-multitenancy.md)
