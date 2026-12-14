# Observability workflow

## Purpose

Show how a slow or failed request is diagnosed.

## Actors and permissions

`agent:read`; administrators for cleanup.

## Preconditions

The API is running and the user has a workspace.

## Steps

1. Open **Observability**.
2. Read trace, error and alert counters.
3. Inspect latency percentiles.
4. Find a slow or failed trace in the table.
5. Use the trace id with `GET /observability/traces/{trace_id}` for spans.

## Internal flow

Middleware writes a trace and span per request. Errors are classified
and sanitized. Queries filter by organization and workspace. Audit events are a
separate table and answer a different question.

## Expected result

A concrete operation, duration, status and error category.

## Common errors

`409 workspace_required`, `403` without permission.

## Related

* [Observability](../features/observability.md)
* [Observability architecture](../architecture/observability-architecture.md)
