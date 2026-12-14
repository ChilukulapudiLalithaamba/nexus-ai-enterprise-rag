# Ollama setup (optional local model)

Ollama is **optional**. The default configuration answers questions without any
model download, using the extractive provider:

```text
LLM_PROVIDER=extractive
LLM_MODEL=extractive-baseline
EMBEDDING_PROVIDER=hashing
EMBEDDING_MODEL=hashing-lexical
```

Nothing in this document is required for the application to run.

**Verification status.** The Ollama provider is implemented in
`packages/ai-core/nexus_ai_core/providers/ollama.py` and covered by tests with
mocked HTTP responses. A **real** model call was **not** executed in this
environment, and no model was downloaded. Commands here are `[not run]`.

## 1. What the integration uses

| Call | Where | Used for |
| --- | --- | --- |
| `POST /api/chat` | `providers/ollama.py` | Grounded answers, JSON mode, streaming |
| `GET /api/tags` | `providers/ollama.py`, `embeddings/ollama.py` | Health check, model presence |
| `POST /api/embeddings` | `embeddings/ollama.py` | Embeddings (see the warning in §7) |

Behaviour worth knowing:

* A missing model returns a clear error: `Model '<name>' is not pulled in Ollama`
  with the hint `ollama pull <name>`.
* An unreachable server returns `Ollama is not reachable. Start it with
  `ollama serve`.`
* Timeouts and 5xx responses are retried `LLM_MAX_ATTEMPTS` times with backoff.
* `/health/ready` reports `llm_provider: down` when the provider is remote and the
  server does not answer, and the endpoint returns `503`.

## 2. Install and start `[not run]`

### Windows

1. Download the Windows installer: <https://ollama.com/download/windows>
2. Run it. The service starts with Windows and listens on `127.0.0.1:11434`.
3. Verify:

```powershell
ollama --version
Invoke-RestMethod http://127.0.0.1:11434/api/tags
```

`/api/tags` returns `{"models":[...]}`. An empty list means the server works and
no model is pulled yet.

Manual start, when the service is not running:

```powershell
ollama serve
```

Leave that terminal open.

### Docker

```powershell
docker compose --profile ollama up -d ollama
docker compose exec ollama ollama list
```

The container publishes `127.0.0.1:11434` and keeps weights in the
`nexus-ai_nexus_ollama` volume.

## 3. Choose and pull a model `[not run]`

The catalog in `packages/ai-core/nexus_ai_core/config.py` lists models the project
has been checked against. **Download size and runtime memory are different
numbers**: a quantised 3B model is about 2 GB on disk and needs roughly 2.5–3.5 GB
of free RAM while it generates on CPU, plus the API and database.

| Model | Download | Approx. RAM while generating (CPU) | Context | Notes |
| --- | --- | --- | --- | --- |
| `llama3.2:1b` | ~1.3 GB | ~1.5–2 GB | 131k | Fastest; weakest reasoning. Good for a smoke test. |
| `llama3.2:3b` | ~2.0 GB | ~2.5–3.5 GB | 131k | **Recommended default** for 16 GB CPU. |
| `qwen2.5:3b` | ~1.9 GB | ~2.5–3 GB | 32k | Apache-2.0; good instruction following. |
| `phi3:mini` | ~2.2 GB | ~2.5–3.5 GB | 4k | Small context; keep `MAX_CONTEXT_TOKENS` low. |
| `mistral:7b-instruct-q4_0` | ~4.1 GB | ~6–8 GB | 32k | Better answers, much slower. Tight with PostgreSQL + Next.js on 16 GB. |

RAM figures are estimates, not measurements from this environment. Measure on
your machine:

```powershell
Get-Process ollama* | Select-Object Name, WorkingSet64
```

Pull one model only — never several at once on a 16 GB CPU machine:

```powershell
ollama pull llama3.2:3b
ollama list
```

## 4. Configure the application `[not run]`

