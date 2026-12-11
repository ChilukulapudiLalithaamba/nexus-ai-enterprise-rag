# API reference (v1)

Base URL: `http://127.0.0.1:8000/api/v1`
Interactive docs: `http://127.0.0.1:8000/docs`

## Envelopes

Success:

```json
{"success": true, "data": {...}, "meta": {"request_id": "6f1c..."}}
```

Failure:

```json
{"success": false,
 "error": {"code": "permission_denied", "message": "...", "details": {...}},
 "meta": {"request_id": "6f1c..."}}
```

Error codes: `validation_error` (422), `authentication_failed` (401),
`token_expired`, `token_invalid`, `token_type_mismatch`, `refresh_token_reused`,
`account_locked`, `invalid_credentials`, `permission_denied` (403),
`not_found` (404), `conflict` (409), `payload_too_large` (413),
`unsupported_media_type` (415), `rate_limited` (429), `ai_provider_unavailable`,
`service_unavailable` (503), `internal_error` (500).

## Authentication

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| POST | `/auth/register` | — | Creates user + organization + workspace (role `org_admin`) |
| POST | `/auth/login` | — | Returns `TokenPair` |
| POST | `/auth/refresh` | — | Rotates the refresh token |
| POST | `/auth/logout` | optional token | Revokes one or all refresh tokens |
| GET | `/auth/me` | any member | User, organization, workspace, role, permissions |
| POST | `/auth/change-password` | any member | Revokes all sessions |
| POST | `/auth/logout-all` | any member | Revokes every session of the caller |
| POST | `/auth/forgot-password` | — | Issues a reset token (dev/test only) |
| POST | `/auth/reset-password` | — | Resets password using a token |

## Team

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/team/members` | `org:read` |
| POST | `/team/members` | `org:manage_members` |

## Organizations

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/organizations` | any member |
| POST | `/organizations` | any member |
| GET | `/organizations/{id}` | member of org |
| PATCH | `/organizations/{id}` | `org:update` |
| DELETE | `/organizations/{id}` | `org:update` |
| GET | `/organizations/{id}/members` | `org:read` |
| PATCH | `/organizations/{id}/members/{user_id}` | `org:manage_members` |
| DELETE | `/organizations/{id}/members/{user_id}` | `org:manage_members` |

## Workspaces

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/workspaces` | any member |
| POST | `/workspaces` | `workspace:create` |
| GET | `/workspaces/{id}` | member of org |
| PATCH | `/workspaces/{id}` | `workspace:update` |
| POST | `/workspaces/{id}/archive` | `workspace:delete` |
| DELETE | `/workspaces/{id}` | `workspace:delete` |
| POST | `/workspaces/{id}/members` | `org:manage_members` |
| PATCH | `/workspaces/{id}/members/{user_id}` | `org:manage_members` |
| DELETE | `/workspaces/{id}/members/{user_id}` | `org:manage_members` |

## Invitations

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/invitations` | `org:manage_members` |
| POST | `/invitations` | `org:manage_members` |
| POST | `/invitations/accept` | — |
| POST | `/invitations/{id}/revoke` | `org:manage_members` |
| POST | `/invitations/{id}/reject` | invitee |

## Documents

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| POST | `/documents` | `document:create` | multipart `file`, optional `title` |
| POST | `/documents/batch` | `document:create` | multipart `files` |
| GET | `/documents` | `document:read` | `page`, `size`, `search`, `status`, `workspace_id` |
| GET | `/documents/{id}` | `document:read` | Includes versions |
| GET | `/documents/{id}/download` | `document:read` | Original stored file |
| GET | `/documents/{id}/metadata` | `document:read` | Document metadata |
| GET | `/documents/{id}/chunks` | `document:read` | `limit` ≤ 200 |
| GET | `/documents/{id}/index-status` | `document:read` | Chunk/embedding counts |
| GET | `/documents/{id}/processing-status` | `document:read` | Processing status |
| POST | `/documents/{id}/archive` | `document:delete` | Archive a document |
| POST | `/documents/{id}/reindex` | `document:ingest` | Reuses the existing job |
| DELETE | `/documents/{id}` | `document:delete` | Soft delete |

