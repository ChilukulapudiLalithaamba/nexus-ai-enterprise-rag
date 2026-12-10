# RAG request lifecycle

```mermaid
flowchart LR
    Q["Question"] --> RW["Query rewrite<br/>(rule based, no model call)"]
    RW --> SR["Hybrid search<br/>dense + sparse"]
    SR --> FU["RRF fusion<br/>score = Σ 1/(60+rank)"]
    FU --> RR{"rerank?"}
    RR -->|yes| RK["Lexical rerank"]
    RR -->|no| AS
    RK --> AS["Context assembly<br/>dedupe · budget · markers"]
    AS --> EMPTY{"context empty?"}
    EMPTY -->|yes| DEC["Decline:<br/>'no indexed documents match'"]
    EMPTY -->|no| PR["Prompt<br/>SOURCES + QUESTION"]
    PR --> LLM["LLM provider"]
    LLM --> SENT{"INSUFFICIENT_CONTEXT?"}
    SENT -->|yes| DEC2["Decline with reason"]
    SENT -->|no| CIT["Extract [n] markers<br/>select verbatim quotes"]
    CIT --> VAL["Validate citations<br/>compute heuristic confidence"]
    VAL --> SAVE["Persist messages + citations<br/>audit event"]
    SAVE --> OUT["Answer"]
```

## Stages

| Stage | Module | Notes |
| --- | --- | --- |
| Rewrite | `ai_orchestrator/application/query.py` | Removes "can you please tell me"-style filler. No model call. |
| Retrieve | `retrieval_service/application/service.py` | `dense`, `sparse` or `hybrid`; tenant-scoped in SQL. |
| Fuse | `retrieval_service/application/interfaces.py` | RRF with `k=60` by default. |
| Rerank | `retrieval_service/application/reranking.py` | Off by default; lexical coverage when enabled. |
| Assemble | `ai_orchestrator/application/context.py` | Max 8 sources, 1 800 tokens, 400-char dedupe fingerprint. |
| Prompt | `ai_orchestrator/application/prompts.py` | Strict rules: cite, or say `INSUFFICIENT_CONTEXT`. |
| Generate | `ai_core/providers/*` | Extractive baseline, Ollama or OpenAI-compatible. |
| Cite | `ai_orchestrator/application/citations.py` | Quotes must be substrings of the cited chunk. |
| Validate | `ai_orchestrator/application/validation.py` | Flags missing/unknown markers, short answers, non-verbatim quotes. |
| Persist | `generation_service/application/service.py` | User and assistant messages, citations JSON, audit event. |

## Uncertainty handling

The platform declines instead of guessing:

1. No chunks retrieved → `NO_SOURCES_MESSAGE`, `insufficient_context=true`.
2. Model returns `INSUFFICIENT_CONTEXT` → `INSUFFICIENT_CONTEXT_MESSAGE`.
3. Answer without markers while sources exist → `grounded=false`,
   issue `missing_citations`.
4. Markers that point nowhere → `grounded=false`, issue
   `unknown_citation_markers`.

The UI shows a "Not grounded" badge and an explicit "no evidence" panel.

## Confidence is a heuristic

`confidence = min(0.95, 0.55 × min(1, top_score / 0.8) + 0.45 × citation_coverage)`,
reduced by 20 % when validation finds an issue. It is a UI signal, not a
calibrated probability. Do not present it as accuracy.

## What the default provider does

`LLM_PROVIDER=extractive` selects a deterministic sentence selector: it returns
sentences from the sources that overlap the question, prefixed with their marker.
It cannot hallucinate, but it does not paraphrase. It is the free, CPU-only
default; set `LLM_PROVIDER=ollama` for generative answers.

## Token budget

| Setting | Default | Purpose |
| --- | --- | --- |
| `MAX_CONTEXT_TOKENS` | 1800 | Sources block budget |
| `LLM_MAX_TOKENS` | 512 | Answer budget |
| `CHUNK_SIZE` | 1000 chars | ~250 tokens per chunk |
| history | last 6 messages, 800 chars each | Follow-up questions |
