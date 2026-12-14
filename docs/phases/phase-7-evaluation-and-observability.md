# Phase 7 — Evaluation and observability

## Objective

Make quality measurable and behaviour inspectable.

## Problem being solved

Without metrics, retrieval changes are guesses. Without traces, failures are
invisible.

## Features implemented

* Dataset loading and validation.
* Evaluation runs with Recall@K, Precision@K, MRR, nDCG@K, Hit Rate@K, MAP@K.
* Five-strategy comparison with best-per-metric.
* Answer-quality heuristics (faithfulness, relevance, citation support).
* Stored runs, reports and aggregate metrics.
* Database-backed traces, spans, metric events, errors and alerts.
* Tenant-scoped observability API and dashboard.
* Admin retention cleanup.
* Feedback summary and anonymized export.

## Architecture and components

`evaluation_service` owns datasets, metrics and runs.
`api-gateway/app/application/observability.py` and
`nexus_observability` own telemetry. Middleware creates traces for requests.

## Backend implementation

`POST /evaluation/runs` iterates cases through retrieval and computes metrics;
`POST /evaluation/compare` runs the five strategies. Telemetry records are
written best-effort so telemetry failure never fails a request.

## Frontend implementation

Evaluation page with dataset details, run form, metric cards, run history and
comparison table. Observability page with counters, latency percentiles, recent
traces, errors and alerts.

## Database models and migrations

`0010_phase_7_observability_telemetry_tables.py` adds trace, span, metric, error
and alert tables. Evaluation tables come from `0001` plus Phase 3 changes.

## APIs involved

`/evaluation/*`, `/observability/*`, `/feedback/*`, `/metrics`.

## Security and permissions

`evaluation:run`, `evaluation:read`, `agent:read`, `audit:read`. Observability
queries require a workspace and filter by tenant.

## Dependencies

Prometheus client, OpenTelemetry API/SDK (in-process spans by default).

## User-facing functionality

Run and compare evaluations; inspect telemetry.

## Input and output

Input: dataset name, top_k, strategy; filters for traces and errors. Output:
metrics, per-case rows, summaries and telemetry pages.

## How the feature connects to later phases

Phase 8 documents the deployment and verification of all of it.

## How to run or test it

`python -m pytest tests/unit/test_retrieval_metrics.py tests/unit/test_phase7_evaluators.py tests/integration/test_evaluation_and_audit.py -q`

## Verification status

Verified on SQLite: evaluation run produced 11 metrics; comparison produced five
strategies; observability showed live traces. Model-based evaluation is not
implemented.

## Known limitations

Answer-quality metrics are lexical heuristics. External OTLP export is not
configured by default.

## Related

* [Evaluation architecture](../architecture/evaluation-architecture.md)
* [Observability architecture](../architecture/observability-architecture.md)
* [Phase 8](phase-8-deployment-and-documentation.md)