## Ingestion

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/ingestion/jobs` | `document:read` |
| GET | `/ingestion/jobs/{id}` | `document:read` |
| POST | `/ingestion/jobs/{id}/retry` | `document:ingest` |

## Retrieval and chat

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| POST | `/search` | `search:execute` | `strategy`: `dense`, `sparse`, `hybrid` |
| POST | `/chat/query` | `chat:execute` | Answer + evidence + verified citations |
| POST | `/chat/stream` | `chat:execute` | SSE: `retrieval`, `token`, `done`, `error` |
| POST | `/chat/verify` | `chat:read` | Re-verify stored citations |
| GET | `/chat/model` | — | Model, availability and capabilities |
| GET | `/chat/conversations` | `chat:read` | Own conversations |
| POST | `/chat/conversations` | `chat:execute` | Create an empty conversation |
| GET | `/chat/conversations/{id}` | `chat:read` | Messages + stored evidence |
| GET | `/chat/conversations/{id}/messages` | `chat:read` | Messages only |
| PATCH | `/chat/conversations/{id}` | `chat:execute` | Rename |
| DELETE | `/chat/conversations/{id}` | `chat:execute` | Delete conversation |
| POST | `/chat/messages/{id}/feedback` | `chat:execute` | Stored as an audit event |

### Grounded answer example

```json
POST /api/v1/chat/query
{"question":"How long are customer documents retained?","top_k":6,"strategy":"hybrid","expand_parents":true}
```

The response includes `answer`, `citations` (each with `evidence_id`, document,
version, page, section, verbatim `quote`), `evidence`, `retrieval_summary`,
`model_information`, `grounding_status` (`grounded`, `insufficient_evidence`,
`no_evidence`, `not_verified`), `verification_status` (`verified`,
`needs_revision`, `unverified`), `warnings` and `latency_information`.

Streaming uses Server-Sent Events:

```text
event: retrieval
data: {"conversation_id":"…","summary":{…},"evidence":[…]}

event: token
data: {"text":"Customer documents "}

event: done
data: {…full answer object…}
```

Verification:

```json
POST /api/v1/chat/verify
{"message_id":"<uuid>"}
```

## Multi-agent research and approvals

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| POST | `/agents/research` | `agent:run` | Starts a bounded LangGraph run; supports `idempotency_key` |
| GET | `/agents/executions` | `agent:read` | Workspace-scoped list, newest first (`limit` ≤ 100) |
| GET | `/agents/executions/{id}` | `agent:read` | Plan, result, claims, citations and status |
| POST | `/agents/executions/{id}/cancel` | `agent:run` | Cancels a running or paused execution |
| GET | `/agents/executions/{id}/trace` | `agent:read` | Structured replay; no prompts or document text |
| GET | `/agents/approval-policy` | `agent:read` | Workspace approval policy |
| PUT | `/agents/approval-policy` | `workspace:update` | Enable/disable review, risks, actions, roles, TTL |
| GET | `/approvals?status=pending` | `agent:read` | Pending or decided approvals |
| GET | `/approvals/{id}` | `agent:read` | Plan, evidence, proposed answer and citations |
| POST | `/approvals/{id}/approve` | `approval:decide` | Persists decision and resumes the paused graph |
| POST | `/approvals/{id}/reject` | `approval:decide` | Persists decision and resumes with a rejection |
| POST | `/approvals/{id}/revise` | `approval:decide` | Persists the request and resumes with `needs_revision` |

A decision body is optional: `{"note":"why"}`. A second decision on the same
approval returns `409 approval_decided`; an expired approval returns `409`; a
cross-tenant or forged id returns `404`.

```json
POST /api/v1/agents/research
{"question":"Compare the retention policy across documents and identify conflicts",
 "top_k":6, "strategy":"hybrid", "max_subtasks":4, "idempotency_key":"run-2026-001"}
