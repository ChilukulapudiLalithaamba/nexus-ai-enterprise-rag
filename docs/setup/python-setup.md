# Python setup

```powershell
cd D:\Projects
exus-ai-enterprise-rag
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
python -c "import fastapi, sqlalchemy, pymupdf; print('ok')"
```

* Runtime packages are in `requirements.txt`; development tools in
  `requirements-dev.txt`.
* The service packages are imported through `PYTHONPATH` set by
  `scripts/dev_api.py` and `pyproject.toml`; they are not installed as separate
  distributions.
* Optional extras (sentence-transformers, LangGraph, RAGAS) are not installed by
  default. See [optional AI dependencies](../adr/0006-optional-ai-dependencies.md).
* Python syntax check: `python -m compileall -q packages services scripts`.

## Related

* [Windows installation](windows-installation.md)
* [Testing guide](../testing/testing-guide.md)
