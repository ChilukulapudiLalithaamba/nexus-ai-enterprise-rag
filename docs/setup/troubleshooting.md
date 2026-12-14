# Troubleshooting

Start with the two health endpoints. They tell you which layer is broken.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health/live    # process alive
Invoke-RestMethod http://127.0.0.1:8000/health/ready   # database + remote providers
Invoke-RestMethod http://127.0.0.1:8000/health         # component snapshot
Invoke-WebRequest http://localhost:3000/login -UseBasicParsing | Select-Object StatusCode
```

## 1. Setup and start

| Symptom | Cause | Fix |
| --- | --- | --- |
| `PSSecurityException` when activating the venv | Execution policy | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` |
| `python` opens the Microsoft Store | No Python on `PATH` | Install Python 3.12 and tick "Add python.exe to PATH" |
| `ModuleNotFoundError: nexus_common` | `PYTHONPATH` not set | Run `python scripts\dev_api.py` from the repository root |
| `ModuleNotFoundError: document_service` | uvicorn started from `services/api-gateway` | Use `scripts\dev_api.py` from the root |
| `ModuleNotFoundError: agent_service` | A script does not add all module roots | Use the current `scripts/seed_demo.py`; it adds every root |
| `Port 8000 is already in use` | A previous API still runs | `Get-NetTCPConnection -LocalPort 8000 \| Select-Object OwningProcess`, then `Stop-Process -Id <pid>` |
| `EADDRINUSE` on 3000 after killing `npm` | `next-server` child kept the port | Find the listener with `Get-NetTCPConnection -LocalPort 3000`, stop **that** pid |
| `SECRET_KEY must be at least 32 characters` | Short or empty key | `python -c "import secrets; print(secrets.token_urlsafe(48))"` and paste it into `.env` |
| `SECRET_KEY must be set to a unique value … in production` | `ENVIRONMENT=production` with the example secret | Generate a real secret, or use `development` locally |
| `ValueError: EMBEDDING_DIMENSIONS must be 384` | Another dimension was configured | Set `384`; the column is fixed by migration `0001` |
| `ValueError: CHUNK_OVERLAP must be smaller than CHUNK_SIZE` | Inconsistent chunk settings | `CHUNK_OVERLAP < CHUNK_SIZE`, `MIN_CHUNK_CHARS <= CHUNK_SIZE <= CHUNK_MAX_CHARS` |
| `Invalid value for CORS_ORIGINS` | Missing scheme | Every origin needs `http://` or `https://` |

## 2. Database and migrations

| Symptom | Cause | Fix |
| --- | --- | --- |
| `table organizations already exists` | Tables exist, `alembic_version` empty | `python -m alembic stamp head`, then `python -m alembic check`. Do not delete the database |
| `Can't locate revision identified by '0010'` | Wrong `script_location` or a stale copy | Run from the repository root; do not move `infrastructure/database/migrations` |
| `Target database is not up to date` on start | Schema behind the code | `python -m alembic upgrade head` |
| `operator does not exist: vector <=> jsonb` | PostgreSQL without pgvector, or the extension is missing | `CREATE EXTENSION vector;` then `alembic upgrade head` |
| `password authentication failed for user "nexus"` (Docker) | The volume kept the password from its first start | Change `POSTGRES_PASSWORD` back, or recreate the volume on a **throwaway** database |
| `database "nexus" does not exist` | `POSTGRES_DB` changed after the volume was created | Same rule: the volume keeps the first value |
| `sqlite3.OperationalError: unable to open database file` | `data/` is missing and the path is wrong | Run from the repository root so `./data/nexus.db` resolves |
| `alembic check` reports differences | Models changed without a migration | Write the migration; do not stamp over a real difference |

## 3. Authentication and API

| Symptom | Cause | Fix |
| --- | --- | --- |
| Login returns `422` | Email domain rejected by `email-validator` | Use a real TLD, for example `demo@nexuslabs.io` |
| Password rejected on register | Policy: 12+ characters, upper, lower, digit, not the email name | Choose a stronger password |
| `409 email_taken` | Account exists | Sign in instead |
| `401` on every call after a while | Access token expired (15 min) | The dashboard refreshes automatically; a hard refresh forces a new login |
| `429 too_many_requests` on fast page switching | 120 requests/minute per client | Wait about 60 s, or raise `RATE_LIMIT_REQUESTS_PER_MINUTE` |
| `503` from `/health/ready` with `llm_provider: down` | `LLM_PROVIDER=ollama` and the server is unreachable | Start Ollama, or set `LLM_PROVIDER=extractive` |
| `Cannot reach the API` in the browser | API stopped, wrong URL, or CORS | Check `/health`, then `NEXT_PUBLIC_API_URL` and `CORS_ORIGINS` |
| CORS error in the console | The browser origin is not in `CORS_ORIGINS` | Add it, or use proxy mode (`NEXT_PUBLIC_API_URL=/api/v1`) |
| Page renders but nothing is clickable | Next.js blocked dev assets for that hostname | `NEXT_ALLOWED_DEV_ORIGINS=<hostname>` and restart `npm run dev` |
| `/docs` returns 404 through port 3000 | The proxy rewrite is missing | `next.config.ts` must rewrite `/docs` (it does by default) |

