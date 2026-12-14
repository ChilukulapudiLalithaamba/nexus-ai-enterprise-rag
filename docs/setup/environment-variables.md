# Environment variables

Every variable below is read by code in this repository. Nothing is invented, and
variables the code does not use are listed as unused at the end.

* **Backend** variables go in `.env` at the repository root. They are read by
  `Settings` in `services/api-gateway/app/core/config.py`.
* **Frontend** variables go in `apps/frontend/.env.local` (development) or are
  build arguments (Docker).
* **Compose** variables are read by `docker compose` from the root `.env` for
  `${VAR}` substitution; the Python application never reads them.

Columns: **Req** = required for a normal local run. **Sensitive** = must never be
committed or logged.

## 1. General

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `ENVIRONMENT` | Selects `development`, `test` or `production`. `production` refuses the example secret. | No (`development`) | `development` | Backend | No | No |
| `APP_NAME` | Shown in the OpenAPI title and `/health`. | No | `NEXUS AI` | Backend | No | No |
| `APP_VERSION` | Reported by `/health` and `/`. | No | `0.1.0` | Backend | No | No |
| `DEBUG` | Extra debugging flag. | No (`false`) | `false` | Backend | Yes | No |
| `LOG_LEVEL` | `CRITICAL`, `ERROR`, `WARNING`, `INFO`, `DEBUG`. Invalid values stop startup. | No (`INFO`) | `INFO` | Backend | No | No |
| `LOG_JSON` | `true` = one JSON object per line; `false` = readable console output. | No (`true`) | `false` | Backend | Yes | No |
| `DOCS_ENABLED` | Publishes `/docs`, `/redoc`, `/openapi.json`. | No (`true`) | `true` | Backend | No | No |

## 2. HTTP

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `CORS_ORIGINS` | Comma-separated browser origins. `*` disables credentialed CORS. | No | `http://localhost:3000,http://127.0.0.1:3000` | Backend | No | No |
| `MAX_REQUEST_BYTES` | Hard request-body ceiling. | No (`67108864`) | `67108864` | Backend | No | No |
| `RATE_LIMIT_ENABLED` | Turns the in-process limiter on or off. | No (`true`) | `true` | Backend | Yes | No |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | Limiter budget per client. | No (`120`) | `120` | Backend | Yes | No |
| `TRUSTED_HOSTS` | Comma-separated `Host` allowlist. `*` disables the check. | No (`*`) | `app.example.com` | Backend | No | No |

## 3. Security

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `SECRET_KEY` | Signs JWTs. JWT signing key, 32+ characters. **Required in production.** | Yes | `python -c "import secrets; print(secrets.token_urlsafe(48))"` | Backend | No | **Yes** |
| `JWT_ALGORITHM` | Signing algorithm allowlist (`HS256`). | No | `HS256` | Backend | No | No |
| `JWT_ISSUER` | `iss` claim. | No | `nexus-ai` | Backend | No | No |
| `JWT_AUDIENCE` | `aud` claim. | No | `nexus-ai-api` | Backend | No | No |
| `ACCESS_TOKEN_TTL_MINUTES` | Access-token lifetime, 1–1440. | No (`15`) | `15` | Backend | No | No |
| `REFRESH_TOKEN_TTL_DAYS` | Refresh-token lifetime, 1–90. | No (`7`) | `7` | Backend | No | No |
| `MAX_FAILED_LOGINS` | Failed logins before lockout. | No (`5`) | `5` | Backend | No | No |
| `LOCKOUT_MINUTES` | Lockout duration. | No (`15`) | `15` | Backend | No | No |

