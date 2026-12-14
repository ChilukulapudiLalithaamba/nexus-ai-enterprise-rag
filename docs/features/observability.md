# Observability

## 1. Purpose

See what the system did and where it was slow.

## 2. User access

`agent:read` (plus `admin` for cleanup).

## 3. Where to find it

**Observability** (`/observability`) and **System health** (`/health`).

## 4. Frontend implementation

Counters, latency percentiles, metric counters, recent traces, errors and alerts.

## 5. Backend implementation

`application/observability.py`, `nexus_observability`, request middleware.

## 6. Database implementation

`observability_traces`, `spans`, `metrics`, `errors`, `alerts`.

## 7. API integration

`GET /observability/health|metrics|summary|traces|errors|alerts|metrics/timeseries`.

## 8. Workflow

Request → middleware trace → telemetry rows → tenant-scoped queries → dashboard.

## 9. Inputs and outputs

Output: counts, percentiles and trace rows with operation, status and duration.

## 10. Dependencies

Prometheus client, OpenTelemetry API/SDK.

## 11. How to use

1. Open **Observability**. 2. Read the counters. 3. Inspect recent traces and errors.

## 12. Error handling

`409 workspace_required`; `403` without permission.

## 13. Security

Tenant-scoped queries; messages are sanitized; no document text.

## 14. Testing

Observability API tests in the suite. Verified in the browser with live traces.

## 15. Limitations

No external collector export by default; retention cleanup is manual or scheduled externally.

## Related

* [Observability architecture](../architecture/observability-architecture.md)
* [Observability workflow](../workflows/observability-workflow.md)
