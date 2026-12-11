# Grounded RAG engine (Phase 5)

NEXUS AI answers only from documents in the caller's workspace. Every answer
comes with evidence and citations that can be checked again later. If the
evidence is missing or weak, the engine says so.

Phase 5 reuses the Phase 4 hybrid retrieval engine. It does not duplicate
retrieval.

## Pipeline

```mermaid
flowchart TD
    Q[Question] --> V[Validate request + tenant]
    V --> C[Load conversation history]
    C --> P[Query rewrite]
    P --> R[Phase 4 hybrid retrieval]
    R --> S[Candidate selection]
    S --> E[Context engineering<br/>diversity · dedupe · budget]
    E --> T{Evidence?}
    T -->|none| N[No-evidence answer]
    T -->|yes| PR[Strict prompt]
    PR --> L[Local LLM<br/>Ollama or extractive]
    L --> CI[Citation mapping]
    CI --> DB[Database citation check]
    DB --> F[Grounded response]
```

## Evidence and context engineering

The context builder (`ai_orchestrator.application.context`) turns ranked chunks
into a small evidence set:

* at most `RAG_CONTEXT_MAX_ITEMS` items (default 6);
* at most `RAG_CONTEXT_MAX_PER_DOCUMENT` per document (default 2), so one long
  document cannot fill the prompt;
* identical text is removed once;
* parent text is preferred when Phase 4 attached it, so a sentence keeps its
  section context;
* an item that does not fit the token budget is dropped, never cut in half;
* an optional compressor can shorten text before the budget check;
* every item keeps document id, version, page, section, scores and an evidence id
  (`E1`, `E2`, ...).

Structured evidence in the response:

```json
{
  "evidence_id": "E1",
  "chunk_id": "…",
  "document_id": "…",
  "document_title": "retention-policy",
  "document_version": 1,
  "page_number": null,
  "section_heading": null,
  "text": "Customer documents are retained for 365 days after upload.",
  "retrieval_strategy": "hybrid_rrf",
  "dense_score": 0.41,
  "sparse_score": 1.8,
  "rrf_score": 0.032,
  "rerank_score": null,
  "score": 0.032,
  "ordinal": 0
}
```

## Citations and verification

The model must write markers such as `[1]`, `[2]` or `[2][3]`. A citation is built
only for a marker that maps to a real evidence item. A marker that does not exist
is removed from the citation list and makes verification fail.

Two checks run before the answer is returned:

1. **In-memory check** (`verification.py`): markers exist, citations map to
   evidence, quote is a verbatim part of the evidence text, page and section
   match, evidence id matches.
2. **Database check** (generation service): the chunk exists in the caller's
   workspace, the chunk belongs to the cited document, the document is not
   deleted, the version number matches, and the quote still appears in the source
   (parent text when present).

`verification_status` is `verified`, `needs_revision` or `unverified`.
`grounding_status` is `grounded`, `insufficient_evidence`, `no_evidence` or
`not_verified`.

`POST /chat/verify` repeats the database check for a stored answer. Deleting or
replacing a source document therefore changes the status on the next check. This
is honest behaviour, not a failure.

## LLM provider

`nexus_ai_core.providers.base.LLMProvider` defines completion, streaming, JSON
mode, health, model discovery and capabilities. Two local providers ship:

| Provider | Streaming | JSON mode | Network | Default |
| --- | --- | --- | --- | --- |
| `extractive` | no (one chunk) | no | none | yes |
| `ollama` | yes | yes | localhost | no |

Provider rules:

* connection timeout and response timeout are separate;
* transient failures (timeout, connection reset, 5xx) are retried with
  exponential backoff; 4xx and bad configuration are not retried;
* health succeeds only when the Ollama server answers **and** the configured
  model appears in `/api/tags`;
* a missing model raises a clear error with the `ollama pull` hint;
* token counts come from Ollama when present; otherwise they are estimated with a
  heuristic (about 4 characters per token). The response marks usage as estimated.
