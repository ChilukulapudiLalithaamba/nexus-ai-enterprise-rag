# Docker setup

This guide covers the Compose stack: PostgreSQL 16 with pgvector, a one-shot
migration job, the FastAPI gateway and the Next.js dashboard.

**Verification status.** Docker is **not installed in the audit environment**
(`docker: command not found`), so no image was built and no container was run for
this phase. Every command below is therefore **`not run`**. What *was* verified:

* both Compose files parse, and 97 static checks pass
  (`python scripts/check_infra.py`);
* the exact command the frontend image runs (`node server.js` from the standalone
  output, with `.next/static` copied in) served `/login` `200`, proxied
  `/api/v1/health` `200` and `/docs` `200` on port 3100;
* the exact Python entry point the API image runs (`uvicorn app.main:app` with the
  image `PYTHONPATH`) starts and answers `/health`.

Report this limitation honestly: image builds are unverified until you run them.

## 1. Install Docker on Windows 11

1. Install Docker Desktop: <https://docs.docker.com/desktop/setup/install/windows-install/>
2. During setup, keep **WSL 2** as the backend (default). WSL 2 needs
   virtualisation enabled in the BIOS and the "Virtual Machine Platform" feature.
3. Start Docker Desktop and wait for "Engine running".
4. Reserve memory for WSL: create or edit `%UserProfile%\.wslconfig`:

```ini
[wsl2]
memory=6GB
processors=4
swap=2GB
```

On a 16 GB machine this leaves the rest for Windows and the browser. Adjust only
if you know you need more.

5. Verify:

```powershell
docker --version
docker compose version
docker run --rm hello-world
```

Expected: a version line, a Compose version line, and "Hello from Docker". If
`docker run` fails, the engine is not running — start Docker Desktop first.

Resource note: a pgvector image is about 400 MB and the images built here add
roughly 900 MB (API) and 250 MB (frontend). Do not pull model images you do not
need.

## 2. Prepare the environment

From the repository root:

```powershell
Set-Location D:\Projects\NexusAI
Copy-Item .env.example .env      # only if .env does not exist
python -c "import secrets; print(secrets.token_urlsafe(48))"     # SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(24))"     # POSTGRES_PASSWORD
```

Edit `.env`:

```text
SECRET_KEY=<first generated value, 32+ characters>
POSTGRES_DB=nexus
POSTGRES_USER=nexus
POSTGRES_PASSWORD=<second generated value>
LLM_PROVIDER=extractive
EMBEDDING_PROVIDER=hashing
```

Notes:

* Compose refuses to start without `SECRET_KEY` and `POSTGRES_PASSWORD`
  (`${VAR:?message}`). This is deliberate: there is no default password.
* `ENVIRONMENT` defaults to `development` in Compose. If you set
  `ENVIRONMENT=production`, the application refuses the development secret — use a
  real one.
* The `DATABASE_URL` in `.env` is for a host run and is **ignored** by the
  containers, which build their own URL from `POSTGRES_*`. This is why copying
  `.env` does not break Compose.

## 3. Validate before building

```powershell
docker compose config --quiet
docker compose config --services
```

Expected services: `db`, `api`, `frontend`, `migrate`. `ollama` appears only with
`--profile ollama`.

No Docker? The same structural questions are answered without a daemon:

```powershell
.\.venv\Scripts\python.exe scripts\check_infra.py
```

Expected last line: `97 checks, 0 failed`.

## 4. Build the images

```powershell
docker compose build
```

Or separately:

```powershell
docker build -f infrastructure/docker/Dockerfile.api -t nexus-api:local .
docker build -f infrastructure/docker/Dockerfile.frontend -t nexus-web:local .
docker image ls | Select-String nexus
```

What the builds do:

* `Dockerfile.api`: installs `requirements.txt` into a virtual environment in a
  builder stage, copies only the runtime environment plus the source into
  `python:3.12-slim`, creates uid 10001, exposes 8000.
* `Dockerfile.frontend`: `npm ci`, `next build` with `output: "standalone"`, then
  copies only `.next/standalone` and `.next/static` into `node:22-alpine` and runs
  `node server.js` as uid 1000.

Both build stages use the repository root as the build context, filtered by
`.dockerignore`.

## 5. Start the stack

```powershell
docker compose up --build
```

Order: `db` becomes healthy → `migrate` runs `alembic upgrade head` and exits 0 →
`api` starts and becomes healthy → `frontend` starts.

Useful follow-up commands:

```powershell
docker compose ps
docker compose logs -f api
docker compose logs migrate
```

Expected: `db` `healthy`, `api` `healthy`, `frontend` `healthy`, `migrate`
`exited (0)`.

Then open:

| URL | Expect |
| --- | --- |
| <http://localhost:3000> | Dashboard login page |
| <http://localhost:3000/api/v1/health> | `{"status":"ok", ...}` from the API, through the proxy |
| <http://127.0.0.1:8000/docs> | Swagger UI |
| <http://127.0.0.1:8000/health/ready> | `data.status: ready` |