## 4. Database

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `DATABASE_URL` | SQLAlchemy async URL. SQLite for a laptop, PostgreSQL for production. | No (`sqlite+aiosqlite:///./data/nexus.db`) | `postgresql+asyncpg://nexus:<password>@localhost:5432/nexus` | Backend | No | Contains a password |
| `DATABASE_ECHO` | Logs every SQL statement. | No (`false`) | `false` | Backend | Yes | No |
| `DATABASE_POOL_SIZE` | Pool size, 1–50. | No (`5`) | `5` | Backend | No | No |
| `DATABASE_MAX_OVERFLOW` | Extra connections above the pool, 0–100. | No (`10`) | `10` | Backend | No | No |
| `DATABASE_STATEMENT_TIMEOUT_MS` | Statement timeout in milliseconds. | No (`15000`) | `15000` | Backend | No | No |
| `AUTO_CREATE_TABLES` | Creates tables at startup. `false` in any container or shared database. | No (`true`) | `false` | Backend | Yes | No |

## 5. Uploads and storage

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `STORAGE_BACKEND` | Only `local` is implemented. | No (`local`) | `local` | Backend | No | No |
| `STORAGE_PATH` | Upload root; relative paths resolve from the repository root. | No (`./data/documents`) | `/data/documents` in Docker | Backend | No | No |
| `MAX_UPLOAD_BYTES` | Per-document size ceiling. | No (`26214400`) | `26214400` | Backend | No | No |
| `ALLOWED_EXTENSIONS` | Comma-separated, each starting with a dot. | No | `.pdf,.docx,.txt,.md,.csv` | Backend | No | No |

## 6. Ingestion

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `INGESTION_RUN_MODE` | `inline` (deterministic) or `background` (asyncio task in the API). | No (`inline`) | `inline` | Backend | No | No |
| `INGESTION_MAX_ATTEMPTS` | Retries per job. | No (`3`) | `3` | Backend | No | No |
| `CHUNK_SIZE` | Target chunk size, 200–8000. | No (`1000`) | `1000` | Backend | No | No |
| `CHUNK_OVERLAP` | Overlap; must be smaller than `CHUNK_SIZE`. | No (`150`) | `150` | Backend | No | No |
| `MIN_CHUNK_CHARS` | Drops fragments below this length. | No (`80`) | `80` | Backend | No | No |
| `CHUNKING_STRATEGY` | `fixed`, `recursive`, `paragraph`, `sentence`, `heading`, `semantic`, `parent_child`. | No (`sentence`) | `sentence` | Backend | No | No |
| `CHUNK_MAX_CHARS` | Upper bound for one chunk; at least `CHUNK_SIZE`. | No (`8000`) | `8000` | Backend | No | No |
| `MAX_CHUNKS_PER_DOCUMENT` | Hard cap per document. | No (`5000`) | `5000` | Backend | No | No |
| `PARENT_CHILD_CHUNKING` | Enables parent/child pairs. | No (`false`) | `false` | Backend | No | No |
| `CHUNK_LANGUAGE` | Optional BCP-47 tag; empty means auto. | No | `en` | Backend | No | No |
| `DUPLICATE_POLICY` | `reject`, `reuse` or `version` on the same SHA-256. | No (`reuse`) | `reuse` | Backend | No | No |
| `OCR_ENABLED` | OCR for scanned PDFs. Needs Tesseract + pytesseract + pillow, which are not installed. | No (`false`) | `false` | Backend | Yes | No |
| `OCR_LANGUAGE` | Tesseract language pack. | No (`eng`) | `eng` | Backend | Yes | No |

