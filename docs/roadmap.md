# Roadmap

Status language: **done** = implemented and verified, **partial** = implemented
with a documented limit, **planned** = not implemented.

## Phase 0 — Foundation (this repository)

| Item | Status |
| --- | --- |
| Modular monolith, 9 bounded contexts, shared kernel | done |
| Identity, RBAC, tenant isolation, refresh rotation | done |
| Document upload, validation, dedupe, versioning, storage | done |
| Ingestion pipeline with job states and idempotency | done |
| Hybrid retrieval + RRF, citations, refusal on weak context | done |
| Evaluation harness with a 3-document dataset | partial (small corpus) |
| Audit trail, health/readiness, metrics, structured logs | done |
| Alembic migration for the whole schema | done |
| Next.js dashboard, 9 pages, light/dark | done |
| CI workflow, dependency scan, Windows setup guide | done |
| PostgreSQL + pgvector production path | partial (code exists, not run here) |
| Docker Compose, image builds | planned (files exist, never executed) |

## Phase 1 — Enterprise ingestion

* Connectors: SharePoint/OneDrive, Google Drive, Confluence, Notion, S3.
* Incremental sync with change tokens; per-source cursors and deletion detection.
* Format coverage: `.xlsx`, `.pptx`, images with OCR on by default, email.
* Extraction quality: table-aware chunking, heading hierarchy, page anchors that
  survive chunking.
* Background worker process (Celery/Arq/RQ) with retries, dead-letter queue and
  observable job metrics.
* Virus scanning hook before storage.

## Phase 2 — Retrieval quality

* Neural embeddings by default (local sentence-transformers or Ollama), with a
  documented re-index runbook and versioned embedding models.
* Query understanding: rewriting, decomposition, multi-query expansion.
* Reranking with a cross-encoder when the hardware allows it.
* Per-tenant index tuning and eval-driven defaults.
* Citation spans that highlight the exact sentence in the source document.

## Phase 3 — Answer quality and trust

* Generative provider by default, with prompt-injection and PII filters in front.
* Answer verification: claim-level support checks against cited chunks.
* Honest "not found" behaviour extended to partial answers.
* Human feedback loop that feeds evaluation datasets.
* Larger evaluation corpus (100+ questions), with regression gates in CI.

## Phase 4 — Enterprise controls

* SSO (OIDC/SAML), SCIM provisioning, MFA.
* Fine-grained ACLs per document and per collection.
* Retention policies, legal hold, right-to-erasure workflow.
* Audit export, SIEM forwarding, tamper-evident log chaining.
* Encryption at rest, KMS-backed key rotation.

## Phase 5 — Operations

* PostgreSQL in production, with backups, PITR and migration runbooks.
* Horizontal scaling: shared rate limiting, shared cache, external job queue.
* OpenTelemetry export to a collector, dashboards and alerting.
* Load testing and capacity model.
* Docker images and Kubernetes manifests, then a managed deployment path.

## Phase 6 — Product surface

* Workspace and collection management UI, document preview with citations.
* Admin console: members, roles, quotas, usage.
* API keys for programmatic access with scopes.
* Usage analytics and cost reporting per workspace.
