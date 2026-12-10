# Database design

PostgreSQL 16 with the `pgvector` extension is the production target. SQLite runs
the same models for local development and CI; `EmbeddingVector` maps to
`vector(384)` on PostgreSQL and to JSON elsewhere.

## Entity relationships

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ WORKSPACES : contains
    ORGANIZATIONS ||--o{ MEMBERSHIPS : grants
    USERS ||--o{ MEMBERSHIPS : holds
    WORKSPACES ||--o{ MEMBERSHIPS : scopes
    USERS ||--o{ REFRESH_TOKENS : owns
    ORGANIZATIONS ||--o{ INVITATIONS : issues
    WORKSPACES ||--o{ INVITATIONS : targets
    USERS ||--o{ INVITATIONS : invites

    ROLES ||--o{ ROLE_PERMISSIONS : grants
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : granted_to

    ORGANIZATIONS ||--o{ DOCUMENTS : owns
    WORKSPACES ||--o{ DOCUMENTS : stores
    DOCUMENTS ||--o{ DOCUMENT_VERSIONS : versions
    DOCUMENT_VERSIONS ||--o{ DOCUMENT_CHUNKS : produces
    DOCUMENTS ||--o{ INGESTION_JOBS : processed_by
    DOCUMENT_VERSIONS ||--|| INGESTION_JOBS : idempotency_key

    WORKSPACES ||--o{ CONVERSATIONS : hosts
    CONVERSATIONS ||--o{ MESSAGES : contains

    ORGANIZATIONS ||--o{ AUDIT_EVENTS : records
    ORGANIZATIONS ||--o{ EVALUATION_RUNS : measures
```

## Table ownership

| Table | Owner service | Read by |
| --- | --- | --- |
| `organizations` | identity | all (tenant scoping) |
| `users` | identity | audit, documents (`uploaded_by`) |
| `workspaces` | identity | all |
| `memberships` | identity | identity only |
| `refresh_tokens` | identity | identity only |
| `roles` | identity | identity (reference catalog) |
| `permissions` | identity | identity (reference catalog) |
| `role_permissions` | identity | identity (reference catalog) |
| `invitations` | identity | identity only |
| `documents` | documents | ingestion, retrieval, generation |
| `document_versions` | documents | ingestion |
| `document_chunks` | documents (schema) / ingestion (writes) | retrieval, evaluation |
| `ingestion_jobs` | ingestion | api |
| `conversations`, `messages` | generation | generation |
| `audit_events` | audit | audit |
| `evaluation_runs` | evaluation | evaluation |

Only one service writes each table. Cross-service reads are explicit queries, not
shared repositories.

### Naming notes

The Phase 2 prompt names a few models differently from the tables in this
repository. The mapping is intentional and preserves the existing, tested
implementation:

| Prompt name | Repository table / model | Reason |
| --- | --- | --- |
| `OrganizationMembership` | `memberships` (workspace_id IS NULL) | unified membership (see above) |
| `WorkspaceMembership` | `memberships` (workspace_id set) | unified membership (see above) |
| `Role` | `roles` table + `Role` enum | enum is the runtime source of truth |
| `Permission` | `permissions` table + `Permission` enum | enum is the runtime source of truth |
| `RolePermission` | `role_permissions` | grant matrix |
| `RefreshTokenSession` | `refresh_tokens` / `RefreshToken` | existing name retained |
| `Invitation` | `invitations` | added in migration 0002 |
| `AuditLog` | `audit_events` / `AuditEvent` | existing name retained |

## Key decisions

* **UUID primary keys** generated in Python (`uuid4`) so any service can build
  an id before the row exists.
* **Timestamps** are stored in UTC with a `UTCDateTime` type that always returns
  timezone-aware values.
* **Soft deletion** on tenant-facing resources (`documents`, `organizations`,
  `workspaces`, `users`). Retrieval and listing always filter
  `deleted_at IS NULL`.
* **Tenant columns on every query**: `organization_id` and, where relevant,
  `workspace_id`, so isolation never depends on a join that could be forgotten.
* **Idempotency**: `document_chunks` is unique on
  `(document_version_id, ordinal)`; `ingestion_jobs` is unique on
  `document_version_id`; duplicates are detected by
  `(workspace_id, sha256)`.
* **Embeddings**: `vector(384)` with an HNSW cosine index on PostgreSQL.
* **Full-text search**: a GIN index on `to_tsvector('english', content)`; there
  is no stored tsvector column, so no trigger maintenance is needed.
* **Connection pooling**: `pool_size` / `max_overflow` from settings, `pre_ping`,
  statement timeout, and a bounded pool per process.

## Multi-tenant isolation strategy

* **Shared database, shared schema** (row-level tenant scoping). Every
  tenant-owned table carries `organization_id` (and `workspace_id` where
  relevant) as a non-null foreign key. Queries always filter on these columns;
  services never trust tenant identifiers from request bodies.
* **Request-scoped tenant context** is resolved once by the API gateway
  (token → membership → `TenantContext`) and stored in a context variable.
  Services read it for authorization and scope; cross-tenant access raises
  `PermissionDeniedError`.
* **Workspace scoping**: a token bound to one workspace cannot reach another
  workspace in the same organization; an organization-wide token
  (`workspace_id is None`) may act on any workspace of the organization.
* **Membership is unified**: the single `memberships` table covers both
  organization-level membership (`workspace_id IS NULL`) and workspace-level
  membership (`workspace_id` set). The unique constraint is on
  `(user_id, organization_id, workspace_id)`. This avoids duplicating the
  user/organization link and keeps one source of truth for roles.
* **RBAC catalog**: `roles`, `permissions` and `role_permissions` mirror the
  in-code `Role`/`Permission` enums and the role-permission matrix. The enums
  remain the runtime source of truth for performance; the tables provide a
  queryable, auditable copy and are seeded by migration `0002` (and by
  `create_all` in development).
* **Limitations**: row-level scoping is enforced in application code, not by
  database policies (no PostgreSQL RLS in v1). A bug that omits a filter can
  leak data across tenants. Mitigations: tenant columns are non-null, services
  are reviewed for scoping, and integration tests assert cross-tenant denial.
  True database-level isolation (separate schemas or databases per tenant) is a
  later phase.

## Migration strategy

* `alembic upgrade head` applies the schema. `0001_initial_schema` creates every
  core table, index and constraint, plus the pgvector extension and both search
  indexes on PostgreSQL. `0002_rbac_and_invitations` adds the RBAC catalog tables
  (`roles`, `permissions`, `role_permissions`) and `invitations`, and seeds the
  catalog from the in-code role-permission matrix.
* `alembic check` verifies that models and migrations agree; it is part of the CI
  workflow.
* One migration per change, reviewed like code. Never edit an applied migration.
* Destructive changes follow expand → migrate → contract, and are documented in
  an ADR.

```bash
# PowerShell
$env:DATABASE_URL = "postgresql+asyncpg://nexus:nexus@localhost:5432/nexus"
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m alembic check
```

## Indexes

| Index | Purpose |
| --- | --- |
| `ix_documents_workspace_id`, `ix_documents_organization_id` | tenant listing |
| `ix_documents_sha256` | duplicate detection |
| `ix_document_chunks_workspace_id` | scoped scan on SQLite |
| `ix_document_chunks_embedding_hnsw` (PostgreSQL) | approximate nearest neighbour |
| `ix_document_chunks_content_fts` (PostgreSQL) | keyword recall |
| `ix_ingestion_jobs_state`, `ix_ingestion_jobs_document_id` | job monitoring |
| `ix_audit_events_organization_created` | audit listing |
| `ix_messages_conversation_id` | conversation reads |
| `ix_users_email` (unique) | login lookup |

## Data volume assumptions (v1)

The defaults target a laptop: ~1 000 documents, ~50 000 chunks, one embedding
dimension. The SQLite path loads at most 2 000 candidate chunks per query for the
Python fallback; that is a documented development limit, not a production design.
