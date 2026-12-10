# Windows 11 setup guide (PowerShell)

Target machine: Windows 11, PowerShell, Python 3.12, 16 GB RAM, CPU only, no Docker.
The project can live on the `D:` drive to keep `C:` free.

All commands below were written for PowerShell 5.1+ / PowerShell 7 and were
checked against the repository layout. The Linux equivalents were executed
during the audit; the PowerShell lines mirror them.

## 0. Prerequisites

| Tool | Version | Check |
| --- | --- | --- |
| Python | 3.12.x | `python --version` |
| Node.js | 20.9+ or 22 LTS | `node --version` |
| Git | any recent | `git --version` |
| PostgreSQL (optional) | 16 + pgvector | `psql --version` |

SQLite needs no installation: it is used through `aiosqlite`.

## 1. Get the code

```powershell
Set-Location D:\
git clone https://github.com/ChilukulapudiLalithaamba/nexus-ai-enterprise-rag.git
Set-Location D:\nexus-ai-enterprise-rag
```

## 2. Python virtual environment

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

`requirements-dev.txt` includes the runtime dependencies plus pytest, ruff, mypy,
bandit and pip-audit. No model download happens here.

If activation is blocked by policy, run the `Set-ExecutionPolicy` line above for
the current shell only, or call `.\.venv\Scripts\python.exe` directly.

## 3. Configuration

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Paste the printed value into `SECRET_KEY` in `.env`. Keep every other default to
run locally.

## 4. Database

### Option A — SQLite (default, zero setup)

Nothing to do. The file `./data/nexus.db` is created on first start.

```powershell
python -m alembic upgrade head
```

### Option B — PostgreSQL with pgvector (production target)

```sql
CREATE DATABASE nexus;
\c nexus
CREATE EXTENSION IF NOT EXISTS vector;
```

```powershell
$env:DATABASE_URL = "postgresql+asyncpg://nexus:nexus@localhost:5432/nexus"
python -m alembic upgrade head
```

Put the same `DATABASE_URL` in `.env`, then set `AUTO_CREATE_TABLES=false` so the
application never creates tables outside migrations.

## 5. Migrations

```powershell
python -m alembic upgrade head      # apply all
python -m alembic current           # show the applied revision
python -m alembic check             # models and migrations agree
python -m alembic downgrade -1      # roll back one revision
python -m alembic downgrade base    # empty schema (local/test databases only)
```

Rolling back deletes data in the affected tables. Take a backup first on any
database you care about. Never run `downgrade base` against a shared database.

## 6. Start the backend

```powershell
python scripts\dev_api.py
```

* API: <http://127.0.0.1:8000>
* Interactive docs: <http://127.0.0.1:8000/docs>
* Health: <http://127.0.0.1:8000/health> and `/health/ready`

Optional demo data (three indexed documents and a demo account):

```powershell
python scripts\seed_demo.py
# demo@nexuslabs.io / NexusPlatform42
```

## 7. Start the frontend

```powershell
Set-Location apps\frontend
npm install
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000/api/v1"
npm run dev
```

Open <http://localhost:3000>. The API must allow that origin; the default
`CORS_ORIGINS` in `.env.example` already includes `http://localhost:3000`.

If you open the dev server from another hostname (a remote preview, a phone on
the LAN, a tunnel), Next.js 16 blocks its dev assets until you allow that host:

```powershell
$env:NEXT_ALLOWED_DEV_ORIGINS = "preview.example.dev"
npm run dev
```

Without it the page renders but does not hydrate: buttons do nothing and forms
submit natively.

To serve both under one origin (no CORS), use the built-in proxy instead:

```powershell
$env:NEXT_PUBLIC_API_URL = "/api/v1"
$env:API_PROXY_TARGET = "http://127.0.0.1:8000"
npm run dev
```

## 8. Tests and quality gates

```powershell
Set-Location D:\nexus-ai-enterprise-rag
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

## 9. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `PSSecurityException` on activate | Execution policy | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` |
| `ModuleNotFoundError: nexus_common` | Wrong interpreter or missing `PYTHONPATH` | Use `python scripts\dev_api.py`; it sets the module paths |
| `ModuleNotFoundError: document_service` | Started uvicorn from the wrong folder | Run from the repo root with `scripts\dev_api.py` |
| `Port 8000 is already in use` | Another API instance | `Get-NetTCPConnection -LocalPort 8000` then `Stop-Process -Id <pid>` |
| `Cannot reach the API` in the browser | API down, wrong port, or CORS | Check `/health`, then `CORS_ORIGINS` and `NEXT_PUBLIC_API_URL` |
| Login returns 422 | Email domain rejected by `email-validator` | Use a real TLD, e.g. `@nexuslabs.io` |
| Password rejected on register | Policy: 12+ chars, upper, lower, digit, not the email local part | Choose a stronger password |
| `email_taken` (409) | Account already exists | Sign in instead |
| PDF rejected | No text layer (scanned file) | OCR is off by default; enable `OCR_ENABLED` with Tesseract installed |
| `operator does not exist: vector <=> jsonb` | `DATABASE_URL` points at PostgreSQL without pgvector, or the extension is missing | `CREATE EXTENSION vector;`, then `alembic upgrade head` |
| Frontend build fails with type errors | Stale `.next` or `node_modules` | `Remove-Item -Recurse -Force .next, node_modules; npm install` |
| pip fills the `C:` drive | pip cache location | `pip cache dir`; set `PIP_CACHE_DIR=D:\pip-cache` |

## 10. Operating notes

* SQLite development mode loads at most 2000 candidate chunks per search; that is
  a local convenience, not a production design.
* Only one API process is supported for rate limiting and background ingestion;
  both are in-process.
* Keep `AUTO_CREATE_TABLES=true` for laptops and `false` for any shared database.