## 4. Documents and answers

| Symptom | Cause | Fix |
| --- | --- | --- |
| Upload rejected: unsupported type | Extension not in `ALLOWED_EXTENSIONS` | Add it, or convert the file |
| Upload rejected: too large | Above `MAX_UPLOAD_BYTES` (25 MiB) | Raise the limit or split the file |
| PDF accepted but no text | Scanned pages, no text layer | OCR is off by default; enable it with Tesseract installed |
| Duplicate document | SHA-256 match | Default `DUPLICATE_POLICY=reuse` |
| "Not enough evidence" for a good question | Retrieval found nothing, or the evidence is below the threshold | Check the document is `indexed`; try a different wording; do not lower thresholds blindly |
| Answers are quotes, not prose | `LLM_PROVIDER=extractive` | Expected. Use Ollama for paraphrased answers |
| Citations fail verification | The quote is a paraphrase | Verification is verbatim; answers must quote the source |
| Chat is slow on CPU | Local model generation | Use a smaller model, or `extractive` |

## 5. Docker

| Symptom | Cause | Fix |
| --- | --- | --- |
| `docker: command not found` | Docker Desktop not installed or not on `PATH` | Install it (see `docker-setup.md`), then open a new terminal |
| `error during connect … is the docker daemon running?` | Engine stopped | Start Docker Desktop and wait for "Engine running" |
| `set POSTGRES_PASSWORD in .env before starting the stack` | Variable missing | Add it to `.env` |
| `set SECRET_KEY in .env` | Variable missing | Add a generated 32+ character value |
| `ports are not available: 5432` | Local PostgreSQL service | `Stop-Service postgresql-x64-16`, or change the published port |
| `COPY failed: "/app/public": not found` | Old frontend Dockerfile | Use the current `Dockerfile.frontend`; this project has no `public/` |
| `api` restarts, logs say `No module named …` | `PYTHONPATH` was edited | Restore the `PYTHONPATH` line in the Dockerfile |
| `api` waits forever before starting | The `migrate` service failed | `docker compose logs migrate` |
| `migrate` exits 1 | Database unreachable or migration error | `docker compose logs db migrate`; check the database URL |
| Frontend healthy but `502` on `/api/*` | API container down | `docker compose ps`, `docker compose logs api` |
| WSL runs out of memory | Default WSL ceiling on a 16 GB machine | Add the `.wslconfig` from `docker-setup.md`; stop unused containers |
| Changes do not appear | Production image has no hot reload | Use `docker-compose.dev.yml`, or rebuild |

Verify the configuration without Docker:

```powershell
.\.venv\Scripts\python.exe scripts\check_infra.py
```

## 6. Tests and quality gates

| Symptom | Cause | Fix |
| --- | --- | --- |
| `npm ci` fails | `package-lock.json` differs from `package.json` | `git checkout -- apps/frontend/package-lock.json`; do not hand-edit the lock |
| Frontend build fails with type errors | Stale `.next` or `node_modules` | `Remove-Item -Recurse -Force .next, node_modules; npm ci` |
| `alembic downgrade base` leaves tables | SQLite batch mode limits | Not a failure of this project; recreate a throwaway file |
| pytest cannot import a service | A new service root is missing from `pyproject.toml` `pythonpath` | Add it, and to `scripts/dev_api.py` and `infrastructure/database/migrations/env.py` |
| `ruff`/`mypy` failures after a change | Style or typing regression | Fix the cause; do not add blanket ignores |

## 7. Ports and processes

| Port | Owner | Command |
| --- | --- | --- |
| 3000 | Next.js dev or standalone | `Get-NetTCPConnection -LocalPort 3000` |
| 8000 | uvicorn | `Get-NetTCPConnection -LocalPort 8000` |
| 5432 | PostgreSQL | `Get-Service postgresql*` |
| 11434 | Ollama | `Invoke-RestMethod http://127.0.0.1:11434/api/tags` |

Stop a process by id, never by name: stopping the `npm` wrapper leaves
`next-server` holding 3000.

## 8. Collect diagnostics before reporting a problem

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health | ConvertTo-Json -Depth 5
Invoke-RestMethod http://127.0.0.1:8000/health/ready | ConvertTo-Json -Depth 5
python -m alembic current
docker compose ps                  # if you use Docker
docker compose logs --tail 100 api
```

The `/health` snapshot is safe to share: it never includes a secret. `.env` is
not: it contains `SECRET_KEY`.
