"""Metrics abstraction.

Services depend on the :class:`Metrics` protocol, not on Prometheus. A no-op
implementation keeps unit tests free of a global registry.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Protocol

try:  # pragma: no cover - exercised implicitly by the import
    from prometheus_client import (
        CONTENT_TYPE_LATEST,
        CollectorRegistry,
        Counter,
        Gauge,
        Histogram,
        generate_latest,
    )

    PROMETHEUS_AVAILABLE = True
except ImportError:  # pragma: no cover
    PROMETHEUS_AVAILABLE = False
    CONTENT_TYPE_LATEST = "text/plain; version=0.0.4; charset=utf-8"


class Metrics(Protocol):
    def increment(self, name: str, labels: dict[str, str] | None = None, value: float = 1.0): ...

    def observe(self, name: str, value: float, labels: dict[str, str] | None = None): ...

    def set_gauge(self, name: str, value: float, labels: dict[str, str] | None = None): ...

    @contextmanager
    def timer(self, name: str, labels: dict[str, str] | None = None) -> Iterator[None]: ...


class NoOpMetrics:
    """Metrics implementation that discards everything."""

    def increment(self, name: str, labels: dict[str, str] | None = None, value: float = 1.0) -> None:
        return None

    def observe(self, name: str, value: float, labels: dict[str, str] | None = None) -> None:
        return None

    def set_gauge(self, name: str, value: float, labels: dict[str, str] | None = None) -> None:
        return None

    @contextmanager
    def timer(self, name: str, labels: dict[str, str] | None = None) -> Iterator[None]:
        yield


class PrometheusMetrics:
    """Prometheus-backed metrics with lazily created instruments."""

    def __init__(self, namespace: str = "nexus") -> None:
        if not PROMETHEUS_AVAILABLE:
            raise RuntimeError("prometheus_client is not installed")
        self.namespace = namespace
        self.registry = CollectorRegistry()
        self._instruments: dict[str, Any] = {}

    def _counter(self, name: str, labels: tuple[str, ...]) -> Any:
        key = f"counter:{name}"
        if key not in self._instruments:
            self._instruments[key] = Counter(
                name, f"Counter {name}", labels or (), namespace=self.namespace,
                registry=self.registry,
            )
        return self._instruments[key]

    def _histogram(self, name: str, labels: tuple[str, ...]) -> Any:
        key = f"histogram:{name}"
        if key not in self._instruments:
            self._instruments[key] = Histogram(
                name,
                f"Histogram {name}",
                labels or (),
                namespace=self.namespace,
                registry=self.registry,
            )
        return self._instruments[key]

    def _gauge(self, name: str, labels: tuple[str, ...]) -> Any:
        key = f"gauge:{name}"
        if key not in self._instruments:
            self._instruments[key] = Gauge(
                name, f"Gauge {name}", labels or (), namespace=self.namespace,
                registry=self.registry,
            )
        return self._instruments[key]

    def increment(self, name: str, labels: dict[str, str] | None = None, value: float = 1.0) -> None:
        counter = self._counter(name, tuple(sorted((labels or {}).keys())))
        instrument = counter.labels(**labels) if labels else counter
        instrument.inc(value)

    def observe(self, name: str, value: float, labels: dict[str, str] | None = None) -> None:
        histogram = self._histogram(name, tuple(sorted((labels or {}).keys())))
        instrument = histogram.labels(**labels) if labels else histogram
        instrument.observe(value)

    def set_gauge(self, name: str, value: float, labels: dict[str, str] | None = None) -> None:
        gauge = self._gauge(name, tuple(sorted((labels or {}).keys())))
        instrument = gauge.labels(**labels) if labels else gauge
        instrument.set(value)

    @contextmanager
    def timer(self, name: str, labels: dict[str, str] | None = None) -> Iterator[None]:
        started = time.perf_counter()
        try:
            yield
        finally:
            self.observe(name, time.perf_counter() - started, labels)

    def render(self) -> tuple[bytes, str]:
        return generate_latest(self.registry), CONTENT_TYPE_LATEST


__all__ = [
    "PROMETHEUS_AVAILABLE",
    "Metrics",
    "NoOpMetrics",
    "PrometheusMetrics",
]
