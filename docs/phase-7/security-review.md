# Security Review

Date: 2026-12-11
Scope: Phases 1-7 backend, frontend API client, database migrations, CI

## Method

This review used static inspection, existing security tests, dependency/tool checks and code-level verification. No external penetration test was performed. The application is **not** claimed to be penetration-tested.

## Controls Verified

### Authentication and authorization

- Passwords are hashed with Argon2id.
- JWT access tokens use a short lifetime; refresh tokens rotate and reuse detection is implemented.
- Sensitive endpoints require authentication and tenant resolution.
- RBAC permission checks exist for administrative and agent actions.
- Unauthorized page/data access is blocked by API dependencies.

Evidence:

- `tests/integration/test_auth_api.py`
- `tests/integration/test_auth_phase2.py`
- `tests/integration/test_phase2_management.py`

### Tenant isolation

- Retrieval filters cannot reach another tenant's documents.
- Parent expansion stays inside the requesting tenant.
- Feedback cannot attach to another tenant's chunks or documents.
- Quality metrics are tenant-scoped.
- Observability queries are tenant-scoped.

Evidence:

- `tests/integration/test_retrieval_security.py`
- Observability service query filters by `TenantContext`

### Document security

- File size limits are enforced.
- Extension allowlist and MIME checks are enforced.
- Magic-byte/signature checks are enforced for PDF and Office formats.
- Zip archives are checked for expected members and zip-bomb ratios.
- Filenames are reduced to safe names.
- Storage keys are validated against traversal and unsafe segments.
- Local storage paths are not returned in API responses.

Evidence:

- `services/document-service/document_service/application/validation.py`
- `services/document-service/document_service/infrastructure/storage.py`
- `tests/integration/test_documents_and_rag.py`

### RAG security

- Retrieved documents are treated as data, not instructions.
- Prompt injection markers in retrieved text produce `prompt_injection_attempt_in_sources`.
- Answers remain cited and do not expose system prompts or secrets.
- Cross-tenant retrieval is blocked by tenant filters.

Evidence:

- `tests/integration/test_rag_engine.py::test_prompt_injection_inside_document_is_treated_as_data`

### Agent security

- Agent execution has maximum step and iteration limits.
- Configured high-impact actions require human approval.
- Approval endpoints enforce permission and ownership checks.
- Duplicate action execution is blocked by approval state checks.
- Execution timeout settings exist.

Evidence:

- `tests/integration/test_agents_api.py`

### API security

- Inputs are validated with Pydantic schemas.
- Request body size limits are enforced.
- Rate limiting is available (in-process).
- CORS origins are configured explicitly.
- Security headers are set (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cross-Origin-Opener-Policy`).
- Secrets are loaded from environment variables.
- Production errors are not verbose by default.

Evidence:

- `services/api-gateway/app/core/middleware.py`
- `services/api-gateway/app/core/config.py`

## Findings and Fixes

### Fixed in this phase

1. **In-process development server could not start.**
   `scripts/dev_api.py` omitted `services/embedding-service` from `MODULE_ROOTS`.
   Fix: added the missing module root.

2. **Migration metadata was incomplete.**
   Phase 7 telemetry tables were not represented in Alembic migrations.
   Fix: added migration `0010` and aligned model indexes.

3. **Silent telemetry persistence failures.**
   Best-effort persistence used `except Exception: pass`.
   Fix: changed to debug logging.

4. **Lint/type inconsistencies in new Phase 7 code.**
   Fixed unused imports, sorting, UTC alias usage and SQLAlchemy typing.

### Residual risks

- Rate limiting is in-process and not distributed.
- No email delivery, SSO, MFA or object storage adapter is implemented.
- External services (PostgreSQL, Ollama, OCR, LangGraph) were not verified in this environment.
- Browser-based security behavior was not exercised.
- No formal penetration test was conducted.

## Security Test Matrix

| Area | Test method | Result |
| --- | --- | --- |
| Unauthenticated access | API tests | Pass |
| RBAC | API tests | Pass |
| Tenant isolation | Integration tests | Pass |
| SQL injection | Retrieval security tests | Pass |
| Upload validation | Document tests | Pass |
| Path traversal | Storage/upload tests | Pass |
| Prompt injection | RAG tests | Pass |
| Agent limits | Agent tests | Pass |
| Approval bypass | Agent tests | Pass |