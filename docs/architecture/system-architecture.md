# System architecture

NEXUS AI is an enterprise knowledge intelligence platform: documents are uploaded
into a workspace, processed into embedded chunks, retrieved with hybrid search and
used to produce citation-grounded answers.

The v1 deployment is a **modular monolith**: one FastAPI process (the API gateway)
composes nine bounded contexts that live in `services/`. Each context has its own
domain, application and infrastructure layers, and communicates with the others
through explicit interfaces (ports) and shared contracts. This keeps deployment
simple on a laptop while preserving service boundaries for a later split.

```mermaid
flowchart TB
    subgraph Client
        UI["Next.js dashboard<br/>(apps/frontend)"]
    end

    subgraph Gateway["API gateway (services/api-gateway)"]
        MW["Middleware<br/>request ID · rate limit · CORS · size limit"]
        ERR["Exception handlers<br/>consistent envelopes"]
        RT["/api/v1 routers"]
    end

    subgraph Contexts["Bounded contexts (modular monolith)"]
        ID["Identity<br/>users · orgs · workspaces · sessions"]
        DOC["Documents<br/>metadata · versions · secure storage"]
        ING["Ingestion<br/>extract · clean · chunk · embed · index"]
        RET["Retrieval<br/>dense · sparse · hybrid RRF · rerank"]
        ORC["AI orchestrator<br/>rewrite · context · prompt · citations"]
        GEN["Generation<br/>answers · conversations"]
        EVA["Evaluation<br/>datasets · metrics · runs"]
        AUD["Audit<br/>append-only events"]
    end

    subgraph Packages["Shared packages"]
        COM["common<br/>kernel · DB · errors"]
        CON["contracts<br/>API schemas"]
        SEC["security<br/>argon2 · JWT · RBAC · tenant"]
        OBS["observability<br/>logs · metrics · tracing"]
        AIC["ai-core<br/>LLM · embeddings · tokens"]
    end

    subgraph Infra["Infrastructure"]
        PG[("PostgreSQL 16<br/>+ pgvector + FTS")]
        FS[["Local file storage"]]
        OLL["Ollama (optional)"]
    end

    UI -->|"HTTPS / JSON"| MW
    MW --> ERR --> RT
    RT --> ID & DOC & ING & RET & GEN & EVA & AUD
    GEN --> ORC --> RET
    GEN --> AIC
    ING --> AIC
    RET --> AIC
    DOC --> FS
    ING --> FS
    ID & DOC & ING & GEN & EVA & AUD --> PG
    AIC -.->|"optional"| OLL
    COM & CON & SEC & OBS -.-> Contexts
```

## Component responsibilities

| Component | Owns | Does not do |
| --- | --- | --- |
| API gateway | Routing, auth resolution, rate limits, error envelopes, CORS, metrics | Business rules, SQL |
| Identity | `organizations`, `users`, `workspaces`, `memberships`, `refresh_tokens` | Document access rules beyond membership |
| Documents | `documents`, `document_versions`, file bytes | Text extraction, chunking |
| Ingestion | `ingestion_jobs`, `document_chunks` writes | Answer generation |
| Retrieval | Read-only queries over chunks + documents | Index writes |
| AI orchestrator | Prompt/context/citation logic | HTTP, persistence |
| Generation | `conversations`, `messages`, answer flow | Retrieval scoring |
| Evaluation | `evaluation_runs` | Production answer path |
| Audit | `audit_events` | Authorization decisions |

## Dependency rule

```
apps/frontend  →  HTTP  →  services/api-gateway  →  services/*  →  packages/*
```

`packages/common` is the shared kernel and imports nothing from the project.
`packages/contracts` imports `nexus_common`. `packages/security` and
`packages/observability` import `nexus_common`. `packages/ai-core` imports
`nexus_common` only. No package imports a service, so there are no cycles.

## Request path

1. Client sends `POST /api/v1/chat/query` with an access token and `X-Workspace-ID`.
2. `RateLimitMiddleware` and `RequestContextMiddleware` assign IDs and headers.
3. `get_tenant` validates the JWT, reloads the user and membership from the
   database (so revoked roles take effect immediately) and binds a `TenantContext`.
4. The route calls `GenerationService.ask`, which uses the orchestrator and the
   retrieval service.
5. Errors become envelopes; unexpected errors are logged with the request ID and
   returned as a generic 500.

## Why a modular monolith

* CPU-only laptop: one process, one database, no container runtime needed.
* Clear boundaries now, low operational cost; the same code can be split into
  services later because each context already has ports and adapters.
* Tests run against a temporary SQLite file in about 15 seconds.

## Limits of this foundation

* No message broker. Events exist as Pydantic contracts and are dispatched
  in-process only.
* No distributed rate limiter; the limiter is per process.
* File storage is the local filesystem; object storage needs a new adapter.
* One embedding dimension (384) is fixed by the v1 migration.
