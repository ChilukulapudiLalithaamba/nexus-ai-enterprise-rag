# Observability architecture

## Components

- `packages/observability`: logging, redaction, correlation IDs, tracing, metrics, error classification, alerting.
- `services/api-gateway/app/application/observability.py`: database-backed traces, spans, metrics, errors, alerts, retention.
- `services/api-gateway/app/api/v1/observability.py`: secured HTTP endpoints.
- `apps/frontend/src/app/(app)/observability/page.tsx`: dashboard.

## Storage

Telemetry is stored in the existing application database. Tables are tenant-scoped and indexed. Retention cleanup is available through `POST /api/v1/observability/cleanup`.

## Default mode

OpenTelemetry tracing is disabled by default (`OTEL_ENABLED=false`). Prometheus metrics are enabled when `prometheus_client` is installed. Logs use JSON by default in non-development environments.
