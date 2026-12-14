# Evaluation workflow

## Purpose

Explain how quality numbers are produced.

## Actors and permissions

`evaluation:run` for runs; `evaluation:read` for results.

## Preconditions

A workspace with indexed documents and an available dataset.

## Steps

1. Open **Evaluation** and choose `nexus_demo`.
2. Set top_k and strategy.
3. Select **Run**.
4. Read the metric cards, summary and per-case details.
5. Select **Compare** to run all five strategies.
6. Select a run in history to reopen its report.

## Internal flow

Each case retrieves results, matches labels and contributes to
Recall, Precision, MRR, nDCG, Hit Rate and MAP. The run row stores metrics, status
and timestamps. Comparison stores per-strategy metrics and best-per-metric.

## Expected result

Stored runs with comparable metrics.

## Common errors

`409 workspace_required`, `404` unknown dataset, `422` bad parameters.

## Related

* [Evaluation framework](../features/evaluation-framework.md)
* [Evaluation guide](../user-guide/evaluation-guide.md)
