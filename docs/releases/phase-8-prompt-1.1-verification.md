# Phase 8 / Prompt 1.1 — Infrastructure verification and readiness audit

Date: 2026-12-14
Scope: verify the Phase 8 Prompt 1 files without Docker. No release, no commit, no
push, no database change.

## 1. Environment used

| Item | Value |
| --- | --- |
| Operating system | Linux container (not the Windows host `D:\Projects\NexusAI`) |
| Python | 3.12.3 |
| Node.js / npm | 24.22.1 / 11.19.1 |
| Docker | **Not installed** (`docker: command not found`) |
| PostgreSQL / pgvector | Not available |
| Ollama | Not available; no model downloaded |

Only `pyyaml` and `ruff` were installed in a new `.venv`. The full
`requirements-dev.txt` set was not installed, so the backend test suite was not
run in this audit. The frontend dependencies were installed from the lockfile
(`npm ci`).

## 2. Files inspected

Phase 8 files:

* `docker-compose.yml`, `docker-compose.dev.yml`, `.dockerignore`, `.env.example`
* `infrastructure/docker/Dockerfile.api`
* `infrastructure/docker/Dockerfile.frontend`
* `apps/frontend/next.config.ts`, `apps/frontend/.env.example`
* `scripts/check_infra.py`
* `docs/phase-8/phase-8-infrastructure-audit.md`
* `docs/phase-8/deployment-architecture.md`
* `docs/setup/windows-local-setup.md`
* `docs/setup/docker-setup.md`
* `docs/setup/environment-variables.md`
* `docs/setup/database-setup.md`
* `docs/setup/ollama-setup.md`
* `docs/setup/troubleshooting.md`
* `docs/releases/phase-8-prompt-1-report.md`
* `README.md` (Phase 8 section)

Migration and application files checked directly:

* `alembic.ini`
* `infrastructure/database/migrations/env.py`
* `infrastructure/database/migrations/versions/0001` … `0010`
* `services/api-gateway/app/core/config.py`
* `services/api-gateway/app/main.py`
* `services/api-gateway/app/api/v1/health.py`
* `data/nexus.db` (read-only)
* `requirements.txt`, `requirements-dev.txt`
* `apps/frontend/package.json`

## 3. Defects found and fixed

| # | File | Defect | Fix |
| --- | --- | --- | --- |
| 1 | `requirements-dev.txt` | `scripts/check_infra.py` imports `yaml`, but `pyyaml` was not in the dev requirements. A clean `pip install -r requirements-dev.txt` made the checker stop with "pyyaml is required". It only passed before because `pyyaml` had been installed by hand. | Added `pyyaml>=6.0,<7.0`. |
| 2 | `docker-compose.dev.yml` | The dev override set `AUTO_CREATE_TABLES=true`. That contradicts the base file and the design rule that migrations own the schema. It could create tables that Alembic does not know about, then `alembic upgrade head` fails with "table already exists". The `migrate` service always runs first, so the setting gave no benefit. | Set `AUTO_CREATE_TABLES: "false"` and updated the comment. |
| 3 | `docs/setup/database-setup.md` | §5 said "Scripts inside `scripts/` set `DATABASE_URL` through the environment". That is false: Alembic reads `DATABASE_URL` itself. | Corrected to say that `env.py` reads the process environment before `.env`. |
| 4 | `docs/setup/docker-setup.md` | §6 listed `AUTO_CREATE_TABLES=true` for dev mode. | Now states `AUTO_CREATE_TABLES=false`, as in the base file. |

No other defect was found. In particular, the Compose dependencies, health
checks, volumes, networks, migration command and frontend standalone output are
correct.

`apps/frontend/next-env.d.ts` was changed as a side effect of `next build` (it
switched the generated type import from `.next/dev` to `.next`). It was restored
with `git checkout --`; it is not part of this audit.

## 4. Commands executed and actual results