## 7. Retrieval

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `RETRIEVAL_TOP_K` | Results per search, 1–50. | No (`8`) | `8` | Backend | No | No |
| `RETRIEVAL_RRF_K` | Reciprocal-rank-fusion constant. | No (`60`) | `60` | Backend | No | No |
| `RETRIEVAL_CANDIDATE_MULTIPLIER` | Candidates per requested result. | No (`4`) | `4` | Backend | No | No |
| `RETRIEVAL_CANDIDATE_LIMIT` | Bounded candidate window. | No (`2000`) | `2000` | Backend | No | No |
| `RETRIEVAL_DENSE_WEIGHT` | Dense score weight; `0` disables the branch. | No (`1.0`) | `1.0` | Backend | No | No |
| `RETRIEVAL_LEXICAL_WEIGHT` | Lexical score weight. Both weights `0` is rejected. | No (`1.0`) | `1.0` | Backend | No | No |
| `RETRIEVAL_MAX_QUERIES` | Multi-query cap. | No (`4`) | `4` | Backend | No | No |
| `RETRIEVAL_MAX_PER_DOCUMENT` | Diversity cap per document. | No (`2`) | `2` | Backend | No | No |
| `RETRIEVAL_MAX_PARENT_CHARS` | Parent-expansion budget. | No (`4000`) | `4000` | Backend | No | No |
| `RETRIEVAL_EXPAND_PARENTS` | Returns parent chunks instead of children. | No (`false`) | `false` | Backend | No | No |
| `RETRIEVAL_MULTI_QUERY` | Enables query rewriting before search. | No (`false`) | `false` | Backend | No | No |
| `RETRIEVAL_TIMEOUT_SECONDS` | One search, all stages; exceeding it returns `503`. | No (`10`) | `10` | Backend | No | No |
| `RETRIEVAL_MIN_SCORE` | Optional dense cosine floor. | No (unset) | `0.2` | Backend | No | No |

## 8. Reranking and context

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `RERANK_ENABLED` | Legacy switch; `true` means lexical reranking. | No (`false`) | `false` | Backend | No | No |
| `RERANKER_MODE` | `none`, `lexical` or `cross_encoder`; wins over `RERANK_ENABLED`. | No (`none`) | `lexical` | Backend | No | No |
| `RERANKER_MODEL` | Cross-encoder name; requires `sentence-transformers`, not installed. | No | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Backend | Yes | No |
| `RERANKER_TOP_N` | Reranked candidates kept. | No (`20`) | `20` | Backend | No | No |
| `RERANKER_THRESHOLD` | Optional minimum reranker score. | No (unset) | `0.3` | Backend | No | No |
| `RERANKER_DEVICE` | `cpu` or `cuda`. | No (`cpu`) | `cpu` | Backend | No | No |
| `RERANKER_BATCH_SIZE` | Batch size. | No (`16`) | `16` | Backend | No | No |
| `RERANKER_MAX_CANDIDATES` | Candidates sent to the reranker. | No (`50`) | `50` | Backend | No | No |
| `MAX_CONTEXT_TOKENS` | Prompt context budget. | No (`1800`) | `1800` | Backend | No | No |

## 9. Language model

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `LLM_PROVIDER` | `extractive` (offline default), `ollama`, `openai_compatible`. | No (`extractive`) | `ollama` | Backend | No | No |
| `LLM_MODEL` | Model name; `extractive-baseline` for the offline provider. | No (`extractive-baseline`) | `llama3.2:3b` | Backend | No | No |
| `LLM_BASE_URL` | Provider base URL. Required for `openai_compatible`. | No (`http://localhost:11434`) | `http://host.docker.internal:11434` in Docker | Backend | No | No |
| `LLM_API_KEY` | API key for an OpenAI-compatible endpoint. Not used by Ollama. | No | `sk-…` | Backend | No | **Yes** |
| `LLM_TEMPERATURE` | Sampling temperature, 0.0–2.0. | No (`0.0`) | `0.0` | Backend | No | No |
| `LLM_MAX_TOKENS` | Answer token cap. | No (`512`) | `512` | Backend | No | No |
| `LLM_TIMEOUT_SECONDS` | Response timeout for one generation. | No (`120`) | `120` | Backend | No | No |
| `LLM_CONNECT_TIMEOUT_SECONDS` | Connection timeout. | No (`5`) | `5` | Backend | No | No |
| `LLM_MAX_ATTEMPTS` | Attempts on transient failure. | No (`2`) | `2` | Backend | No | No |
| `LLM_RETRY_BACKOFF_SECONDS` | Backoff between attempts. | No (`0.5`) | `0.5` | Backend | No | No |

