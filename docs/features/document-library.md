# Document library

## 1. Purpose

Give a readable overview of what the workspace knows.

## 2. User access

`document:read` for every role.

## 3. Where to find it

**Knowledge library** (`/library`).

## 4. Frontend implementation

`app/(app)/library/page.tsx`: search, count badge, cards with status, chunks, size, version and hash prefix; links to detail.

## 5. Backend implementation

`document_service.list_documents`.

## 6. Database implementation

`documents`.

## 7. API integration

`GET /documents?page=1&size=100&search=...`.

## 8. Workflow

Search input → list request → cards render metadata and status.

## 9. Inputs and outputs

Output: paginated documents with counts and timestamps.

## 10. Dependencies

Document service.

## 11. How to use

1. Open **Knowledge library**. 2. Filter by title or filename. 3. Select a card title to open the document.

## 12. Error handling

Empty state for no matches; error state with retry when the API fails.

## 13. Security

Only the selected workspace's documents are returned.

## 14. Testing

Covered by document integration tests; page verified in the browser.

## 15. Limitations

Cards show metadata only, not extracted text.

## Related

* [Document upload](document-upload.md)
* [Library guide](../user-guide/knowledge-library-guide.md)
