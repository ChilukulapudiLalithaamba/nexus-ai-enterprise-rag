# Database architecture

## Tables

The v1 schema has 34 tables created by Alembic migrations `0001`–`0010`.

| Group | Tables |
| --- | --- |
| Identity | `users`, `organizations`, `workspaces`, `memberships`, `refresh_tokens`, `password_reset_tokens`, `invitations`, `roles`, `permissions`, `role_permissions` |
| Documents | `documents`, `document_versions`, `document_chunks` |
| Ingestion | `ingestion_jobs`, `ingestion_events` |
| Embeddings | `embedding_records`, `embedding_jobs` |
| Conversations | `conversations`, `messages`, `message_citations` |
| Agents | `agent_executions`, `agent_steps`, `agent_checkpoints`, `agent_approvals`, `approval_policies` |
| Evaluation | `evaluation_runs`, `evaluation_cases` |
| Quality | `retrieval_quality_events`, `retrieval_feedback`, `answer_feedback` |
| Audit | `audit_events` |
| Observability | `observability_traces`, `observability_spans`, `observability_metrics`, `observability_errors`, `observability_alerts` |

## Key relationships

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ WORKSPACES : contains
    ORGANIZATIONS ||--o{ MEMBERSHIPS : grants
    USERS ||--o{ MEMBERSHIPS : holds
    WORKSPACES ||--o{ DOCUMENTS : owns
    DOCUMENTS ||--o{ DOCUMENT_VERSIONS : has
    DOCUMENT_VERSIONS ||--o{ DOCUMENT_CHUNKS : splits
    INGESTION_JOBS }o--|| DOCUMENTS : processes
    DOCUMENT_CHUNKS ||--o{ EMBEDDING_RECORDS : indexed_as
    WORKSPACES ||--o{ CONVERSATIONS : holds
    CONVERSATIONS ||--o{ MESSAGES : contains
    MESSAGES ||--o{ MESSAGE_CITATIONS : cites
    WORKSPACES ||--o{ AGENT_EXECUTIONS : runs
    AGENT_EXECUTIONS ||--o{ AGENT_STEPS : records
    AGENT_EXECUTIONS ||--o{ AGENT_APPROVALS : requires
    ORGANIZATIONS ||--o{ EVALUATION_RUNS : measures
```

## Isolation

* Every tenant-owned row carries `organization_id`, and most carry
  `workspace_id`.
* Services filter on both values from the `TenantContext`; a mismatch raises
  `NotFoundError` (not `403`) for other tenants.
* Membership is one table. `workspace_id IS NULL` means organization-level;
  a set value means workspace-level.
* Foreign keys use `ON DELETE CASCADE` where child rows cannot outlive the parent.

## SQLite and PostgreSQL

| Concern | SQLite | PostgreSQL + pgvector |
| --- | --- | --- |
| Development | Default, zero setup | Optional |
| Vectors | Stored as JSON/text, cosine in Python | `vector(384)` column and HNSW index |
| Lexical | BM25 in Python | PostgreSQL full-text search |
| Migrations | Same Alembic chain | Same Alembic chain |
| Verified here | Yes | No — not installed |

See [database setup](../setup/database-setup.md) and
[database deep dive](database.md).

## Migrations

| Revision | Content |
| --- | --- |
| `0001` | Initial schema |
| `0002` | RBAC catalog and invitations |
| `0003` | Password reset tokens |
| `0004` | Embedding records |
| `0005` | Phase 3 columns |
| `0006` | Retrieval quality |
| `0007` | Conversations and citations |
| `0008` | Agents and approvals |
| `0009` | Answer and execution feedback |
| `0010` | Observability telemetry |

`alembic check` reports no drift, and `upgrade head → downgrade base → upgrade
head` succeeds on SQLite.
