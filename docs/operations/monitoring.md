# Monitoring

## Probes

| Endpoint | Use |
| --- | --- |
| `/health` | Liveness and component summary |
| `/health/live` | Process alive |
| `/health/ready` | Database and provider readiness; `503` when not ready |
| `/metrics` | Prometheus-format counters |

## Dashboard

**System health** (`/health`) shows the detail in the UI. **Observability**
shows stored telemetry, traces and latency.

## What to watch

* Readiness `503` with `database: down` — stop and inspect the database.
* Rising `error_rate` — inspect the errors list.
* p95 latency growth — inspect slow traces.
* Active alerts — check the rule and threshold.

## External export

OpenTelemetry primitives exist, but no external collector is configured by
default. `otel_enabled` is logged at startup.

## Related

* [Observability architecture](../architecture/observability-architecture.md)
* [Metrics and alerting](../phase-7/metrics-and-alerting.md)
