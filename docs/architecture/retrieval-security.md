# Retrieval security

This page lists the retrieval controls and the tests that exercise them. It
covers Phase 3 and Phase 4 retrieval, quality and feedback.

## Controls

**Tenant scope.** The organization and workspace always come from the verified
token and membership, never from the request body. Every SQL statement filters
`organization_id` and `workspace_id`. Parent expansion repeats the check.

**Current version only.** The default is the current document version and
non-deleted, non-archived documents. Historical access requires an explicit
`version_policy`.

**Bound parameters.** Dense and lexical queries use bound parameters. Filter
values and query text never reach the SQL string. `document_ids`, `sections`,
`author` and `custom` filters are values, not fragments.

**Model scoping.** Dense search reads only vectors stored for the configured
model, version and dimension. Changing the embedding model cannot silently mix
incompatible vectors; the workspace must be re-indexed.

**Limits.** Query length 2000 characters, `top_k` ≤ 50, `candidate_limit` ≤ 500,
filters bounded per field, rerank candidates bounded, and one search must finish
within `RETRIEVAL_TIMEOUT_SECONDS` (default 10 s) or it fails with
`503 search_timeout`.

**Feedback scope.** A feedback row must point at a chunk, document or event in
the caller's workspace. Anything else returns `404` and reveals nothing. Summary
and export endpoints require `evaluation:read`.

**Data minimisation.** Retrieval events store a query fingerprint and length, not
the text. Anonymized exports remove tenant, user, document, chunk and query
identifiers and reduce timestamps to the day.

## Tests

`tests/integration/test_retrieval_security.py`:

* unauthenticated search, feedback and quality return 401;
* a document id from another organization returns no results;
* parent expansion cannot read another tenant's parent chunk;
* feedback cannot attach to another tenant's chunk or document;
* quality summaries and exports are tenant-scoped;
* SQL/NoSQL-style injection strings in queries and filters are inert;
* oversized query, `top_k`, `candidate_limit` and `min_score` are rejected;
* responses contain no tenant ids, storage paths or SQL errors.

Existing suites also cover cross-workspace document access and retrieval filters
(`tests/integration/test_documents_and_rag.py`).

## Residual risks

* Ranking quality can leak existence through timing differences. The timeout and
  bounded candidate window reduce, but do not remove, this side channel.
* Feedback comments are free text and may contain personal data. They are never
  exported, but operators should treat the table as sensitive.
* The API is the enforcement point. A direct database connection bypasses these
  controls; production must restrict database access.
* Rate limiting is in-process. A multi-replica deployment needs a shared limiter.
