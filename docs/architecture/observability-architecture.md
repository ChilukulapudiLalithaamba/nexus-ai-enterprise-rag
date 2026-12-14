# Observability architecture

Four different things are stored, and they answer different questions.

| Signal | Table(s) | Question it answers |
| --- | --- | --- |
| Trace and span | `observability_traces`, `observability_spans` | What happened in this request, and how slow was each step? |
| Metric event | `observability_metrics` | How many requests, errors, approvals, feedback items? |
| Error | `observability_errors` | What failed, in which category, and can it be retried? |
| Alert | `observability_alerts` | Which threshold is breached? |
| Audit event | `audit_events` | Who did what, with which outcome? |

## Flow

```mermaid
flowchart LR
    R["HTTP request"] --> M["RequestContextMiddleware"]
    M --> T["Trace + span"]
    T --> DB[("Telemetry tables")]
    E["Service error"] --> O["Observability service"]
    O --> DB
    DB --> Q["Tenant-scoped queries"]
    Q --> UI["Observability dashboard"]
```

## Data handling

* Logs are structured JSON with request, correlation and trace ids.
* Passwords, tokens and secrets are redacted before logging.
* Trace operations and summaries never contain document text or prompts.
* Error messages are replaced with a category-based generic message before
  storage.
* Queries always include the caller's organization and workspace.

## Endpoints

`/observability/health`, `/metrics`, `/metrics/timeseries`, `/traces`,
`/traces/{trace_id}`, `/errors`, `/alerts`, `/summary` and `/cleanup` (admin).
The gateway also exposes `/health`, `/health/ready` and `/metrics`.

## Related

* [Observability deep dive](../phase-7/observability-architecture.md)
* [Logging and redaction](../phase-7/logging-and-redaction.md)
* [Metrics and alerting](../phase-7/metrics-and-alerting.md)
* [Observability guide](../user-guide/observability-guide.md)
