# Observability current state

## Existing telemetry

- Structured JSON logging in `packages/observability/nexus_observability/logging.py` with redaction.
- Correlation and request IDs in `packages/observability/nexus_observability/correlation.py`, bound by `RequestContextMiddleware`.
- Metrics abstraction in `packages/observability/nexus_observability/metrics.py` with no-op and Prometheus implementations.
- Tracing abstraction in `packages/observability/nexus_observability/tracing.py` over OpenTelemetry, disabled by default.
- Error reporting interface in `packages/observability/nexus_observability/errors.py`.
- API endpoints `/observability/health` and `/observability/metrics` in `services/api-gateway/app/api/v1/observability.py`.
- `ObservabilityService` in `services/api-gateway/app/application/observability.py` returns database health and tenant-scoped counters.
- Frontend analytics page calls observability metrics.

## Missing telemetry

- No persisted trace or span storage.
- No error event storage or classification persistence.
- No alert history storage.
- No time-series metric storage.
- No request lifecycle trace records beyond in-process spans.
- No frontend trace detail or observability dashboard.
- No retention cleanup for telemetry.

## Duplicate instrumentation

- HTTP request counters and durations are recorded in `RequestContextMiddleware`.
- Some services record their own metrics; names are not centrally documented. Avoid duplicate counters by reusing the shared `Metrics` protocol.

## Sensitive data risks

- Logs must not include passwords, tokens, API keys, secrets, full document text or unredacted prompts.
- Trace metadata must store only safe identifiers and summaries.
- Error messages must be sanitized before persistence.

## Integration points

- `RequestContextMiddleware` for request lifecycle.
- `Container` for service wiring.
- `ObservabilityService` for API responses.
- Database models and migrations for storage.
- Frontend API client and pages.

## Implementation plan

1. Add reusable error classification, alerting and trace context helpers.
2. Add database-backed observability tables with tenant isolation and indexes.
3. Extend `ObservabilityService` with traces, spans, metrics time series, errors, alerts, summary and cleanup.
4. Add secured API endpoints.
5. Instrument request lifecycle in middleware.
6. Add frontend observability dashboard and trace detail.
7. Add documentation and tests.
8. Keep the default stack lightweight and local.