```

### Execution states

`pending`, `running`, `awaiting_approval`, `completed`, `needs_revision`,
`rejected`, `failed`, `cancelled`, `expired`.

### Approval states

`pending`, `approved`, `rejected`, `revision_requested`, `expired`, `cancelled`.

## Feedback and observability

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| POST | `/feedback` | `chat:execute` | Rating + optional note on a RAG answer or agent execution |
| GET | `/feedback/summary` | `agent:read` | Tenant-scoped counts by rating and target type |
| GET | `/observability/health` | — | Database health and latency |
| GET | `/observability/metrics` | `agent:read` | Tenant-scoped execution, approval, trace and feedback counts |

## Evaluation and audit

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/evaluation/datasets` | — |
| POST | `/evaluation/compare` | `evaluation:run` |
| POST | `/evaluation/runs` | `evaluation:run` |
| GET | `/evaluation/runs` | `evaluation:read` |
| GET | `/evaluation/runs/{id}` | `evaluation:read` |
| POST | `/retrieval/feedback` | `search:execute` |
| GET | `/retrieval/quality?window_days=7` | `evaluation:read` |
| GET | `/retrieval/feedback/export?window_days=30` | `evaluation:read` |
| GET | `/audit/events` | `audit:read` |

## Health (also available at the root)

`GET /health`, `GET /health/live`, `GET /health/ready`, `GET /health/components`,
`GET /metrics`.

`/health/ready` returns `503` with `checks.database.status = "down"` when the
database cannot be reached.

## Examples (PowerShell)

```powershell
$base = "http://127.0.0.1:8000/api/v1"

# Register
$body = @{ email="demo@nexuslabs.io"; password="NexusPlatform42"; full_name="Demo Admin";
           organization_name="Nexus Demo Org"; workspace_name="Demo Workspace" } | ConvertTo-Json
$session = (Invoke-RestMethod -Method Post "$base/auth/register" -ContentType application/json -Body $body).data
$headers = @{ Authorization = "Bearer $($session.tokens.access_token)";
              "X-Workspace-ID" = $session.workspace.id }

# Upload
Invoke-RestMethod -Method Post "$base/documents" -Headers $headers -Form @{ file = Get-Item .\docs\some.pdf }

# Ask
$ask = @{ question="How long are customer documents retained?"; top_k=4 } | ConvertTo-Json
Invoke-RestMethod -Method Post "$base/chat/query" -Headers $headers -ContentType application/json -Body $ask
```

## Examples (bash/curl)

```bash
BASE=http://127.0.0.1:8000/api/v1
TOKEN=$(curl -s -X POST $BASE/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"demo@nexuslabs.io","password":"NexusPlatform42"}' | python -c 'import json,sys;print(json.load(sys.stdin)["data"]["access_token"])')

curl -s -X POST $BASE/documents -H "Authorization: Bearer $TOKEN" -F file=@README.md
curl -s -X POST $BASE/chat/query -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"question":"What is the retention policy?"}'
```

## Document versions and processing (Phase 3)

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/documents/{id}/versions` | Upload a new version (multipart `file`). History is append-only. |
| `POST` | `/documents/{id}/versions/{version}/restore` | Restore an old version as a new current version. |
| `GET` | `/documents/{id}/changes?from_version=1&to_version=2` | Deterministic change summary. |
| `POST` | `/documents/{id}/reprocess` | Process the current version again, with optional chunking overrides. |
| `POST` | `/documents/{id}/archive` | Hide the document from search. |
| `POST` | `/documents/{id}/restore` | Bring an archived document back. |
| `POST` | `/documents/batch` | Upload up to 20 files in one request. |
| `GET` | `/documents/{id}/download` | Download the original stored file of the latest version. |
| `GET` | `/documents/{id}/metadata` | Original, extracted and system metadata. |

A failed version never replaces the last successful one: the document keeps its
previous current version and status, and the failed version stays in history with
`ingested_at = null` and `is_current = false`.

Reprocess body (all fields optional):

```json
{
  "strategy": "heading",
  "chunk_size": 800,
  "chunk_overlap": 100,
  "min_chunk_chars": 60,
  "parent_child": false,
  "language": "en"
}
```

## Embeddings and the vector index (Phase 4)

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/embeddings/health` | Provider health, model availability, dimension and index type. |
| `GET` | `/embeddings/index` | Workspace index status, active and stale counts. |
| `POST` | `/embeddings/index/rebuild` | Re-embed every current chunk in the workspace (202). |
| `POST` | `/embeddings/index/purge` | Delete vectors of superseded versions and removed documents. |
| `GET` | `/embeddings/documents/{id}` | Embedding coverage of one document. |
| `POST` | `/embeddings/documents/{id}` | Embed the current version again without re-parsing (202). |
| `GET` | `/embeddings/jobs` | Recent embedding jobs in the workspace. |
| `GET` | `/embeddings/jobs/{id}` | One embedding job, with `stats`. |
| `POST` | `/embeddings/jobs/{id}/retry` | Retry a failed embedding job. |

