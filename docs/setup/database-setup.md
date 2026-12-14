# Database setup

The application supports two databases:

| Database | Use | Vector search |
| --- | --- | --- |
| SQLite (`sqlite+aiosqlite`) | Default, zero setup, tests, CI | Python cosine scoring, no ANN index |
| PostgreSQL 16 + pgvector | Production target, Docker stack | `vector(384)` columns, HNSW cosine index, GIN full-text |

The schema is owned by Alembic: 10 migrations, `0001` … `0010`, single head.

**Verification status.** The SQLite path was executed in this environment:
`alembic upgrade head` (stamped on an existing schema), `alembic current` →
`0010`, `alembic check` → `No new upgrade operations detected.`,
`alembic downgrade`/`upgrade` in CI. PostgreSQL and pgvector were **not** run
here; those commands are marked `[not run]`.

## 1. SQLite (default)

Nothing to install. The file is `data/nexus.db`, relative to the repository root.

```powershell
python -m alembic upgrade head
python -m alembic current
```

Expected:

```text
INFO  [alembic.runtime.migration] Context impl SQLiteImpl.
0010 (head)
```

`AUTO_CREATE_TABLES=true` also creates missing tables at API startup. That is a
development convenience only: use migrations everywhere else.

Backup and restore are a file copy. Stop the API first so no write is in flight:

```powershell
Stop-Process -Id (Get-NetTCPConnection -LocalPort 8000).OwningProcess
Copy-Item data\nexus.db "data\nexus-$(Get-Date -Format yyyyMMdd-HHmm).db.bak"
```

Restore: copy the backup back to `data\nexus.db` and restart.

## 2. PostgreSQL 16 with pgvector (Windows, native)

### 2.1 Install `[not run]`

1. Install PostgreSQL 16 for Windows: <https://www.postgresql.org/download/windows/>
2. Install pgvector. Two options:
   * **Docker** — use the `pgvector/pgvector:pg16` image (see §3); this is the
     simplest route and needs no local build.
   * **Native build** — install Visual Studio Build Tools, then follow
     <https://github.com/pgvector/pgvector#windows>:
     `set "PGROOT=C:\Program Files\PostgreSQL\16"`, then `nmake /F Makefile.win`,
     then `nmake /F Makefile.win install`.
3. Verify the extension files exist:
   `Test-Path "C:\Program Files\PostgreSQL\16\share\extension\vector.control"` → `True`.

### 2.2 Create the database and the extension `[not run]`

```powershell
$env:PGPASSWORD = "<postgres password chosen at install>"
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE ROLE nexus LOGIN PASSWORD '<generated password>';"
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE DATABASE nexus OWNER nexus;"
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U nexus -d nexus -c "CREATE EXTENSION IF NOT EXISTS vector;"
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U nexus -d nexus -c "SELECT extversion FROM pg_extension WHERE extname='vector';"
```

`CREATE EXTENSION` needs a role that may install extensions. Migration `0001`
also runs `CREATE EXTENSION IF NOT EXISTS vector`, so the migration works with a
superuser or with the extension pre-installed by a superuser. If the application
role may not install extensions, run the `CREATE EXTENSION` line as `postgres`
first.

### 2.3 Point the application at it `[not run]`

`.env`:

```text
DATABASE_URL=postgresql+asyncpg://nexus:<password>@localhost:5432/nexus
AUTO_CREATE_TABLES=false
```

Then:

```powershell
python -m alembic upgrade head
python -m alembic current
```

Expected: `0010 (head)`. Check the vector column:

```powershell
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U nexus -d nexus -c "SELECT format_type(atttypid, atttypmod) FROM pg_attribute WHERE attrelid='document_chunks'::regclass AND attname='embedding';"
```

Expected: `vector(384)`.

> **Dimension rule.** The schema is `vector(384)`. `EMBEDDING_DIMENSIONS` must stay
> `384`, and an embedding model that produces another size (for example
> `nomic-embed-text`, 768) needs a new migration and a full re-index first.

## 3. PostgreSQL with pgvector in Docker `[not run]`

```powershell
docker compose up -d db
docker compose logs db
```

