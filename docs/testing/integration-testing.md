# Integration testing

Integration tests run the real FastAPI app against a temporary SQLite database
with in-memory storage.

## What they prove

* Routers, contracts, services, repositories and migrations agree.
* Tenant and permission checks happen at the service boundary.
* Background-free ingestion produces chunks and embeddings.
* Answers carry citations and abstain correctly.
* Approval state changes persist.

## Run

```powershell
python -m pytest tests/integration -q
python -m pytest tests/integration/test_documents_and_rag.py -q
```

## Notes

* Each test gets a clean database; there is no shared state.
* The extractive provider keeps output deterministic.
* PostgreSQL-specific SQL is not exercised by these tests.

## Related

* [Backend testing](backend-testing.md)
* [Database architecture](../architecture/database-architecture.md)
