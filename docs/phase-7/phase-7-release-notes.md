# Phase 7 Release Notes

## Summary

Phase 7 adds AI evaluation and enterprise observability to NEXUS AI. It also closes migration, static-analysis and development-server gaps found during the final audit.

## Added

- Deterministic citation, agent and approval evaluators.
- Aggregate evaluation metrics and agent-run evaluation endpoints.
- Database-backed observability telemetry: traces, spans, metrics, errors and alerts.
- Request tracing and tenant context in middleware.
- Error classification and lightweight alerting.
- Frontend evaluation and observability dashboards.
- Phase 7 documentation and acceptance matrix.
- Alembic migration `0010` for observability telemetry tables.

## Changed

- `scripts/dev_api.py` now includes the embedding service module root.
- Observability persistence failures are logged at debug level instead of ignored silently.
- Ruff, Mypy and import-order issues in new Phase 7 code were fixed.
- Model metadata indexes were aligned with migrations.

## Verified

- Backend: 315 tests passed.
- Ruff: all checks passed.
- Mypy: success across 177 source files.
- Bandit: no findings.
- Frontend lint: 0 errors, 4 warnings.
- Frontend typecheck: passed.
- Frontend tests: 6 passed.
- Frontend build: passed.
- Alembic: upgrade, check and downgrade passed.

## Known Limitations

- Browser workflows were not verified.
- PostgreSQL/pgvector, Ollama, OCR and LangGraph paths were not verified.
- No external penetration test was performed.
- Model-based evaluation is not implemented.