# Evaluation framework

## 1. Purpose

Measure retrieval quality instead of guessing.

## 2. User access

`evaluation:read` views; `evaluation:run` starts runs and comparisons.

## 3. Where to find it

**Evaluation** (`/evaluation`).

## 4. Frontend implementation

Dataset selector and details, run form, metric cards, per-case details, run history and comparison table.

## 5. Backend implementation

`evaluation_service` (datasets, metrics, runs).

## 6. Database implementation

`evaluation_runs`, `evaluation_cases`.

## 7. API integration

`GET /evaluation/datasets`, `GET /evaluation/datasets/{name}`, `POST /evaluation/runs`, `GET /evaluation/runs`, `GET /evaluation/runs/{id}`, `POST /evaluation/compare`, `GET /evaluation/metrics`.

## 8. Workflow

Select dataset → choose k and strategy → run → metrics stored → compare strategies.

## 9. Inputs and outputs

Run body `{"dataset_name":"nexus_demo","top_k":5,"strategy":"hybrid"}`. Output: metrics, per-case rows and a summary.

## 10. Dependencies

Retrieval, datasets directory.

## 11. How to use

1. Open **Evaluation**. 2. Choose a dataset. 3. Select **Run** or **Compare**. 4. Select a history row to reload its report.

## 12. Error handling

`404` unknown dataset; `409 workspace_required` without a workspace; `422` bad k or strategy.

## 13. Security

Runs are workspace-scoped; datasets are static and contain no tenant data.

## 14. Testing

`tests/unit/test_retrieval_metrics.py`, `tests/unit/test_phase7_evaluators.py`. Verified live: 11 metrics and a five-strategy comparison.

## 15. Limitations

Answer-quality metrics are lexical heuristics; no model-based judge.

## Related

* [Evaluation architecture](../architecture/evaluation-architecture.md)
* [Evaluation workflow](../workflows/evaluation-workflow.md)
