# Phase 7 current state audit

## Existing implementation

- Retrieval evaluation service exists in `services/evaluation-service`.
- Retrieval metrics include precision, recall, MRR, nDCG, MAP, hit rate and latency.
- Evaluation runs are stored in `evaluation_runs` with tenant and workspace scoping.
- Datasets load from `benchmarks/datasets`.
- Evaluation API exists for datasets, runs, reports and strategy comparison.
- Agent service, approvals, traces, audit and observability exist.
- Frontend has no evaluation page.

## Missing implementation

- No dedicated citation evaluator module.
- No agent execution evaluator.
- No human-in-the-loop evaluation runner.
- No model-based judge abstraction.
- No frontend evaluation interface.
- No `GET /evaluations/metrics` aggregate endpoint.
- Dataset registry and version comparison are basic.

## Integration gaps

- Evaluation service does not inspect agent executions.
- Frontend does not call evaluation endpoints.
- Agent traces are available but not converted to evaluation metrics.

## Test coverage gaps

- Citation and agent evaluation are not tested.
- Frontend evaluation screens are not tested.

## Technical risks

- LLM judge scores can be mistaken for objective truth.
- Agent evaluation depends on persisted execution and trace data.
- Cross-tenant evaluation access must be checked carefully.

## Planned implementation sequence

1. Add citation, agent and approval evaluator modules.
2. Add aggregate metrics endpoint.
3. Add agent evaluation API.
4. Add frontend evaluation page.
5. Add tests and documentation.
```
