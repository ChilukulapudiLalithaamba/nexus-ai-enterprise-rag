"""Observability primitives: logs, correlation IDs, metrics, tracing, errors."""

from nexus_observability.alerting import (
    Alert,
    AlertEvaluator,
    AlertSeverity,
    AlertStatus,
    InMemoryAlertStore,
)
from nexus_observability.correlation import (
    get_correlation_id,
    get_request_id,
    get_trace_id,
    new_request_id,
    new_trace_id,
    sanitize_id,
    set_correlation_id,
    set_request_id,
    set_trace_id,
)
from nexus_observability.error_classification import (
    ErrorCategory,
    classify_exception,
    is_retryable,
    new_error_id,
    safe_error_message,
    to_dict,
)
from nexus_observability.errors import (
    ErrorReporter,
    LoggingErrorReporter,
    NullErrorReporter,
)
from nexus_observability.logging import (
    HumanFormatter,
    JsonFormatter,
    configure_logging,
    get_logger,
    redact,
)
from nexus_observability.metrics import Metrics, NoOpMetrics, PrometheusMetrics
from nexus_observability.tracing import NoOpTracer, Tracer, build_tracer

__all__ = [
    "Alert",
    "AlertEvaluator",
    "AlertSeverity",
    "AlertStatus",
    "ErrorCategory",
    "ErrorReporter",
    "HumanFormatter",
    "InMemoryAlertStore",
    "JsonFormatter",
    "LoggingErrorReporter",
    "Metrics",
    "NoOpMetrics",
    "NoOpTracer",
    "NullErrorReporter",
    "PrometheusMetrics",
    "Tracer",
    "build_tracer",
    "classify_exception",
    "configure_logging",
    "get_correlation_id",
    "get_logger",
    "get_request_id",
    "get_trace_id",
    "is_retryable",
    "new_error_id",
    "new_request_id",
    "new_trace_id",
    "redact",
    "safe_error_message",
    "sanitize_id",
    "set_correlation_id",
    "set_request_id",
    "set_trace_id",
    "to_dict",
]