`.env`:

```text
LLM_PROVIDER=ollama
LLM_MODEL=llama3.2:3b
LLM_BASE_URL=http://localhost:11434
LLM_TIMEOUT_SECONDS=120
LLM_CONNECT_TIMEOUT_SECONDS=5
```

Docker, Ollama on the host:

```text
LLM_BASE_URL=http://host.docker.internal:11434
```

Docker, Ollama in the container:

```text
LLM_BASE_URL=http://ollama:11434
```

Restart the API after the change. Check:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health/ready     # llm_provider.status = up
Invoke-RestMethod http://127.0.0.1:8000/health           # llm_provider: ollama
```

## 5. Test inference

Through the application (the real path — retrieval, prompt, citations):

```powershell
$body = @{ question = "How long are customer documents retained?"; workspace_id = "<workspace id>" } | ConvertTo-Json
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/chat/query -Headers @{ Authorization = "Bearer <token>" } -ContentType "application/json" -Body $body
```

Or directly against Ollama, to separate model problems from application problems:

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:11434/api/chat -ContentType "application/json" -Body (@{
  model = "llama3.2:3b"
  stream = $false
  messages = @(@{ role = "user"; content = "Reply with the word ready." })
} | ConvertTo-Json -Depth 5)
```

First-token latency on CPU is seconds, not milliseconds. That is normal.

## 6. When the model is missing

| Symptom | Cause | Fix |
| --- | --- | --- |
| `Model 'llama3.2:3b' is not pulled in Ollama` | `ollama pull` never ran, or the name differs | `ollama list`, then `ollama pull llama3.2:3b`; keep `LLM_MODEL` identical to the tag |
| `Ollama is not reachable` | Server not running, or wrong `LLM_BASE_URL` | `ollama serve`; check `/api/tags` |
| `llm_provider: down` in `/health/ready`, `503` | Remote provider unreachable | Start Ollama or switch back to `extractive` |
| Timeout after 120 s | Model too large for the CPU, or context too big | Smaller model, or lower `MAX_CONTEXT_TOKENS` and `LLM_MAX_TOKENS` |
| Docker cannot reach the host | Missing `host.docker.internal` mapping | It is set in `docker-compose.yml`; do not remove `extra_hosts` |

## 7. Embeddings: do not switch to Ollama in v1

`nomic-embed-text` produces 768 dimensions. The schema is `vector(384)` and
`EMBEDDING_DIMENSIONS` is validated to be `384`, so the Ollama embedding provider
cannot be used for retrieval in this version. Use it only after a migration that
changes the column and a full re-index.

Neural embeddings with 384 dimensions are possible through
`sentence-transformers/all-MiniLM-L6-v2` (about 90 MB), which requires
`pip install sentence-transformers` — an optional, non-default extra.

## 8. Running without Ollama

This is a supported, fully functional mode:

```text
LLM_PROVIDER=extractive
```

The extractive provider selects verbatim sentences from retrieved chunks. Answers
stay grounded and cited; they cannot paraphrase. Retrieval, citations, evaluation,
approvals and observability work unchanged.

To stop Ollama and free memory:

```powershell
Get-Process ollama* -ErrorAction SilentlyContinue | Stop-Process
docker compose stop ollama        # if it runs in a container
```

Then set `LLM_PROVIDER=extractive` and restart the API, otherwise `/health/ready`
reports the provider as down.

## 9. Resource guidance for 16 GB / CPU only

* Run **one** model at a time. A containerised Ollama plus a 7B model leaves too
  little for PostgreSQL and the browser.
* Prefer Ollama on the host when the stack runs in Docker: no extra container
  memory overhead, and it works while containers are stopped.
* Do not keep the model loaded when you are not using chat. Ollama unloads after
  its idle timeout; you can also stop the service.
* Do not pull several models "to compare". Pull one, test, remove with
  `ollama rm <model>` if you dislike it.