| Check | Command | Result |
| --- | --- | --- |
| Repository state | `git status --short`, `git log --oneline -3` | 6 modified and 7 untracked paths; HEAD `0d14934` |
| Tool install | `python3 -m venv .venv && .venv/bin/pip install -q "pyyaml>=6,<7" "ruff>=0.7,<1"` | exit 0, `ruff 0.17.7` |
| Infrastructure checker | `.venv/bin/python scripts/check_infra.py` | **97 checks, 0 failed**, exit 0 |
| YAML parsing | `.venv/bin/python -c "import yaml,pathlib; [yaml.safe_load(pathlib.Path(p).read_text()) for p in ('docker-compose.yml','docker-compose.dev.yml')]; print('both files parse')"` | `both files parse`, exit 0 |
| Compose dependency, health, env, volume, migration checks | `.venv/bin/python audit_validate_tmp.py` (temporary script, deleted after the run) | **51 checks, 0 failed**, exit 0 |
| Python lint | `.venv/bin/ruff check scripts/check_infra.py audit_validate_tmp.py` | `All checks passed!`, exit 0 |
| Python syntax | `.venv/bin/python -m compileall -q scripts services/api-gateway/app/core services/api-gateway/app/api/v1/health.py infrastructure/database/migrations` | exit 0 |
| Frontend install | `cd apps/frontend && npm ci --no-audit --no-fund` | exit 0 |
| Frontend production build | `NEXT_PUBLIC_API_URL=/api/v1 API_PROXY_TARGET=http://127.0.0.1:8000 NEXT_TELEMETRY_DISABLED=1 npm run build` | exit 0; Next.js 16.5.1; `.next/standalone/server.js` and `.next/static/` produced |
| Standalone runtime, as the image starts it | copy `.next/standalone` and `.next/static`, then `PORT=3101 HOSTNAME=127.0.0.1 NODE_ENV=production node server.js` | server ready; `GET /login` → **200**; process stopped by PID |
| Development database, read-only | Python `sqlite3` opened `data/nexus.db` with `mode=ro` | `alembic_version = 0010`, **34 tables** |
| Migration chain | `grep -h "^revision\|^down_revision" infrastructure/database/migrations/versions/*.py` | 0001 → 0002 → … → 0010, **one head** |
| Docker presence | `docker --version`, `docker compose version` | `command not found` for both |

The temporary script (51 checks) verified:

* `migrate` and `api` need `db` healthy, and `db` has a Compose health check.
* `frontend` needs `api` healthy, and `api` has a health check in the Dockerfile.
* `api` needs `migrate` to complete, and `migrate` has `restart: "no"`.
* Every service uses the `nexus` network; every long-running service restarts.
* Every `environment` key in `api` and `migrate` is a real `Settings` field.
* No `COPY` source is excluded by `.dockerignore`.
* The migration command, `alembic.ini` `script_location`, and copied
  `infrastructure/` folder agree.
* `env.py` reads `DATABASE_URL` and converts `asyncpg` to `psycopg`; `psycopg[binary]`
  is in `requirements.txt`.
* The database container does not mount host `data/` or `nexus.db`.
* The API container URL is PostgreSQL, not SQLite.

## 5. Migration safety

| Question | Finding | Status |
| --- | --- | --- |
| Correct configuration file? | `migrate` runs `alembic -c /app/alembic.ini upgrade head`. `alembic.ini` is copied to `/app`, the image `WORKDIR` is `/app`, and `script_location = infrastructure/database/migrations` exists in the image. | PASS (static) |
| Waits for PostgreSQL? | `migrate.depends_on.db.condition: service_healthy` with `pg_isready` (12 retries, 10 s start period). | PASS (static) |
| API waits for migrations? | `api.depends_on.migrate.condition: service_completed_successfully`; `restart: "no"` on `migrate`. | PASS (static) |
| API startup cannot create tables? | `AUTO_CREATE_TABLES: "false"` in `api`, `migrate` and the dev override. | PASS (static) |
| SQLite data safe? | `data/` is in `.dockerignore`; `db` mounts only `nexus_pgdata`; the container `DATABASE_URL` is PostgreSQL. `data/nexus.db` is unchanged at `0010`, 34 tables. | PASS |
| SQLite and PostgreSQL mixed? | `env.py` reads one `DATABASE_URL`; the container value overrides `.env`; drivers `asyncpg` (app) and `psycopg` (Alembic) are both installed. | PASS (static) |
| New migration needed? | No. The schema and code were not changed. No migration file was added. | PASS |

## 6. Frontend standalone output

* `apps/frontend/next.config.ts` still has `output: "standalone"`.
* `next build` exited 0 and produced `.next/standalone/server.js` and
  `.next/static/`.
* Running the standalone output the same way as the image (`node server.js`,
  production mode, `PORT`, `HOSTNAME`) returned `200` for `/login`.
* `Dockerfile.frontend` copies exactly `.next/standalone` and `.next/static`,
  runs as `node`, and declares a health check on `/login`.
* The project still has no `public/` folder, and the Dockerfile does not copy one.

## 7. Documentation

Checked against the repository:

* `scripts/dev_api.py`, `scripts/seed_demo.py`, `scripts/benchmark_retrieval.py`
  and `scripts/check_infra.py` exist.
* `apps/frontend/.env.example` exists; `npm run dev|lint|typecheck|test|build`
  exist in `package.json`; `engines.node` is `>=20.9`, as documented.
* `alembic.ini` is at the root and `python -m alembic …` runs from the root.
* The documented `0010` head and "34 tables" match the actual database.
* `README.md` links to both Phase 8 documents.
* Docker guides state the Docker limitation and mark commands `[not run]`.

