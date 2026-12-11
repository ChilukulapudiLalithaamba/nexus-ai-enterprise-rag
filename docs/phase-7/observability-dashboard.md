# Observability dashboard

## Frontend

The `/observability` page shows system health, latency percentiles, metric counters, recent traces, recent errors and active alerts. It uses real API data and shows loading, empty and error states.

## Filters

Trace and error lists support pagination and optional filters for service, operation, status, category, date range and correlation ID.

## Trace detail

`GET /api/v1/observability/traces/{trace_id}` returns trace metadata and span records.