Create the first account on the register page. Demo data is optional:

```powershell
docker compose exec api python /app/scripts/seed_demo.py
```

## 6. Development mode (hot reload)

```powershell
docker compose -f docker-compose.yml -f docker-compose.dev.yml up
```

* `api`: `uvicorn --reload`, with `packages/`, `services/` and `scripts/` mounted.
* `frontend`: `next dev`, with `apps/frontend/` mounted and `node_modules` kept in
  the image.
* readable logs (`LOG_JSON=false`). The schema stays migration-owned:
  `AUTO_CREATE_TABLES=false`, as in the base file.

Changes to `requirements.txt` or `package.json` need a rebuild:

```powershell
docker compose build api frontend
```

## 7. Optional: Ollama

Two supported shapes; pick one.

**A. Ollama on the host (recommended on 16 GB CPU machines).** No extra
container. The API reaches the host through `host.docker.internal:11434`, which
`docker-compose.yml` maps with `extra_hosts`.

```powershell
ollama serve
ollama pull llama3.2:3b
```

Then in `.env`:

```text
LLM_PROVIDER=ollama
LLM_MODEL=llama3.2:3b
```

```powershell
docker compose up -d api
```

**B. Ollama in a container.**

```powershell
docker compose --profile ollama up -d ollama
docker compose exec ollama ollama pull llama3.2:3b
```

Then in `.env`:

```text
LLM_PROVIDER=ollama
LLM_MODEL=llama3.2:3b
LLM_BASE_URL=http://ollama:11434
```

```powershell
docker compose up -d api
```

A missing model does not stop the container: chat returns an error that says the
model is not pulled. Embeddings stay `hashing`; `nomic-embed-text` (768
dimensions) does not fit the `vector(384)` column.

## 8. Persistent data

| Volume | Holds |
| --- | --- |
| `nexus-ai_nexus_pgdata` | PostgreSQL data |
| `nexus-ai_nexus_documents` | Uploaded files |
| `nexus-ai_nexus_agent` | Agent checkpoints |
| `nexus-ai_nexus_ollama` | Model weights |

Verify persistence:

```powershell
docker compose up -d
# print the document count in the UI, then:
docker compose restart
docker compose ps
```

Rows and files must survive. `docker compose down` keeps volumes;
`docker compose down -v` **deletes** them. Never run `down -v` on data you want.

## 9. Database access

```powershell
docker compose exec db psql -U nexus -d nexus -c "\dt"
docker compose exec db psql -U nexus -d nexus -c "SELECT extversion FROM pg_extension WHERE extname='vector';"
```

Expected: 34 tables and a `vector` extension version. Backup and restore:
`docs/setup/database-setup.md`.

## 10. Shutdown and restart

```powershell
docker compose stop                    # containers stop, data stays
docker compose down                    # containers and network removed, volumes kept
docker compose down -v                 # DESTROYS the database volume — ask first
docker compose restart api             # restart one service
```

First-stop behaviour: `docker compose stop` sends `SIGTERM`; uvicorn and node
shut down gracefully because both `CMD`s are in exec form and both images set
`STOPSIGNAL SIGTERM` (10 s grace period by default).

## 11. Compose file reference

| File | Purpose |
| --- | --- |
| `docker-compose.yml` | Base stack: db, migrate, api, frontend, optional ollama |
| `docker-compose.dev.yml` | Development override: mounts, reload, readable logs |
| `.dockerignore` | Build-context filter (keeps `.git`, `.env`, `.venv`, `data/` out) |
| `infrastructure/docker/Dockerfile.api` | API image |
| `infrastructure/docker/Dockerfile.frontend` | Dashboard image |

`infrastructure/docker/docker-compose.yml` is the earlier, unmaintained variant.
It is kept for history; use the root files.

## 12. If the build fails

| Message | Cause | Fix |
| --- | --- | --- |
| `set POSTGRES_PASSWORD in .env before starting the stack` | Variable missing | Fill it in `.env` |
| `set SECRET_KEY in .env` | Variable missing | Fill it in `.env` |
| `ports are not available: 5432 already in use` | Local PostgreSQL service running | `Stop-Service postgresql-x64-16`, or change the published port |
| `failed to compute cache key: "/app/public" not found` | An older frontend Dockerfile | Use the current `Dockerfile.frontend`; this project has no `public/` |
| `api` restarts with `SECRET_KEY must be unique` | `ENVIRONMENT=production` with the example secret | Use a generated secret |
| `api` restarts with `ModuleNotFoundError` | `PYTHONPATH` edited in the image | Keep the `PYTHONPATH` line from the Dockerfile |
| `migrate` exits 1 with `password authentication failed` | `POSTGRES_PASSWORD` changed after the volume was created | The database keeps the first password; reset the volume on a local test database only |
| `next: not found` in the runner | Standalone output disabled | Keep `output: "standalone"` in `next.config.ts` |
| WSL out of memory | Default WSL ceiling | Use the `.wslconfig` above; stop unused containers |

More: `docs/setup/troubleshooting.md`.
