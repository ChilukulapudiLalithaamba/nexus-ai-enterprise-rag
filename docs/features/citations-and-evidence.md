# Citations and evidence

## 1. Purpose

Let a reader check the source instead of trusting the model.

## 2. User access

`chat:read` for stored evidence; every answer shows its citations to the asker.

## 3. Where to find it

Chat answer panel, source list under each answer, and the research execution result.

## 4. Frontend implementation

Chat page source cards with document title, chunk number, score and quote; research page shows verification status.

## 5. Backend implementation

`ai_orchestrator/application/citations.py` and `verification.py`.

## 6. Database implementation

`message_citations`, plus evidence stored with the message.

## 7. API integration

Included in `/chat/query` and `/chat/stream` responses; `POST /chat/verify` re-checks stored citations.

## 8. Workflow

Retrieved chunks → evidence objects → markers in the answer → validation against evidence → stored citations.

## 9. Inputs and outputs

Citation fields: chunk id, document id and title, page, ordinal, quote, score.

## 10. Dependencies

Orchestrator.

## 11. How to use

Read the answer, then open a source card to compare the quote with the claim.

## 12. Error handling

Markers without evidence are removed; a stored answer whose chunk changed becomes `not_verified`.

## 13. Security

Quotes come from chunks in the caller's workspace only.

## 14. Testing

`tests/unit/test_rag_context_and_citations.py`, `tests/integration/test_rag_engine.py`. Verified live: the quote contained the exact retention sentence.

## 15. Limitations

No character-level highlight inside the original file view.

## Related

* [Citation verification workflow](../workflows/citation-verification-workflow.md)
* [RAG question answering](rag-question-answering.md)
