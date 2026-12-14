# RAG question answering

## 1. Purpose

Answer from the workspace's own documents and refuse when evidence is weak.

## 2. User access

`chat:execute`; reading history needs `chat:read`.

## 3. Where to find it

**AI workspace** (`/chat`).

## 4. Frontend implementation

`app/(app)/chat/page.tsx`: conversation list, question box, answer with grounding badge, confidence, citations, feedback buttons.

## 5. Backend implementation

`generation_service` plus `ai_orchestrator` (context, prompt, citation parsing, validation).

## 6. Database implementation

`conversations`, `messages`, `message_citations`.

## 7. API integration

`POST /chat/query` (JSON) and `POST /chat/stream` (SSE). `POST /chat/verify` re-checks stored citations.

## 8. Workflow

Question → retrieval → context assembly → provider → citation validation → answer with status.

## 9. Inputs and outputs

Input `{"question":"...","top_k":6,"strategy":"hybrid"}`. Output: answer, citations, evidence, grounding status, warnings, latency.

## 10. Dependencies

Retrieval, provider (`LLM_PROVIDER`), orchestrator.

## 11. How to use

1. Open **AI workspace**. 2. Type a question. 3. Press Enter. 4. Read the answer and citations.

## 12. Error handling

`503 ai_provider_unavailable` with a clear message when the model is down; empty or weak evidence gives an abstention, not an error.

## 13. Security

Only the caller's workspace is searched; prompt injection inside documents is treated as data.

## 14. Testing

`tests/integration/test_rag_engine.py` (including prompt injection), `tests/unit/test_rag_context_and_citations.py`. Verified live and in the browser.

## 15. Limitations

Default answers are extractive; a real LLM was not executed.

## Related

* [RAG architecture](../architecture/rag-architecture.md)
* [RAG workflow](../workflows/rag-workflow.md)
