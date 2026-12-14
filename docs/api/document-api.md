# Document API

| Method | Path | Permission |
| --- | --- | --- |
| POST | `/documents` | `document:create` |
| POST | `/documents/batch` | `document:create` |
| GET | `/documents` | `document:read` |
| GET | `/documents/{id}` | `document:read` |
| GET | `/documents/{id}/download` | `document:read` |
| GET | `/documents/{id}/metadata` | `document:read` |
| GET | `/documents/{id}/chunks` | `document:read` |
| GET | `/documents/{id}/processing-status` | `document:read` |
| GET | `/documents/{id}/index-status` | `document:read` |
| POST | `/documents/{id}/versions` | `document:ingest` |
| POST | `/documents/{id}/versions/{n}/restore` | `document:ingest` |
| GET | `/documents/{id}/changes` | `document:read` |
| POST | `/documents/{id}/reindex` | `document:ingest` |
| POST | `/documents/{id}/reprocess` | `document:ingest` |
| POST | `/documents/{id}/archive` | `document:delete` |
| POST | `/documents/{id}/restore` | `document:delete` |
| DELETE | `/documents/{id}` | `document:delete` |
| GET | `/ingestion/jobs` | `document:read` |
| GET | `/ingestion/jobs/{id}` | `document:read` |
| POST | `/ingestion/jobs/{id}/retry` | `document:ingest` |

## Upload example

```http
POST /api/v1/documents
Authorization: Bearer <token>
X-Workspace-ID: <workspace uuid>
Content-Type: multipart/form-data

file=@policy.txt
title=Retention policy
```

## Response fields

`document` (id, title, status, chunk_count, sha256), `ingestion_job_id`,
`duplicate`.

## Errors

`413 payload_too_large`, `415 unsupported_media_type`, `422 validation_error`,
`404 not_found`.

## Related

* [Document upload](../features/document-upload.md)
* [Document ingestion workflow](../workflows/document-ingestion-workflow.md)
