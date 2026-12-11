# Distributed tracing

## Abstraction

`nexus_observability.tracing` provides a `Tracer` protocol with `start_span`. `NoOpTracer` is used when tracing is disabled. `OpenTelemetryTracer` wraps an OpenTelemetry tracer when enabled.

## Request lifecycle

`RequestContextMiddleware` binds request, correlation and trace IDs. Each request creates a persisted trace record with status and duration.

## Enabling OpenTelemetry

Set `OTEL_ENABLED=true` and optionally `OTEL_ENDPOINT`. Without an OTLP exporter, spans remain in-process. No external collector is required for tests.
