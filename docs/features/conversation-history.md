# Conversation history

## 1. Purpose

Continue a discussion and revisit earlier evidence.

## 2. User access

Owner of the conversation; `chat:read` / `chat:execute`.

## 3. Where to find it

**AI workspace** left panel.

## 4. Frontend implementation

Conversation list with rename, delete and selection; messages load with stored citations.

## 5. Backend implementation

`generation_service` conversation methods.

## 6. Database implementation

`conversations`, `messages`, `message_citations`.

## 7. API integration

`GET/POST /chat/conversations`, `GET/PATCH/DELETE /chat/conversations/{id}`, `GET /chat/conversations/{id}/messages`.

## 8. Workflow

Ask with or without a conversation id → messages appended → history reload shows both sides.

## 9. Inputs and outputs

Output: conversation with messages and citations, ordered by time.

## 10. Dependencies

Generation service.

## 11. How to use

1. Ask a question. 2. Select the conversation on the left. 3. Use the menu to rename or delete.

## 12. Error handling

`404` for another user's conversation.

## 13. Security

Conversations are owner-scoped and workspace-scoped.

## 14. Testing

`tests/integration/test_rag_engine.py`.

## 15. Limitations

History is trimmed for the prompt (`RAG_HISTORY_MESSAGES`), but all messages remain stored.

## Related

* [Chat guide](../user-guide/chat-guide.md)
* [RAG question answering](rag-question-answering.md)
