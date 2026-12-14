# RAG architecture

The answer path is deliberately split into small, testable steps.

```mermaid
flowchart LR
    Q["Question"] --> P["Preprocess<br/>normalize · expand"]
    P --> D["Dense retrieval"]
    P --> L["Lexical retrieval"]
    D --> F["RRF fusion"]
    L --> F
    F --> X["Diversify · parent expansion · filters"]
    X --> E["Evidence objects<br/>verbatim quotes"]
    E --> C["Context assembly<br/>budget + ordering"]
    C --> G["Provider generation"]
    G --> V["Citation validation"]
    V --> R["Answer + status + warnings"]
```

## Evidence

Each evidence item carries document id and title, version, chunk id, ordinal,
page, section, quote, dense score, lexical score, fused score and rank. Quotes
are copied from the stored chunk, never generated.

## Grounding rules

* The prompt restricts the model to the provided evidence and requires citation
  markers.
* Markers that do not match evidence are removed or flagged.
* `insufficient_context` is true when there is no usable evidence or the answer
  cannot be supported.
* Abstention messages are explicit; the system does not answer from general
  knowledge.

## Providers

`LLM_PROVIDER` selects `extractive` (default, deterministic), `ollama` or an
OpenAI-compatible server. Unavailable providers raise
`ProviderUnavailableError`, which becomes a clear answer or a `503`, never a
crash.

## Streaming

`POST /chat/stream` emits `retrieval`, `token`, `done` and `error` events over
Server-Sent Events. The final `done` payload matches the non-streaming answer.

## Related

* [Grounded RAG deep dive](grounded-rag.md)
* [RAG lifecycle](rag-lifecycle.md)
* [Prompt injection defence](prompt-injection-defense.md)
* [RAG workflow](../workflows/rag-workflow.md)
