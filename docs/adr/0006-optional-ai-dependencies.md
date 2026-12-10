# ADR 0006 — Optional heavy AI dependencies are not installed by default

Status: accepted (2026-12-10)

## Context

`sentence-transformers`, `langgraph`, `ragas`, `pytesseract` and `torch` add
hundreds of megabytes and can pull CUDA wheels. The laptop has limited disk space
and no GPU.

## Decision

`requirements.txt` contains only what the default configuration executes. The
optional integrations are implemented behind lazy imports with explicit status
reporting:

| Integration | Code | Status |
| --- | --- | --- |
| Ollama LLM | `nexus_ai_core/providers/ollama.py` | Implemented, needs a local server |
| Ollama embeddings | `nexus_ai_core/embeddings/ollama.py` | Implemented, needs a local server |
| OpenAI-compatible | `providers/openai_compatible.py` | Implemented, off by default |
| sentence-transformers | `embeddings/sentence_transformers.py` | Implemented, lazy import, `pip install sentence-transformers` |
| LangGraph | `ai_orchestrator/application/graph.py` | Node graph implemented, `pip install langgraph` |
| Tesseract OCR | `ingestion_service/infrastructure/extractors.py` | Adapter implemented, needs binary + `pytesseract` + `pillow` |
| RAGAS | — | Not implemented; metric interfaces exist |

## Consequences

* Base install stays under ~200 MB (dominated by pandas and PyMuPDF).
* A missing optional package produces a clear `ProviderUnavailableError` with the
  install command, never an `ImportError` at startup.
* `/health` and `/health/components` report which provider and orchestrator mode is
  active, so nobody has to guess.
