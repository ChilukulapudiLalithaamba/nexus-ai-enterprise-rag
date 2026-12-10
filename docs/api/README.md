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
| GET | `/documents` | `document:read` | `page`, `size`, `search`, `status`, `workspace_id` |
| GET | `/documents/{id}` | `document:read` | Includes versions |
| GET | `/documents/{id}/chunks` | `document:read` | `limit` ≤ 200 |
| GET | `/documents/{id}/index-status` | `document:read` | Chunk/embedding counts |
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
| POST | `/chat/query` | `chat:execute` | Answer + citations |
| GET | `/chat/conversations` | `chat:read` | Recent conversations |
| GET | `/chat/conversations/{id}` | `chat:read` | Messages + stored citations |
| POST | `/chat/messages/{id}/feedback` | `chat:execute` | Stored as an audit event |

## Evaluation and audit

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/evaluation/datasets` | — |
| POST | `/evaluation/runs` | `evaluation:run` |
| GET | `/evaluation/runs` | `evaluation:read` |
| GET | `/evaluation/runs/{id}` | `evaluation:read` |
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

## Conventions

* `X-Workspace-ID` selects the workspace inside the caller's organization.
* `X-Request-ID` is echoed back; send one to correlate client and server logs.
* Pagination is `page`/`size` with `total` and `pages` in the payload.
* Timestamps are ISO-8601 UTC.
