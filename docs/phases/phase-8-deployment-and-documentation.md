# Phase 8 — Deployment, verification and documentation

## Objective

Make the project reproducible for a new developer and honest about what is and is
not verified.

## Problem being solved

A working codebase that cannot be installed, configured or trusted is not
finished. Phase 8 added local setup, configuration reference, environment
validation, release verification and this documentation system.

## Features implemented

* Dockerfiles and Compose files for an optional container path (not executed).
* `.dockerignore` and `.env.example` alignment with real settings.
* `scripts/check_infra.py` static infrastructure checks (97 checks).
* Setup guides for Windows, database, Ollama, environment and troubleshooting.
* Deployment architecture notes.
* Phase 8 verification report with PASS / FAIL / NOT VERIFIED results.
* Final engineering verification (Prompt 2 of Phase 8).
* Documentation system: README, architecture, phases, features, workflows, API,
  setup, user guide, operations, testing and releases.
* Safe demo seeder with random credentials and a production guard.
* Sample documents and a question bank.
* Documentation link checker.

## Architecture and components

No new runtime context. Phase 8 changes are configuration, scripts, Docker assets
and documentation. The application architecture is unchanged from Phase 7.

## Backend implementation

`scripts/check_infra.py` validates files, Compose services, env consistency and
documentation claims. `scripts/seed_demo.py` generates credentials, refuses
production, and writes a Git-ignored credentials file. `scripts/check_docs_links.py`
validates internal Markdown links.

## Frontend implementation

No functional change in Phase 8. The dashboard documented here is the Phase 6/7
code with the integration fixes from the final completion pass.

## Database models and migrations

No new migration in Phase 8. The schema stays at `0010`.

## APIs involved

No new endpoint. Documentation describes the existing v1 API.

## Security and permissions

Setup guidance: strong `SECRET_KEY`, disabled `AUTO_CREATE_TABLES`, restricted
CORS and trusted hosts, no committed secrets, demo seeding refused in production.

## Dependencies

No new runtime dependency. `pyyaml` was added to development requirements so the
infrastructure checker runs after a clean install.

## User-facing functionality

Installable local system and complete documentation.

## Input and output

Input: configuration and commands. Output: a running system, verified checks and
documentation.

## How the feature connects to later phases

Phase 8 is the final phase of this repository's plan.

## How to run or test it

```powershell
python scripts\check_infra.py
python scripts\check_docs_links.py
python -m pytest -q
```

## Verification status

Verified on SQLite: 315 tests pass, Ruff/Mypy/Bandit/pip-audit pass, frontend
lint/typecheck/6 tests/build pass, local API and browser workflows pass.
PostgreSQL, Ollama and Docker are **not verified**.

## Known limitations

Docker and cloud deployment were not executed. PostgreSQL + pgvector and a real
LLM were not executed.

## Related

* [Phase 8 release](../releases/phase-8-release.md)
* [Final engineering verification](../releases/final-engineering-verification.md)
* [Windows installation](../setup/windows-installation.md)
