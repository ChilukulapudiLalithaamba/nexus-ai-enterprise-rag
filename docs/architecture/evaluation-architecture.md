# Evaluation architecture

## Datasets

Datasets are JSON files in `benchmarks/datasets` (`DATASETS_DIR`). Each case has
an id, question, optional expected answer, relevant chunk ids, relevant document
titles, graded relevance, expected metadata and tags. `nexus_demo` is the shipped
dataset for the three seed documents.

## Runs

`POST /evaluation/runs` runs the dataset through retrieval with a chosen strategy
and `top_k`. Each case retrieves results, compares them with the labels and
contributes to the aggregate metrics. Runs are stored in `evaluation_runs` with
metrics, case count, status and timestamps.

## Metrics

| Metric | Meaning |
| --- | --- |
| Recall@K | Share of relevant documents found in the top K |
| Precision@K | Share of the top K that is relevant |
| MRR | Reciprocal rank of the first relevant result |
| nDCG@K | Graded ranking quality |
| Hit Rate@K | Share of cases with at least one relevant result |
| MAP@K | Mean average precision |

Answer-quality checks (when requested) are lexical heuristics: faithfulness,
answer relevance and citation support. They are not model judgements.

## Comparison

`POST /evaluation/compare` runs five strategies on the same dataset and returns
per-strategy metrics, latency, candidate counts, warnings and `best_by_metric`.

## Related

* [Evaluation deep dive](evaluation.md)
* [Metrics reference](../phase-7/evaluation-metrics.md)
* [Evaluation workflow](../workflows/evaluation-workflow.md)