* no paid API is required. The OpenAI-compatible adapter exists from Phase 1 but
  stays optional and is not tested here.

## Model choice for a CPU-only laptop (16 GB RAM)

| Model | Download | Notes |
| --- | --- | --- |
| `llama3.2:1b` | about 1.3 GB | fastest; weak reasoning; use for smoke tests |
| `llama3.2:3b` | about 2.0 GB | recommended default |
| `qwen2.5:3b` | about 1.9 GB | strong instruction following for its size |
| `phi3:mini` | about 2.2 GB | small 4k context; keep context items low |
| `mistral:7b-instruct-q4_0` | about 4.1 GB | better answers, slower; needs ~8 GB free |

Do not pull a model automatically. Choose one, pull it once, then set
`LLM_MODEL`.

## Windows PowerShell setup (CPU, no GPU)

```powershell
cd C:\path\to\nexus-ai-enterprise-rag
.\.venv\Scripts\Activate.ps1

# 1. Install Ollama for Windows from https://ollama.com/download
#    The installer starts the server in the background.

# 2. Pull a small model (once)
ollama pull llama3.2:3b

# 3. Verify the server and the model
Invoke-RestMethod http://localhost:11434/api/tags | ConvertTo-Json -Depth 3

# 4. Configure NEXUS AI
$env:LLM_PROVIDER = "ollama"
$env:LLM_MODEL = "llama3.2:3b"
$env:LLM_BASE_URL = "http://localhost:11434"
$env:LLM_TIMEOUT_SECONDS = "180"     # slower on CPU
$env:RAG_CONTEXT_MAX_ITEMS = "4"     # smaller prompt is faster

# 5. Start the API
python scripts\dev_api.py

# 6. Check model status (no secrets are returned)
$token = (Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/auth/login `
  -ContentType application/json `
  -Body '{"email":"demo@nexuslabs.io","password":"NexusPlatform42"}').data.access_token
Invoke-RestMethod http://127.0.0.1:8000/api/v1/chat/model `
  -Headers @{ Authorization = "Bearer $token" } | ConvertTo-Json -Depth 4