## 10. Grounded RAG

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `RAG_HISTORY_MESSAGES` | Previous messages sent to the model. | No (`6`) | `6` | Backend | No | No |
| `RAG_HISTORY_CHARS` | Character cap per history message. | No (`800`) | `800` | Backend | No | No |
| `RAG_CONTEXT_MAX_ITEMS` | Evidence items per prompt. | No (`6`) | `6` | Backend | No | No |
| `RAG_CONTEXT_MAX_PER_DOCUMENT` | Source diversity per prompt. | No (`2`) | `2` | Backend | No | No |
| `RAG_CONTEXT_MIN_SCORE` | Drops weak evidence. | No (`0.0`) | `0.0` | Backend | No | No |
| `RAG_CONVERSATION_TTL_DAYS` | Conversation expiry; `0` disables. | No (`30`) | `30` | Backend | No | No |

## 11. Agents and approvals

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `AGENT_CHECKPOINT_PATH` | SQLite file for LangGraph checkpoints. | No (`./data/agent_checkpoints.sqlite`) | `/data/agent/agent_checkpoints.sqlite` in Docker | Backend | No | No |
| `AGENT_MAX_STEPS` | Graph-node bound, 4–40. | No (`12`) | `12` | Backend | No | No |
| `AGENT_MAX_ITERATIONS` | Extra retrieval rounds. | No (`2`) | `2` | Backend | No | No |
| `AGENT_MAX_SUBTASKS` | Plan size. | No (`4`) | `4` | Backend | No | No |
| `AGENT_MAX_EVIDENCE` | Evidence cap. | No (`8`) | `8` | Backend | No | No |
| `AGENT_EXECUTION_TIMEOUT_SECONDS` | Whole-run timeout. | No (`180`) | `180` | Backend | No | No |
| `AGENT_APPROVAL_ENABLED` | Human approval for risky actions. | No (`true`) | `true` | Backend | No | No |
| `AGENT_APPROVAL_RISK_LEVELS` | Comma-separated `low`, `medium`, `high`. | No (`high`) | `high` | Backend | No | No |
| `AGENT_APPROVAL_ACTION_TYPES` | Empty means every action type. | No (empty) | `send_email` | Backend | No | No |
| `AGENT_APPROVAL_EXPIRES_MINUTES` | Approval lifetime. | No (`1440`) | `1440` | Backend | No | No |

## 12. Embeddings and the vector index

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `EMBEDDING_PROVIDER` | `hashing` (offline default), `ollama`, `sentence_transformers`. | No (`hashing`) | `hashing` | Backend | No | No |
| `EMBEDDING_MODEL` | Model name; must belong to the chosen provider. | No (`hashing-lexical`) | `hashing-lexical` | Backend | No | No |
| `EMBEDDING_DIMENSIONS` | **Must be `384`** — the column is fixed by migration `0001`. | No (`384`) | `384` | Backend | No | No |
| `EMBEDDING_BASE_URL` | Ollama URL for the `ollama` provider. | No | `http://localhost:11434` | Backend | No | No |
| `EMBEDDING_BATCH_SIZE` | Batch size. | No (`32`) | `32` | Backend | No | No |
| `EMBEDDING_MAX_ATTEMPTS` | Retries per batch. | No (`3`) | `3` | Backend | No | No |
| `EMBEDDING_INDEX_ON_INGEST` | Writes embedding rows during ingestion. | No (`true`) | `true` | Backend | No | No |
| `EMBEDDING_INDEX_TYPE` | `hnsw`, `ivfflat` or `flat` (PostgreSQL index kind and state). | No (`hnsw`) | `hnsw` | Backend | No | No |
| `RETRIEVAL_HNSW_EF_SEARCH` | pgvector query-time recall/speed trade-off. | No (`40`) | `40` | Backend | No | No |
| `EMBEDDING_INDEX_HNSW_M` | HNSW `m`. | No (`16`) | `16` | Backend | No | No |
| `EMBEDDING_INDEX_HNSW_EF_CONSTRUCTION` | HNSW build parameter. | No (`64`) | `64` | Backend | No | No |
| `EMBEDDING_INDEX_IVFFLAT_LISTS` | IVFFlat lists. | No (`100`) | `100` | Backend | No | No |
| `EMBEDDING_JOB_RUN_MODE` | `inline` or `background`. | No (`inline`) | `inline` | Backend | No | No |
| `EMBEDDING_JOB_MAX_ATTEMPTS` | Retries per embedding job. | No (`3`) | `3` | Backend | No | No |
| `EMBEDDING_WORKER_CONCURRENCY` | In-process job concurrency, 1–8. | No (`1`) | `1` | Backend | No | No |
| `ORCHESTRATOR_PREFER_LANGGRAPH` | Prefers the LangGraph orchestrator when installed. | No (`false`) | `false` | Backend | No | No |

