# Document processing

## 1. Purpose

Make processing visible and recoverable.

## 2. User access

`document:read` views; `document:ingest` retries and reprocesses.

## 3. Where to find it

Status badges in **Documents**, dashboard job list, document detail.

## 4. Frontend implementation

Status badges and the dashboard job counts; `useResource` polls on reload.

## 5. Backend implementation

`ingestion_service` pipeline and job repository; `/ingestion/jobs` routes.

## 6. Database implementation

`ingestion_jobs` (state, attempts, max_attempts, error_message, stats), `ingestion_events`.

## 7. API integration

`GET /documents/{id}/processing-status`, `GET /ingestion/jobs`, `GET /ingestion/jobs/{id}`, `POST /ingestion/jobs/{id}/retry`, `POST /documents/{id}/reprocess`.

## 8. Workflow

Job created → running → succeeded or failed with error → optional retry → document status updated.

## 9. Inputs and outputs

Output states: `pending`, `running`, `succeeded`, `failed`; document statuses `uploaded`, `processing`, `extracted`, `indexed`, `failed`.

## 10. Dependencies

Ingestion service; inline or background mode.

## 11. How to use

1. Upload a file. 2. Watch the badge. 3. If it fails, open the document and select **Re-index**, or retry the job through the API.

## 12. Error handling

The job stores `error_type` and a message; failures do not replace the previous successful version.

## 13. Security

Job endpoints are workspace-scoped and require document read permission.

## 14. Testing

`tests/integration/test_documents_and_rag.py`, ingestion unit tests. Verified: status moved to `extracted` with one chunk.

## 15. Limitations

Inline mode runs in the request path; background mode is an asyncio task, not a worker queue.

## Related

* [Ingestion pipeline](../architecture/ingestion-pipeline.md)
* [Document versioning](document-versioning.md)
