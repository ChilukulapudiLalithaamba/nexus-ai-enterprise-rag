# RAG workflow

## Purpose

Explain the full answer path, including abstention.

## Actors and permissions

`chat:execute`.

## Preconditions

The workspace contains indexed documents.

## Steps

1. Ask a question in **AI workspace**.
2. The orchestrator retrieves evidence for the workspace.
3. Evidence is deduplicated, diversified and trimmed to the token budget.
4. The provider generates an answer with citation markers.
5. The orchestrator validates markers against evidence.
6. The API returns the answer, citations, status, confidence and latency.
7. The UI shows the answer or the abstention message.

## Internal flow

If no evidence is found, or the evidence cannot support an answer, the
response has `insufficient_context = true` and no citations. Provider failures
produce a clear message or `503`, never a crash.

## Expected result

A grounded answer with source cards, or an honest abstention.

## Common errors

`503 ai_provider_unavailable`, `409 workspace_required`, empty conversations.

## Related

* [RAG question answering](../features/rag-question-answering.md)
* [RAG architecture](../architecture/rag-architecture.md)
