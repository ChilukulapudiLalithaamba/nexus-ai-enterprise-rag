# Backend testing

## Commands

```powershell
python -m pytest -q
python -m pytest tests/unit -q
python -m pytest tests/integration tests/security -q
python -m pytest tests/integration/test_rag_engine.py -q
python -m pytest -q --cov=services --cov=packages
```

Configuration lives in `pyproject.toml`: `pythonpath`, `testpaths`, asyncio mode
and warning filters.

## Fixtures

`tests/conftest.py` builds an isolated application with a temporary SQLite
database, in-memory storage and the extractive provider, then registers an
account for integration tests.

## Coverage by area

| Area | Example test |
| --- | --- |
| Auth | `test_auth_api.py`, `test_auth_phase2.py` |
| Isolation | `test_retrieval_security.py` |
| Documents | `test_documents_and_rag.py`, `test_document_versions.py` |
| Retrieval | `test_hybrid_retrieval.py`, `test_retrieval_engine.py` |
| RAG | `test_rag_engine.py`, `test_rag_context_and_citations.py` |
| Agents | `test_agents_api.py`, `test_agents_graph.py` |
| Evaluation | `test_retrieval_metrics.py`, `test_phase7_evaluators.py` |

## Writing a test

* Use the existing fixtures; do not create real tenants.
* Assert behavior, not implementation details.
* For permissions, call the API as the restricted role and expect `403`.
* For tenant isolation, create a second organization and expect `404`.

## Related

* [Testing guide](testing-guide.md)
