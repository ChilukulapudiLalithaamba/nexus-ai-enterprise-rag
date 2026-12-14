# Windows 11 local setup (PowerShell)

Target machine: Windows 11, PowerShell, Python 3.12, Node.js 20.9+ (22 LTS
recommended), 16 GB RAM, CPU only. SQLite is the default database, so no server
installation is needed.

**Verification status.** The commands below were written against this
repository. The Linux equivalents were executed and their results are recorded
in `docs/releases/phase-8-prompt-1-report.md`. PowerShell-specific paths and
syntax were **not** executed in the audit environment — they are marked
`[not run]` where the difference matters. Private and public IPs, drive letters
and the virtual-environment activation differ; the rest is identical.

## 1. Prerequisites

| Tool | Version | Check |
| --- | --- | --- |
| Python | 3.12.x | `python --version` |
| Node.js | 20.9+ or 22 LTS | `node --version` |
| npm | 10+ (ships with Node) | `npm --version` |
| Git | any recent | `git --version` |
| Docker Desktop (optional) | 4.x with WSL 2 backend | `docker --version` |
| PostgreSQL 16 + pgvector (optional) | 16.x | `psql --version` |
| Ollama (optional) | any recent | `ollama --version` |

Nothing else is required. OCR (Tesseract), Redis and a worker queue are not part
of this version.

## 2. Get the code

```powershell
Set-Location D:\Projects
git clone https://github.com/ChilukulapudiLalithaamba/nexus-ai-enterprise-rag.git NexusAI
Set-Location D:\Projects\NexusAI
```

If the folder already exists:

```powershell
Set-Location D:\Projects\NexusAI
git pull
```

## 3. Python virtual environment

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

* `requirements-dev.txt` includes `requirements.txt` plus pytest, ruff, mypy,
  bandit and pip-audit.
* No model or dataset is downloaded by this step.
* If activation is blocked, call the interpreter directly and skip activation:
  `.\.venv\Scripts\python.exe scripts\dev_api.py`.

## 4. Frontend dependencies

```powershell
Set-Location D:\Projects\NexusAI\apps\frontend
npm ci
Set-Location D:\Projects\NexusAI
```

Use `npm ci`, not `npm install`: it installs exactly `package-lock.json` and
fails on a mismatch.

## 5. Environment configuration

```powershell
Copy-Item .env.example .env          # only if .env does not exist yet
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Open `.env` and put the printed value into `SECRET_KEY`. Every other default
works for a local SQLite run:

```text
ENVIRONMENT=development
DATABASE_URL=sqlite+aiosqlite:///./data/nexus.db
AUTO_CREATE_TABLES=true
LLM_PROVIDER=extractive
EMBEDDING_PROVIDER=hashing
```

**Do not overwrite an existing `.env`.** If one exists, read it and change only
what you need. Full variable reference: `docs/setup/environment-variables.md`.

Frontend, optional:

```powershell
Copy-Item apps\frontend\.env.example apps\frontend\.env.local
```

The default `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api/v1` works because
`CORS_ORIGINS` already allows `http://localhost:3000`.

## 6. Database

### Option A — SQLite (default, zero setup)

Nothing to install. Apply the schema once:

```powershell
python -m alembic upgrade head
python -m alembic current
```

Expected last line: `0010 (head)`. A fresh clone creates `data\nexus.db`.

### Option B — PostgreSQL 16 with pgvector

See `docs/setup/database-setup.md`. Then set `DATABASE_URL` and
`AUTO_CREATE_TABLES=false` in `.env` and run `python -m alembic upgrade head`.

### If the database already has tables

`alembic upgrade head` fails with `table organizations already exists` when the
tables exist but `alembic_version` is empty. Do **not** delete the database.
Stamp the current revision instead:

```powershell
python -m alembic stamp head
python -m alembic check
```

`alembic check` prints `No new upgrade operations detected.` when the schema and
the models agree. This is verified behaviour on the existing development
database.

## 7. Start the backend

Terminal 1:

```powershell
Set-Location D:\Projects\NexusAI
.\.venv\Scripts\Activate.ps1
python scripts\dev_api.py
```

Expected first lines:

```text
INFO  starting application
INFO  Uvicorn running on http://127.0.0.1:8000
```

Why this script: it puts all 16 module roots on `sys.path`. A plain
`uvicorn app.main:app` fails with `ModuleNotFoundError: nexus_common` unless you
set `PYTHONPATH` yourself.

## 8. Start the frontend

Terminal 2:

```powershell
Set-Location D:\Projects\NexusAI\apps\frontend
npm run dev
```

Open <http://localhost:3000>.

Optional demo data (three indexed documents, a demo account, one evaluation run):

```powershell
Set-Location D:\Projects\NexusAI
.\.venv\Scripts\Activate.ps1
python scripts\seed_demo.py
# demo@nexuslabs.io / NexusPlatform42
```

