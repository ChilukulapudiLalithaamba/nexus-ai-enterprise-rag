# Document upload

## 1. Purpose

Get a trusted file into a workspace and start processing.

## 2. User access

`document:create` (`org_admin`, `workspace_admin`, `member`).

## 3. Where to find it

**Documents** page, **Upload a document** card.

## 4. Frontend implementation

`app/(app)/documents/page.tsx`: file picker, optional title, loading guard and toast.

## 5. Backend implementation

`app/api/v1/documents.py` → `document_service.upload`: extension, size and signature checks, SHA-256, storage, version and job.

## 6. Database implementation

`documents`, `document_versions`, `ingestion_jobs`.

## 7. API integration

`POST /api/v1/documents` (multipart `file`, optional `title`) → `UploadAccepted`. Batch: `POST /documents/batch` (max 20).

## 8. Workflow

Read up to `MAX_UPLOAD_BYTES + 1` → validate → hash → store → dedupe → create version and job → run ingestion.

## 9. Inputs and outputs

Input: PDF, DOCX, TXT, MD, CSV, HTML, XLSX, PPTX up to 25 MB. Output: document, job id, `duplicate` flag.

## 10. Dependencies

python-multipart, storage backend, ingestion pipeline.

## 11. How to use

1. Open **Documents**. 2. Choose a file. 3. Optional title. 4. Select **Upload and index**. 5. Watch the status badge.

## 12. Error handling

`415` unsupported type; `413 payload_too_large`; `409` duplicate when policy is `reject`; `422` invalid title.

## 13. Security

Extensions are checked against `ALLOWED_EXTENSIONS`; signatures are checked; storage keys are server-generated.

## 14. Testing

`tests/unit/test_upload_and_storage.py`, `tests/integration/test_documents_and_rag.py`. Verified live and in the browser.

## 15. Limitations

OCR is off by default. Very short text can produce no chunks and fail ingestion by design.

## Related

* [Document ingestion workflow](../workflows/document-ingestion-workflow.md)
* [Document processing](document-processing.md)
