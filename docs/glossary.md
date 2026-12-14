# Glossary

| Term | Meaning in NEXUS AI |
| --- | --- |
| **Access token** | Short-lived JWT (15 minutes) that authorizes API calls. |
| **Abstention** | A deliberate answer that says the documents do not support an answer. |
| **Agent** | A bounded step in a research workflow (planner, researcher, critic, …). |
| **Approval** | A recorded human decision that releases or stops a paused agent result. |
| **Argon2id** | Password hashing function used by the identity service. |
| **Audit event** | Append-only record of an action: who, what, when, outcome. |
| **Chunk** | A piece of a document stored with an ordinal, offsets and optional page. |
| **Citation** | A link from an answer claim to a stored chunk with a verbatim quote. |
| **Context assembly** | Selecting and ordering evidence for the generation prompt. |
| **Dense retrieval** | Vector similarity search over embeddings. |
| **Embedding** | Numeric vector representing text; 384 dimensions in v1. |
| **Evidence** | A retrieved chunk with source metadata used to justify an answer. |
| **Extractive provider** | Deterministic default generator that quotes retrieved text instead of using a model. |
| **Grounding** | Restricting an answer to provided evidence. |
| **Hybrid retrieval** | Combining dense and lexical results, fused with RRF. |
| **Ingestion** | Extraction → chunking → metadata → embeddings → index. |
| **Lexical retrieval** | Keyword search with BM25 scoring. |
| **Membership** | A user's role inside an organization, optionally scoped to a workspace. |
| **Multi-tenancy** | One deployment serves many organizations with strict data isolation. |
| **pgvector** | PostgreSQL extension for vector columns and ANN indexes. |
| **RRF** | Reciprocal Rank Fusion: merges ranked lists by rank, not raw score. |
| **Refresh token** | Long-lived token (7 days) exchanged for a new access token; rotates on use. |
| **Reranker** | Optional second-stage scorer that reorders candidates. |
| **RBAC** | Role-based access control: roles map to permission strings. |
| **Span** | A timed sub-operation inside a trace. |
| **Tenant context** | The organization, workspace, user and role resolved for a request. |
| **Trace** | One recorded operation with duration, status and identifiers. |
| **Workspace** | A container for documents and conversations inside an organization. |