Fixed in this audit: the two `AUTO_CREATE_TABLES` statements and the
`DATABASE_URL` sentence in §3.

## 8. Status summary

| Area | Status |
| --- | --- |
| Python syntax and lint | **PASS** |
| Infrastructure checker (97 checks) | **PASS** |
| YAML parsing (both Compose files) | **PASS** |
| Dockerfile `COPY` / stage / `.dockerignore` checks | **PASS** (static) |
| Compose dependencies and health checks | **PASS** (static) |
| Volume and network declarations | **PASS** (static) |
| Compose environment keys vs `Settings` | **PASS** (static) |
| Frontend standalone build and runtime | **PASS** |
| SQLite data and Alembic head | **PASS** (read-only) |
| Migration command and working directory | **PASS** (static) |
| Documentation consistency | **PASS** after 3 fixes |
| `docker build` (both images) | **NOT VERIFIED** |
| `docker compose config` | **NOT VERIFIED** |
| `docker compose up`, health, restart, volume persistence | **NOT VERIFIED** |
| PostgreSQL 16 + pgvector migration and query | **NOT VERIFIED** |
| Ollama install, model pull, inference | **NOT VERIFIED** |
| Full backend test suite | **NOT VERIFIED** (dev requirements not installed) |

## 9. Remaining blockers

1. **No Docker in the audit environment.** Image builds and container behaviour
   can only be tested on your Windows machine.
2. **No PostgreSQL server and no pgvector.** The `vector(384)` path and the HNSW
   index have never run in an audit environment.
3. **No Ollama and no model.** The provider is covered by mocked tests only.
4. **Full dev requirements were not installed here**, so `pytest`, `mypy`,
   `bandit` and `pip-audit` were not re-run.

None of these is a code defect. They are environment limits.

## 10. Exact commands to run on Windows 11 (PowerShell)

Run from `D:\Projects\NexusAI`. Do not overwrite an existing `.env`.

### 10.1 Prepare

```powershell
Set-Location D:\Projects\NexusAI
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
python scripts\check_infra.py
python -m ruff check packages services tests scripts
Set-Location apps\frontend
npm ci
Set-Location ..\..
```

Expected: `97 checks, 0 failed` and `All checks passed!`.

### 10.2 Docker prerequisites

```powershell
docker --version
docker compose version
docker run --rm hello-world
```

Expected: two version lines and "Hello from Docker". If `docker run` fails, start
Docker Desktop and wait for "Engine running".

### 10.3 Environment

```powershell
Copy-Item .env.example .env      # only if .env does not exist
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "import secrets; print(secrets.token_urlsafe(24))"
notepad .env
```

Set in `.env`:

```text
SECRET_KEY=<the 48-byte value>
POSTGRES_DB=nexus
POSTGRES_USER=nexus
POSTGRES_PASSWORD=<the 24-byte value>
```

### 10.4 Validate and build the stack

```powershell
docker compose config --quiet
docker compose config --services
docker compose build
docker image ls | Select-String nexus
```

Expected services: `db`, `migrate`, `api`, `frontend`. Expected images:
`nexus-api:local` and `nexus-web:local`.

### 10.5 Start and check

```powershell
docker compose up -d
docker compose ps
docker compose logs migrate
```

Expected: `db`, `api` and `frontend` are `healthy`; `migrate` is `exited (0)`.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health/live
Invoke-RestMethod http://127.0.0.1:8000/health/ready
(Invoke-WebRequest http://localhost:3000/login -UseBasicParsing).StatusCode
Invoke-RestMethod http://localhost:3000/api/v1/health
docker compose exec db psql -U nexus -d nexus -c "\dt"
docker compose exec db psql -U nexus -d nexus -c "SELECT extversion FROM pg_extension WHERE extname='vector';"
```

Expected: live `alive`; ready `ready` with database `up`; `/login` `200`; API
health JSON through the proxy; 34 tables; a `vector` extension version.

### 10.6 Persistence and shutdown

```powershell
docker compose restart
docker compose ps
docker compose stop
docker compose down
```

Data must survive `restart` and `down`. Never run `docker compose down -v` on a
database you want to keep.

### 10.7 Optional checks

```powershell
# Development override
docker compose -f docker-compose.yml -f docker-compose.dev.yml up

# Ollama in a container
docker compose --profile ollama up -d ollama
docker compose exec ollama ollama list

# Host SQLite path, unchanged
python -m alembic current
```

Expected: `0010 (head)` for the host database.

## 11. Stop point

Prompt 1.1 is complete. No commit, no push, no release. The next step is Phase 8
Prompt 2, but run the Windows commands in §10 first. Report their real output
before any claim that the containers work.
