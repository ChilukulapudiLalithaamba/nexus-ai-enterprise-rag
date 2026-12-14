# Phase 8 release — deployment, verification and documentation

Date: 2026-12-14
Status: complete for documentation and local verification. Docker, PostgreSQL and
cloud deployment remain **not verified**.

## Phase 8 objectives

1. Make local installation reproducible without Docker.
2. Validate configuration, environment and migration consistency.
3. Provide complete user, operator and developer documentation.
4. Record honest verification results.
5. Provide a safe demo data path.

## Implemented work

* Dockerfiles, Compose files, `.dockerignore` and environment alignment.
* `scripts/check_infra.py` static infrastructure checks.
* Setup guides: Windows, database, Ollama, environment, troubleshooting.
* Deployment architecture notes.
* Phase 8 infrastructure verification report.
* Final engineering verification (testing, security, end-to-end).
* Documentation system: root README, documentation index, architecture, phases,
  features, workflows, API, setup, user guide, operations, testing, releases,
  glossary.
* Safe demo seeder with random credentials and a production guard.
* Eight synthetic sample documents and a 34-question bank.
* `scripts/check_docs_links.py` internal link checker.

## Documentation deliverables

| Area | Count |
| --- | --- |
| Architecture pages | 10 |
| Phase pages | 8 |
| Feature pages | 31 + index |
| Workflow pages | 16 + index |
| API pages | 12 |
| Setup pages | 9 (including three pre-existing guides) |
| User guide pages | 11 |
| Operations pages | 6 |
| Testing pages | 6 |
| Release and verification records | 5 |
| Sample documents | 8 |
| Question bank | 34 questions |

## Actual test results

| Check | Result |
| --- | --- |
| Backend tests | 315 passed |
| Ruff | Pass after fixing two findings |
| Mypy | 177 files, no issues |
| Bandit (`-ll`) | No findings |
| pip-audit | No known vulnerabilities |
| Frontend lint | 0 errors, 4 warnings |
| Frontend typecheck | Pass |
| Frontend unit tests | 6 passed |
| Frontend production build | Pass |
| Alembic current/check | `0010 (head)`, no drift |
| Migration round trip (SQLite copy) | Pass |
| API end-to-end checks | 27 of 27 passed |
| Browser workflows | Pass (login, upload, chat citation, abstention, evaluation, observability, settings) |
| Documentation links | Validated in this release |

## Local setup (summary)

```powershell
cd D:\Projects\nexus-ai-enterprise-rag
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
python -m alembic upgrade head
cd apps\frontend; npm ci; cd ..\..
python scripts\dev_api.py        # terminal 1
cd apps\frontend; npm run dev     # terminal 2
```

Full guide: [Windows installation](../setup/windows-installation.md).

## Known limitations

* PostgreSQL + pgvector code exists but was not executed.
* Ollama and real model inference were not executed.
* OCR, cross-encoder reranking and LangGraph runtime were not executed.
* Model-based evaluation is not implemented.
* Docker and cloud deployment were not executed.
* No browser automation suite is included.
* SSO, MFA, SCIM, billing and API keys are not implemented.

## Docker

**NOT VERIFIED.** Docker was not installed or used. Do not treat Compose or the
Dockerfiles as tested.

## PostgreSQL + pgvector

**NOT VERIFIED.** No PostgreSQL server or pgvector extension was available. The
SQLite path is the only executed database.

## Ollama

**NOT VERIFIED.** Ollama was absent. Graceful failure with
`LLM_PROVIDER=ollama` was verified: readiness reported the provider down and the
rest of the application stayed available.

## Cloud deployment

**NOT VERIFIED.** No cloud deployment was performed and no uptime or scaling
claim is made.

## Final release checklist

* [x] Root README rewritten and linked
* [x] Documentation index and glossary
* [x] Architecture pages
* [x] Phase 1–8 pages
* [x] Feature pages with the fifteen-section template
* [x] Workflow pages
* [x] API pages
* [x] Setup, user guide, operations and testing pages
* [x] Safe demo seeding
* [x] Sample documents and question bank
* [x] Internal link check
* [x] Backend, frontend and security checks re-run
* [ ] PostgreSQL + pgvector executed (not possible here)
* [ ] Ollama inference executed (not installed)
* [ ] Docker or cloud deployment executed (not used)

## Related

* [Final engineering verification](final-engineering-verification.md)
* [Phase 8 history](../phases/phase-8-deployment-and-documentation.md)
* [Deployment overview](../operations/deployment-overview.md)
