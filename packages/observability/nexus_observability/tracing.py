"""Tracing abstraction over OpenTelemetry.

Spans are no-ops unless ``OTEL_ENABLED=true``. The API is deliberately small so
a service can be instrumented without importing OpenTelemetry directly.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Protocol

from nexus_observability.logging import get_logger

logger = get_logger(__name__)


class Span(Protocol):
    def set_attribute(self, key: str, value: Any) -> None: ...
    def record_exception(self, exc: BaseException) -> None: ...


class _NullSpan:
    def set_attribute(self, key: str, value: Any) -> None:
        return None

    def record_exception(self, exc: BaseException) -> None:
        return None


class Tracer(Protocol):
    @contextmanager
    def start_span(
        self, name: str, attributes: dict[str, Any] | None = None
    ) -> Iterator[Span]: ...


class NoOpTracer:
    def __init__(self) -> None:
        self._span = _NullSpan()

    @contextmanager
    def start_span(self, name: str, attributes: dict[str, Any] | None = None) -> Iterator[Span]:
        yield self._span


class OpenTelemetryTracer:
    """Thin wrapper around an OpenTelemetry ``Tracer``."""

    def __init__(self, tracer: Any) -> None:
        self._tracer = tracer

    @contextmanager
    def start_span(self, name: str, attributes: dict[str, Any] | None = None) -> Iterator[Span]:
        with self._tracer.start_as_current_span(name) as span:
            for key, value in (attributes or {}).items():
                if value is not None:
                    span.set_attribute(key, value)
            try:
                yield span
            except Exception as exc:
                span.record_exception(exc)
                raise


def build_tracer(
    *, service_name: str, enabled: bool = False, endpoint: str | None = None
) -> Tracer:
    """Return an OpenTelemetry tracer when enabled, otherwise a no-op tracer.

    Exporting requires ``opentelemetry-exporter-otlp`` which is intentionally
    not installed by default. Without an exporter the SDK still creates spans
    inside the process for local inspection.
    """
    if not enabled:
        return NoOpTracer()
    try:
        from opentelemetry import trace as otel_trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider

        provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
        otel_trace.set_tracer_provider(provider)
        logger.info("OpenTelemetry tracing enabled", extra={"endpoint": endpoint or "in-process"})
        return OpenTelemetryTracer(otel_trace.get_tracer(service_name))
    except ImportError:
        logger.warning("OpenTelemetry SDK is not installed; tracing disabled")
        return NoOpTracer()


__all__ = [
    "NoOpTracer",
    "OpenTelemetryTracer",
    "Span",
    "Tracer",
    "build_tracer",
]
