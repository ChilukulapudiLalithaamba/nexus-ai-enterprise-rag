# Backup and restore

## SQLite (development)

Stop the API, then copy:

```powershell
Copy-Item data
exus.db backups
exus-$(Get-Date -Format yyyyMMdd-HHmm).db
Copy-Item data\documents backups\documents-$(Get-Date -Format yyyyMMdd) -Recurse
```

Restore by copying both back while the API is stopped.

## PostgreSQL (production target, not verified here)

* Use `pg_dump` and `pg_restore`.
* Include the pgvector extension in the target database.
* Back up uploaded files separately — they are not in the database.

## Rules

* Keep `SECRET_KEY` with the backup set; tokens are signed with it.
* Test a restore before you need one.
* Never commit database files or uploads.
* Demo credentials live in a Git-ignored file; back them up separately if needed.

## Related

* [Database architecture](../architecture/database-architecture.md)
* [Deployment overview](deployment-overview.md)