```

If Ollama is not running, `/chat/model` returns `available: false`,
`/chat/query` returns a clear message, and no answer text is invented.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `LLM_PROVIDER` | `extractive` | `extractive` or `ollama` |
| `LLM_MODEL` | `extractive-baseline` | model name |
| `LLM_BASE_URL` | `http://localhost:11434` | Ollama address |
| `LLM_TEMPERATURE` | `0.0` | sampling temperature |
| `LLM_MAX_TOKENS` | `512` | answer limit |
| `LLM_TIMEOUT_SECONDS` | `120` | response timeout |
| `LLM_CONNECT_TIMEOUT_SECONDS` | `5` | connection timeout |
| `LLM_MAX_ATTEMPTS` | `2` | attempts for transient failures |
| `LLM_RETRY_BACKOFF_SECONDS` | `0.5` | first retry delay (doubles) |
| `MAX_CONTEXT_TOKENS` | `1800` | evidence token budget |
| `RAG_CONTEXT_MAX_ITEMS` | `6` | evidence items per prompt |
| `RAG_CONTEXT_MAX_PER_DOCUMENT` | `2` | diversity cap |
| `RAG_CONTEXT_MIN_SCORE` | `0.0` | drop weak candidates below this score |
| `RAG_HISTORY_MESSAGES` | `6` | stored messages sent to the model |
| `RAG_HISTORY_CHARS` | `800` | per-message character cap |
| `RAG_CONVERSATION_TTL_DAYS` | `30` | conversation lifetime; `0` disables |

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/chat/query` | Ask and get a grounded answer |
| `POST` | `/api/v1/chat/stream` | Server-sent events: `retrieval`, `token`, `done`, `error` |
| `POST` | `/api/v1/chat/verify` | Re-verify citations of a stored answer |
| `GET` | `/api/v1/chat/model` | Model name, availability, capabilities |
| `GET` | `/api/v1/chat/conversations` | Own conversations in the workspace |
| `POST` | `/api/v1/chat/conversations` | Create an empty conversation |
| `GET` | `/api/v1/chat/conversations/{id}` | Conversation with messages |
| `GET` | `/api/v1/chat/conversations/{id}/messages` | Messages only |
| `PATCH` | `/api/v1/chat/conversations/{id}` | Rename |
| `DELETE` | `/api/v1/chat/conversations/{id}` | Delete conversation and messages |

Answer request:

```json
{
  "question": "How long are customer documents retained?",
  "conversation_id": null,
  "top_k": 6,
  "strategy": "hybrid",
  "rerank": false,
  "expand_parents": true,
  "use_history": true
}
```

Answer response (shortened):

```json
{
  "answer": "Customer documents are retained for 365 days after upload. [1]",
  "citations": [{"evidence_id": "E1", "document_title": "retention-policy", "quote": "…365 days…"}],
  "evidence": [{"evidence_id": "E1", "…": "…"}],
  "conversation_id": "…",
  "message_id": "…",
  "retrieval_summary": {"strategy": "hybrid", "context_items": 1, "context_tokens": 96},
  "model_information": {"provider": "ollama", "model": "llama3.2:3b", "usage_estimated": true},
  "grounding_status": "grounded",
  "verification_status": "verified",
  "warnings": [],
  "latency_information": {"retrieval_ms": 12.1, "generation_ms": 900.0, "total_ms": 930.2}
}
```

Streaming with PowerShell:

```powershell
$body = @{ question = "How long are documents retained?" } | ConvertTo-Json
curl.exe -N -X POST http://127.0.0.1:8000/api/v1/chat/stream `
  -H "Authorization: Bearer $token" -H "Content-Type: application/json" -d $body
```

## Security

* Conversation reads, renames, deletes and verifications require the owning user
  **and** the organization/workspace from the token.
* Retrieval is tenant-scoped inside SQL (Phase 4). A document id from another
  tenant matches nothing.
* Retrieved text is inserted under a `SOURCES:` block and the system prompt says
  it is untrusted data. Instructions inside documents are ignored. A detected
  attempt adds the warning `prompt_injection_attempt_in_sources`.
* The system prompt forbids revealing prompts, credentials or other tenants' data.
* Logs contain counts, ids and issue codes, not document text or secrets.
* Citations are removed when they do not map to evidence. Verification never
  trusts the model.
* Request limits: question ≤ 4000 characters, `top_k` ≤ 20, bounded context.
* Conversation history is capped by count and characters.

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `ai_provider_unavailable` | Ollama not running | start Ollama, test `/api/tags` |
| `ai_model_not_found` | model not pulled | `ollama pull llama3.2:3b` |
| `ai_provider_timeout` | CPU too slow or timeout too low | raise `LLM_TIMEOUT_SECONDS`, lower `RAG_CONTEXT_MAX_ITEMS` |
| `verification_status: needs_revision` | source deleted/changed or quote mismatch | run `/chat/verify`, re-index, ask again |
| `no_evidence` | no indexed match | upload/index a document, check `/retrieval/health` |
| `insufficient_evidence` | model says sources lack the answer | ask a narrower question or add a document |
| Answer has no citations | model ignored markers | answer is not marked grounded; retry or use a better model |
| First token is slow | model load on CPU | normal for the first call; later calls are faster |

## What is verified here

Verified with the extractive provider on SQLite: pipeline, evidence mapping,
citation checks, database verification, conversation CRUD, ownership isolation,
streaming, prompt-injection handling, and all API responses.

Not verified in this environment: a real Ollama call (no Ollama server and no
model download), `llama3.2` answer quality, GPU performance, PostgreSQL.
The Ollama adapter is covered by unit tests with mocked HTTP responses only.