The image `pgvector/pgvector:pg16` already contains the extension; no build is
needed. The database and role are created by the container on the first start of
an empty volume, from `POSTGRES_DB`, `POSTGRES_USER` and `POSTGRES_PASSWORD`.

```powershell
docker compose exec db psql -U nexus -d nexus -c "SELECT extversion FROM pg_extension WHERE extname='vector';"
```

`db` has a health check (`pg_isready`, 5 s interval, 12 retries). The `migrate`
service waits for it, runs `alembic upgrade head` with the API image, and exits.

## 4. Migration commands

| Command | Effect | Safe to repeat |
| --- | --- | --- |
| `python -m alembic upgrade head` | Applies every pending migration | Yes |
| `python -m alembic current` | Prints the applied revision | Yes |
| `python -m alembic history --verbose` | Lists revisions | Yes |
| `python -m alembic check` | Compares models with the database | Yes |
| `python -m alembic downgrade -1` | Rolls back one revision | **Drops the data in those tables** |
| `python -m alembic downgrade base` | Empties the schema | **Destructive** — local/test only |
| `python -m alembic stamp head` | Records a revision without running it | Only when the schema already matches |

### The "table already exists" case

Symptom:

```text
sqlalchemy.exc.OperationalError: table organizations already exists
```

Cause: the tables exist but `alembic_version` is empty, which happens when tables
were created by `AUTO_CREATE_TABLES` or by an older workflow.

Correct fix — never delete the database:

```powershell
python -m alembic stamp head
python -m alembic check
```

`alembic check` then prints `No new upgrade operations detected.` if the schema and
the models agree. If it reports differences, review them before stamping.

## 5. Fresh-database test

Prove the migrations work on an empty database without touching real data:

```powershell
$env:DATABASE_URL = "sqlite+aiosqlite:///./data/migration-test.db"
python -m alembic upgrade head
python -m alembic check
python -m alembic current
python -m alembic downgrade base
Remove-Item Env:DATABASE_URL
Remove-Item data\migration-test.db
```

`infrastructure/database/migrations/env.py` reads `DATABASE_URL` from the process
environment before it reads `.env`, so the temporary value is used and
`data/nexus.db` is not touched.

## 6. Backup and restore

### PostgreSQL `[not run]`

Dump (custom format, compressed, restorable):

```powershell
docker compose exec -T db pg_dump -U nexus -d nexus -Fc > nexus-$(Get-Date -Format yyyyMMdd-HHmm).dump
```

Native `pg_dump` is the same command with
`& "C:\Program Files\PostgreSQL\16\bin\pg_dump.exe" -U nexus -h localhost -Fc -f backup.dump nexus`.

Restore into an **empty** database (this is destructive to that database):

```powershell
docker compose exec -T db psql -U nexus -d postgres -c "CREATE DATABASE nexus_restore OWNER nexus;"
docker compose exec -T db pg_restore -U nexus -d nexus_restore --no-owner < nexus-20261212-0900.dump
```

Then set `DATABASE_URL` to the restored database and start the API.

### Files

The database stores upload paths, not file bytes. Back up the documents volume
too:

```powershell
docker run --rm -v nexus-ai_nexus_documents:/data -v ${PWD}:/backup alpine tar czf /backup/documents.tar.gz -C /data .
```

Without the file volume a restored database has rows that point at missing files.

### Agent checkpoints

`/data/agent/agent_checkpoints.sqlite` (volume `nexus_agent`) holds paused
research runs. It can be regenerated; paused approvals are lost if it is deleted.

## 7. Restore checklist

1. Stop the API (`docker compose stop api`, or `Ctrl+C`).
2. Restore the database dump into an empty database.
3. Restore the documents volume.
4. Run `alembic current` and confirm `0010`.
5. Start the API and check `GET /health/ready` → `ready`.
6. Open one document and one chat question to confirm files and citations.

## 8. What not to do

* Do not drop or recreate a database that holds your data to fix a migration
  error. Use `stamp` after confirming the schema matches.
* Do not run `docker compose down -v` unless the data is disposable.
* Do not change `EMBEDDING_DIMENSIONS`; the column type is fixed by the migration.
* Do not point `AUTO_CREATE_TABLES=true` at a shared database.
* Do not run `alembic downgrade` against a database you did not take a backup of.