## 13. Audit, observability and evaluation

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `AUDIT_ENABLED` | Writes audit events in the caller's transaction. | No (`true`) | `true` | Backend | No | No |
| `OTEL_ENABLED` | In-process OpenTelemetry spans. | No (`false`) | `false` | Backend | Yes | No |
| `OTEL_ENDPOINT` | Recorded in the log line when tracing is enabled. **No exporter is bundled**, so nothing is sent. | No | (unset) | Backend | Yes | No |
| `DATASETS_DIR` | Evaluation dataset root. | No (`benchmarks/datasets`) | `benchmarks/datasets` | Backend | No | No |

## 14. Frontend

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | Browser API base. Inlined at build time. Use `/api/v1` for same-origin proxy mode. | Yes | `http://127.0.0.1:8000/api/v1` or `/api/v1` | Frontend | No | No |
| `API_PROXY_TARGET` | Server-side rewrite target for `/api/*`, `/docs`, `/openapi.json`. Read at build time. | Only in proxy mode | `http://127.0.0.1:8000` (host) / `http://api:8000` (Docker) | Frontend | No | No |
| `NEXT_ALLOWED_DEV_ORIGINS` | Extra hostnames allowed to load dev assets. | No | `preview.example.dev` | Frontend | Yes | No |

## 15. Docker Compose only

Read by `docker compose` for `${VAR}` substitution. The Python application does
**not** read these; the `db` container does.

| Name | Purpose | Req | Example | Scope | Dev-only | Sensitive |
| --- | --- | --- | --- | --- | --- | --- |
| `POSTGRES_DB` | Database name created on first start. | No (`nexus`) | `nexus` | Compose | Local default | No |
| `POSTGRES_USER` | Database superuser. | No (`nexus`) | `nexus` | Compose | Local default | No |
| `POSTGRES_PASSWORD` | Database password. **Required**; Compose refuses to start without it. No default on purpose. | Yes for Compose | `python -c "import secrets; print(secrets.token_urlsafe(24))"` | Compose | No | **Yes** |

The following names are also substituted in Compose and inherit the meaning
above: `ENVIRONMENT`, `SECRET_KEY`, `DATABASE_POOL_SIZE`, `LOG_JSON`, `LOG_LEVEL`,
`DOCS_ENABLED`, `CORS_ORIGINS`, `RATE_LIMIT_ENABLED`,
`RATE_LIMIT_REQUESTS_PER_MINUTE`, `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`,
`EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `AUDIT_ENABLED`, `OTEL_ENABLED`,
`NEXT_PUBLIC_API_URL`, `API_PROXY_TARGET`, `NEXT_ALLOWED_DEV_ORIGINS`.

## 16. Defined but unused

| Name | Status |
| --- | --- |
| `REQUEST_TIMEOUT_SECONDS` | Present in `Settings` (default `120`) but no middleware or router reads it. Do not rely on it as a request timeout. |
| `OTEL_ENDPOINT` | Logged only; no OTLP exporter is installed. |

## 17. Secrets policy

1. `.env` and `apps/frontend/.env.local` are in `.gitignore` and in
   `.dockerignore`. Never commit them.
2. Generate `SECRET_KEY` and `POSTGRES_PASSWORD` with `secrets.token_urlsafe`.
   Do not reuse a value from any documentation.
3. `ENVIRONMENT=production` makes the application refuse the example secret.
4. In a deployment, inject secrets from a secret manager or the platform's
   environment, never from an image layer or a Compose file.
5. `Settings.safe_dict()` never includes a secret, and logs are redacted before
   they are written.
