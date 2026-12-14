# Observability guide

**Observability** (`/observability`) shows stored telemetry.

## Read the page

| Section | Meaning |
| --- | --- |
| Traces | Number of recorded operations |
| Errors | Sanitized error events |
| Active alerts | Threshold alerts |
| Error rate | Errors divided by traces |
| Latency percentiles | p50, p95, p99 and max |
| Recent traces | Operation, status, duration, trace id |

## Use it to

* Confirm that an action was recorded.
* Find a slow operation.
* Check whether an error came from the database, a provider or validation.

## Permissions

The page needs `agent:read`. A workspace must be selected.

## Related

* [Observability feature](../features/observability.md)
* [Monitoring](../operations/monitoring.md)