## 9. Health checks

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health/live
Invoke-RestMethod http://127.0.0.1:8000/health/ready
Invoke-RestMethod http://127.0.0.1:8000/health
```

Expected:

* `/health/live` → `status: alive`
* `/health/ready` → `data.status: ready`, `checks.database.status: up`
* `/health` → component snapshot, `database_dialect: sqlite+aiosqlite`

Frontend and the end-to-end path:

```powershell
(Invoke-WebRequest http://localhost:3000/login -UseBasicParsing).StatusCode   # 200
Invoke-RestMethod http://localhost:3000/api/v1/health                          # works only with the proxy mode
```

Interactive API documentation: <http://127.0.0.1:8000/docs>.

## 10. Optional: Ollama for real generated answers

```powershell
ollama serve                 # leave this running
ollama pull llama3.2:3b      # about 2.0 GB download
```

In `.env`:

```text
LLM_PROVIDER=ollama
LLM_MODEL=llama3.2:3b
LLM_BASE_URL=http://localhost:11434
```

Restart the API. Details and size guidance: `docs/setup/ollama-setup.md`.
Embeddings can stay `hashing` — the vector column is fixed at 384 dimensions, and
`nomic-embed-text` produces 768.

## 11. Optional: background ingestion

```text
INGESTION_RUN_MODE=background
EMBEDDING_JOB_RUN_MODE=background
```

The job runs as an `asyncio` task inside the API process. There is no separate
worker command, and none is needed. Do not raise the uvicorn worker count: the
job runner and the rate limiter are per process.

## 12. Tests and quality gates

```powershell
Set-Location D:\Projects\NexusAI
.\.venv\Scripts\Activate.ps1
python -m pytest -q
python -m ruff check packages services tests scripts
python -m mypy packages services
python -m bandit -q -r packages services -ll
python -m pip_audit -r requirements.txt

Set-Location apps\frontend
npm run lint
npm run typecheck
npm test
npm run build
```

Infrastructure-only check (no Docker needed):

```powershell
python scripts\check_infra.py
```

## 13. Shutdown

| What | How |
| --- | --- |
| API | `Ctrl+C` in terminal 1 |
| Frontend | `Ctrl+C` in terminal 2 |
| A port still bound | `Get-NetTCPConnection -LocalPort 8000 \| Select-Object OwningProcess`, then `Stop-Process -Id <pid>` |
| Ollama | `Ctrl+C` in its terminal, or `Get-Process ollama* \| Stop-Process` |
| PostgreSQL service | `Stop-Service postgresql-x64-16` (Administrator) |

`Ctrl+C` is graceful: uvicorn finishes in-flight requests, and the application
shutdown hook closes the database pool.

## 14. Restart

```powershell
# Terminal 1
.\.venv\Scripts\Activate.ps1
python scripts\dev_api.py

# Terminal 2
Set-Location apps\frontend
npm run dev
```

State survives a restart: the SQLite file, `data\documents\`, and
`data\agent_checkpoints.sqlite` are on disk.

If Next.js serves a stale page, clear the build cache:

```powershell
Set-Location apps\frontend
Remove-Item -Recurse -Force .next
npm run dev
```

## 15. Common problems

| Symptom | Cause | Fix |
| --- | --- | --- |
| `PSSecurityException` on activate | Execution policy | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` |
| `ModuleNotFoundError: nexus_common` | `PYTHONPATH` not set | Use `python scripts\dev_api.py` |
| `ModuleNotFoundError: document_service` | uvicorn started from the wrong folder | Run from the repository root |
| `Port 8000 is already in use` | Old process still running | `Get-NetTCPConnection -LocalPort 8000`, then `Stop-Process` |
| `Cannot reach the API` in the browser | API down or wrong origin | Check `/health`, then `CORS_ORIGINS` |
| Login returns `422` | Email domain rejected | Use a real TLD, for example `@nexuslabs.io` |
| Password rejected on register | Policy: 12+ characters, upper, lower, digit, not the email name | Choose a stronger password |
| `SECRET_KEY must be at least 32 characters` | Short or empty key | Generate a new one |
| `alembic: table ... already exists` | Tables without a version row | `python -m alembic stamp head` — never drop the database |
| PDF rejected | No text layer (scanned) | OCR is off by default |
| `npm ci` fails | Lockfile mismatch | `git status` — restore `package-lock.json`; do not edit it |

More: `docs/setup/troubleshooting.md`.

## 16. Operating notes

* Keep `AUTO_CREATE_TABLES=true` on a laptop, `false` for any shared database.
* One API process only: rate limiting, ingestion and the job runner are in process.
* SQLite search scores at most 2000 candidate chunks in Python. That is a local
  convenience, not a production vector store.
* Keep `data\` out of version control. It is already in `.gitignore`.
