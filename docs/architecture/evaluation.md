# Evaluation framework

## Status of each metric

| Metric | Status | Implementation |
| --- | --- | --- |
| Recall@K | Implemented, tested | Exact set intersection over ranked ids |
| Precision@K | Implemented, tested | Exact |
| MRR | Implemented, tested | 1 / rank of first relevant item |
| nDCG@K | Implemented, tested | Graded relevance, log2 discount |
| Faithfulness | Heuristic only | Share of answer terms present in cited contexts |
| Answer relevancy | Heuristic only | Share of question terms present in the answer |
| Context precision | Heuristic only | Share of retrieved contexts mentioning relevant terms |
| Context recall | Heuristic only | Share of relevant terms present in contexts |

**RAGAS is not installed and not integrated.** Values produced here are not RAGAS
values and must not be presented as such. The interface (`MetricResult`,
`EvalReport`, `metrics.py`) is shaped so a RAGAS adapter can be added later.

## Dataset format

`benchmarks/datasets/<name>.json`:

```json
{
  "name": "nexus_demo",
  "version": "1.0.0",
  "cases": [
    {
      "id": "retention-window",
      "question": "How long are customer documents retained after upload?",
      "expected_answer": "Customer documents are retained for 365 days after upload.",
      "relevant_chunk_ids": [],
      "relevant_document_titles": ["retention-policy"],
      "tags": ["retention"]
    }
  ]
}
```

Use `relevant_chunk_ids` when chunk ids are stable (expensive to maintain).
Otherwise use `relevant_document_titles`; matching is then document-level.

Dataset names are validated (letters, digits, `-`, `_`) and resolved inside
`benchmarks/datasets`; path traversal is rejected.

## Running an evaluation

```powershell
# 1. Upload the seed corpus (creates the demo org too)
.venv\Scripts\python scripts\seed_demo.py

# 2. Run through the API
$token = (Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/auth/login `
  -ContentType application/json `
  -Body '{"email":"demo@nexuslabs.io","password":"NexusPlatform42"}').data.access_token

Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/evaluation/runs `
  -Headers @{ Authorization = "Bearer $token" } -ContentType application/json `
  -Body '{"dataset_name":"nexus_demo","top_k":3,"strategy":"hybrid"}'
```

`scripts/seed_demo.py` prints the values it computes. On the seed corpus with the
default hashing embeddings the observed values were: recall@3 = 1.0,
precision@3 = 0.5278, MRR = 1.0, nDCG@3 = 1.0. These are results for **that**
corpus and configuration only; they are not a general benchmark claim.

## Answer-quality runs

`include_answer_quality=true` needs a generative provider (`LLM_PROVIDER=ollama`
or `openai_compatible`). With the extractive baseline the service reports
`answer_quality: "not_run"` instead of inventing numbers.

## Missing

* No per-case regression history or threshold gates in CI.
* No human-labelled dataset beyond the small demo set.
* No statistical significance testing.
