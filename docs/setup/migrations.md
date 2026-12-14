# Database migrations

Alembic is the schema authority. Configuration: `alembic.ini`; environment:
`infrastructure/database/migrations/env.py`; versions:
`infrastructure/database/migrations/versions`.

```powershell
python -m alembic current          # show the applied revision
python -m alembic upgrade head     # apply all migrations
python -m alembic check            # detect model/schema drift
python -m alembic downgrade -1     # step back one revision
```

Rules:

* Do not create a migration unless the models changed.
* Set `AUTO_CREATE_TABLES=false` where migrations own the schema.
* Back up `data/nexus.db` before a risky change.
* The chain is `0001` → `0010` with a single head.

Verified on SQLite: `upgrade head`, `check`, `downgrade base` and `upgrade head`
all succeed. PostgreSQL migration execution is not verified.

## Related

* [Database architecture](../architecture/database-architecture.md)
* [Database setup](database-setup.md)