Vectors are never returned. A job reports `indexed`, `reused`, `batches`,
`retries`, `duration_ms` and the model identity. When a new document version
becomes current, the previous version's vectors are deleted, so an old version
can never rank in a search.

## Retrieval and search (Phase 4, part 2)

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/search` | Original hybrid path. |
| `POST` | `/retrieval/search` | Same body, explicit strategy and options. |
| `POST` | `/retrieval/semantic` | Forces semantic (dense) retrieval. |
| `POST` | `/retrieval/lexical` | Forces lexical retrieval with BM25 scoring. |
| `POST` | `/retrieval/hybrid` | Forces weighted RRF fusion. |
| `GET` | `/retrieval/strategies` | Available strategies and legacy aliases. |
| `GET` | `/retrieval/health` | Backend, reranker and pgvector diagnostics. |

Request body (all fields except `query` are optional):

```json
{
  "query": "which error code appears when the gateway fails",
  "strategy": "hybrid",
  "top_k": 5,
  "rerank": false,
  "multi_query": false,
  "expand_parents": false,
  "diversify": true,
  "max_per_document": 2,
  "filters": {"mime_types": ["text/plain"], "version_policy": "current"}
}
```

Each result reports the document, version, chunk, page, section, both retrieval
scores, the RRF score, the reranker score when used, the final rank and an
`explanation` built from those real values. `timings` reports preprocessing,
dense, lexical, fusion, expansion, rerank and total milliseconds.
The response also reports `candidate_counts`, `queries`, `applied_filters` and
`warnings` (for example `reranker_unavailable`).

Filters: `document_ids`, `mime_types`, `uploaded_after`, `uploaded_before`,
`modified_after`, `modified_before`, `page_numbers`, `sections`, `author`,
`custom`, `version_policy` (`current` | `all` | `specific`) and
`document_version` (required for `specific`).

Each response also returns `original_query`, `processed_query`,
`query_expansions`, `timings`, `candidate_counts`, `warnings` and `reranked`.

### Strategy comparison

```json
POST /api/v1/evaluation/compare
{"dataset_name": "nexus_demo", "top_k": 3}
```

Runs `semantic_only`, `lexical_only`, `hybrid`, `hybrid_rerank` and
`hybrid_multi_query` over the same dataset. The response has per-strategy
metrics, per-case rows, latency, candidate counts and `best_by_metric`.

### Feedback, quality and export

```json
POST /api/v1/retrieval/feedback
{"rating": "relevant", "chunk_id": "<uuid>"}

GET /api/v1/retrieval/quality?window_days=7
GET /api/v1/retrieval/feedback/export?window_days=30&limit=500
```

`rating` is `relevant`, `partially_relevant` or `not_relevant`. At least one of
`event_id`, `chunk_id` or `document_id` is required and must belong to the
caller's workspace. The quality summary stores no query text; the export removes
all tenant identifiers and reduces dates to the day.

## Conventions

* `X-Workspace-ID` selects the workspace inside the caller's organization.
* `X-Request-ID` is echoed back; send one to correlate client and server logs.
* Pagination is `page`/`size` with `total` and `pages` in the payload.
* Timestamps are ISO-8601 UTC.
