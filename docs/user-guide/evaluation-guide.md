# Evaluation guide

**Evaluation** (`/evaluation`) measures retrieval quality with labelled data.

## Run an evaluation

1. Open **Evaluation**.
2. Choose a dataset (`nexus_demo` is shipped).
3. Set top K and strategy.
4. Select **Run** if your role has `evaluation:run`.
5. Read the metric cards and the summary.
6. Select a run in history to reload its report.

## Compare strategies

Select **Compare** to run semantic, lexical, hybrid, hybrid+rerank and
hybrid+multi-query over the same dataset. The best value per metric is marked.

## Metrics

Recall@K, Precision@K, MRR, nDCG@K, Hit Rate@K and MAP@K, plus latency and
candidate counts. The scores describe the chosen corpus and configuration only.

## Notes

The shipped dataset matches the three seed documents. On a different corpus the
numbers are not meaningful.

## Related

* [Evaluation framework](../features/evaluation-framework.md)
* [Evaluation workflow](../workflows/evaluation-workflow.md)
