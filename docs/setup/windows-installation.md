# Windows 11 installation and startup guide

This guide takes a new developer from a clean Windows 11 machine to a running
application. It uses native tools only. Docker is not needed.

## 1. Required software

| Software | Version | Download |
| --- | --- | --- |
| Python | 3.12 | https://www.python.org/downloads/windows/ |
| Node.js | 20.9 or newer (LTS) | https://nodejs.org/en/download |
| Git | current | https://git-scm.com/download/win |
| PowerShell | 5.1 or PowerShell 7 | included in Windows |
| PostgreSQL + pgvector | 16 (optional, production path) | https://www.postgresql.org/download/windows/ |
| Ollama | optional, for a local model | https://ollama.com/download |

During the Python install, select **Add python.exe to PATH**.

## 2. Verify the tools

```powershell
python --version      # Python 3.12.x
node --version        # v20.x or newer
npm --version
git --version
```

If `python` is still not found, use `py -3.12` in place of `python`, or reinstall
with the PATH option.

## 3. Clone the project

```powershell
cd D:\Projects
git clone https://github.com/ChilukulapudiLalithaamba/nexus-ai-enterprise-rag.git
cd nexus-ai-enterprise-rag
```

## 4. Python environment and backend dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

If activation is blocked, run this once in the same window:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## 5. Configuration

```powershell
Copy-Item .env.example .env
```

Open `.env` and set at least:

* `SECRET_KEY` — 32+ random characters. Generate one:
  `python -c "import secrets; print(secrets.token_urlsafe(48))"`
* `DATABASE_URL` — keep the SQLite default for local work:
  `sqlite+aiosqlite:///./data/nexus.db`
* Leave `LLM_PROVIDER=extractive` unless Ollama is installed.

The frontend needs no configuration file for local development; its default API
base is `/api/v1` and Next.js forwards it to `http://127.0.0.1:8000`.

## 6. Frontend dependencies

```powershell
cd apps\frontend
npm ci
cd ..\..
```

## 7. Database

SQLite (default, no install):

```powershell
python -m alembic upgrade head
```

PostgreSQL + pgvector (optional, not verified here):

```powershell
# 1. Install PostgreSQL 16 and add the pgvector extension.
# 2. Create the database and extension:
#    CREATE DATABASE nexus;
#    CREATE EXTENSION vector;
# 3. Set DATABASE_URL in .env:
#    DATABASE_URL=postgresql+asyncpg://nexus:<password>@localhost:5432/nexus
python -m alembic upgrade head
```

Do not put the database password in a tracked file.

## 8. Optional demo data

```powershell
python scripts\seed_demo.py
Get-Content .local-demo-credentials.txt
```

The script generates a random password, stores it hashed, writes the credentials
to the Git-ignored file, and refuses to run when `ENVIRONMENT=production`.

## 9. Start the application

**Terminal 1 — backend**

```powershell
cd D:\Projects\nexus-ai-enterprise-rag
.\.venv\Scripts\Activate.ps1
python scripts\dev_api.py
# http://127.0.0.1:8000/health
```

**Terminal 2 — frontend**

```powershell
cd D:\Projects\nexus-ai-enterprise-rag\apps\frontend
npm run dev
# http://localhost:3000
```

**Terminal 3 — optional services**

```powershell
# Ollama, only if LLM_PROVIDER=ollama:
ollama serve
# Or a PostgreSQL service, if you installed it as a Windows service:
Get-Service postgresql*
```

## 10. Access and sign in

| What | URL |
| --- | --- |
| Dashboard | http://localhost:3000 |
| Swagger UI | http://127.0.0.1:8000/docs |
| Health | http://127.0.0.1:8000/health |

Use the seeded credentials, or register a new organization.

## 11. Stop and restart

* Stop a terminal with `Ctrl+C`.
* Check listeners: `Get-NetTCPConnection -LocalPort 8000,3000 -State Listen`
* Stop a stale listener: `Stop-Process -Id <pid>`
* Restart: run the two terminal commands again.

## 12. Troubleshooting

| Symptom | Fix |
| --- | --- |
| `python` not found | Reinstall with PATH, or use `py -3.12` |
| Activation blocked | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` |
| Port already in use | Find and stop the owner PID |
| `401` after 15 minutes | Sign in again; the client refreshes once |
| `Cannot reach the API` | Check the backend and `NEXT_PUBLIC_API_URL` |
| `/health/ready` says `llm_provider: down` | Start Ollama or set `LLM_PROVIDER=extractive` |
| Document stays `failed` | Read the job error; try a supported, larger text file |

More: [troubleshooting](../operations/troubleshooting.md).

## Related

* [Prerequisites](prerequisites.md)
* [Python setup](python-setup.md)
* [Frontend setup](frontend-setup.md)
* [Migrations](migrations.md)
* [Local development](local-development.md)
