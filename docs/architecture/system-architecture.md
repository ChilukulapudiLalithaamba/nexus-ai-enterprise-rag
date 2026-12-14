# System architecture

NEXUS AI is a modular monolith: one FastAPI process composes nine bounded
contexts and one Next.js dashboard calls it over HTTP. The boundaries are real
Python packages, not folders of convenience.

## Context map

```mermaid
flowchart LR
    UI["Next.js dashboard"] --> GW["api-gateway"]
    GW --> ID["identity"]
    GW --> DOC["documents"]
    GW --> ING["ingestion"]
    GW --> EMB["embeddings"]
    GW --> RET["retrieval"]
    GW --> GEN["generation"]
    GW --> AGT["agents + approvals"]
    GW --> EVA["evaluation"]
    GW --> AUD["audit"]
    GW --> OBS["observability"]
    GEN --> ORC["ai-orchestrator"]
    ORC --> RET
    AGT --> ORC
    DOC & ING & EMB & RET & GEN & AGT & EVA & AUD & OBS --> DB[("SQLite / PostgreSQL + pgvector")]
    DOC & ING --> FS[["Local file storage"]]
```

## Request path

1. The browser calls the typed client in `apps/frontend/src/lib/api/client.ts`.
2. `RequestContextMiddleware` binds request, correlation and trace ids, enforces
   the body limit, records a trace and measures duration.
3. `RateLimitMiddleware` applies the per-client budget.
4. `get_tenant` resolves the bearer token and the `X-Workspace-ID` header into a
   `TenantContext` (user, organization, workspace, role, permissions).
5. The router validates the request against a Pydantic contract and calls a
   service from the container.
6. The service enforces permissions and tenant scope, runs one transaction, and
   writes audit events inside that transaction.
7. `envelope()` wraps the result in the standard success or error shape.

## Dependency rule

`services/*/application` may import `packages/*` and their own infrastructure.
Services do not import each other's internals; shared behaviour goes through
`packages` or through the container, which wires ports to adapters.

## Composition

`app/core/container.py` builds every service with the same database, storage,
provider registry, metrics and observability objects. `scripts/dev_api.py`
adds the packages to `sys.path` before importing the app. There is no hidden
service discovery and no network hop between contexts.

## Deployment shape

One API process, one frontend process, one database and one storage directory.
SQLite is the development default. PostgreSQL + pgvector is the production
target. Both share the same SQLAlchemy models and Alembic migrations.

## Related

* [Backend architecture](backend-architecture.md)
* [Frontend architecture](frontend-architecture.md)
* [Database architecture](database-architecture.md)
* [Deep dive: service communication](service-communication.md)
* [Deep dive: RAG lifecycle](rag-lifecycle.md)
