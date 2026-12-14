# Document versioning

## 1. Purpose

Keep every version and let a user return to an older one.

## 2. User access

`document:read` views; `document:ingest` restores and reprocesses.

## 3. Where to find it

Document detail page (`/documents/[id]`), **Versions** card.

## 4. Frontend implementation

Version table with current badge, size, date and restore action.

## 5. Backend implementation

`document_service` version methods; only a successful version becomes current.

## 6. Database implementation

`document_versions` (version, sha256, size, storage_key, is_current, parser version, timings).

## 7. API integration

`POST /documents/{id}/versions`, `POST /documents/{id}/versions/{n}/restore`, `GET /documents/{id}/changes`.

## 8. Workflow

New file → new version row → ingestion → on success mark current and demote the previous one.

## 9. Inputs and outputs

Version output includes number, size, hash, dates and current flag.

## 10. Dependencies

Document service, storage.

## 11. How to use

1. Open a document. 2. Review **Versions**. 3. Select **Restore** on an older version.

## 12. Error handling

A failed upload leaves the previous current version untouched; `404` for an unknown version.

## 13. Security

Versions belong to the same tenant and workspace as the document.

## 14. Testing

`tests/integration/test_document_versions.py`. Metadata and version display verified in the browser.

## 15. Limitations

No diff UI; the change summary is available through the API only.

## Related

* [Document library](document-library.md)
* [Document detail page](../user-guide/document-upload-guide.md)
