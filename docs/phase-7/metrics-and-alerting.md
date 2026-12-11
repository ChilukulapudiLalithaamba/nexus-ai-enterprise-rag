# Metrics and alerting

## Metrics

Metrics use the shared `Metrics` protocol. Prometheus metrics are available at `/metrics` when installed. Application, RAG, agent and evaluation metrics are recorded as activity occurs.

## Alerting

`AlertEvaluator` provides threshold checks, cooldown periods and deduplication. Alerts are stored in `observability_alerts`. Severity levels are info, warning, error and critical.

## Local development

Alerts are visible through `GET /api/v1/observability/alerts`. No external notification provider is required.
