# Local development

## Daily loop

```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest -q
python -m ruff check packages services tests scripts
python scripts\dev_api.py
```

In a second terminal:

```powershell
cd apps\frontend
npm run dev
```

## Useful commands

| Task | Command |
| --- | --- |
| Seed demo data | `python scripts\seed_demo.py` |
| Rotate demo password | `python scripts\seed_demo.py --rotate-password` |
| Check infrastructure | `python scripts\check_infra.py` |
| Check documentation links | `python scripts\check_docs_links.py` |
| Retrieval benchmark | `python scripts\benchmark_retrieval.py` (see `--help`) |
| Inspect migrations | `python -m alembic current` |

## Consistency rules

* Use the repository scripts; do not invent module names.
* Keep `EMBEDDING_DIMENSIONS=384`.
* Do not commit `data/`, `.env` or `.local-demo-credentials.txt`.
* Run the checks in [testing](../testing/testing-guide.md) before a pull request.

## Related

* [Windows installation](windows-installation.md)
* [Troubleshooting](../operations/troubleshooting.md)
