# Backend architecture

## Layers

| Layer | Location | Responsibility |
| --- | --- | --- |
| HTTP | `services/api-gateway/app/api/v1` | Routing, contracts, status codes |
| Application | `services/*/application` | Use cases, permissions, transactions |
| Infrastructure | `services/*/infrastructure` | SQLAlchemy models, repositories, adapters |
| Shared | `packages/*` | Common types, contracts, security, observability, AI ports |

## Gateway pieces

* `app/main.py` — app factory, middleware, exception handlers, routers.
* `app/core/config.py` — Pydantic settings from `.env`.
* `app/core/container.py` — builds and starts every service.
* `app/core/deps.py` — `get_tenant`, `get_container`, pagination, client metadata.
* `app/core/middleware.py` — request context, body limit, rate limit, security headers.
* `app/core/errors.py` — error classes to HTTP responses and the response envelope.
* `app/api/v1/*` — auth, team, organizations, workspaces, invitations, documents,
  ingestion, embeddings, retrieval, chat, evaluation, audit, feedback,
  observability, agents and approvals.

## Conventions

* Routers are thin. Business rules live in application services.
* Services accept a `TenantContext` and call `tenant.require(Permission.X)`.
* A write use case opens one database transaction; audit writes share it.
* Pydantic contracts in `packages/contracts` define request and response shapes.
* Failures raise typed errors (`ValidationError`, `NotFoundError`,
  `PermissionDeniedError`, `ConflictError`, `ProviderUnavailableError`), which the
  gateway maps to the standard error envelope.

## Logging and tracing

Structured JSON logs include service, environment, request id, correlation id and
trace id. Sensitive fields are redacted. Errors are recorded in the observability
tables with a category and a sanitized message.

## Related

* [System architecture](system-architecture.md)
* [Authentication](authentication-architecture.md)
* [Observability](observability-architecture.md)
