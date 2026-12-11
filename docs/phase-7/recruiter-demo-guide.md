# Recruiter Demo Guide

Use the default extractive provider. No paid API or model download is required.

## Workflow

1. Start backend: `python scripts/dev_api.py`
2. Start frontend: `cd apps/frontend && npm run dev`
3. Register or log in.
4. Create or select a workspace.
5. Upload `benchmarks/datasets/seed/retention-policy.txt`.
6. Wait for ingestion to finish.
7. Ask: "How long are customer documents retained?"
8. Inspect the cited answer and open the citation source.
9. Start an agent research workflow from `/research`.
10. Review an approval request from `/approvals`.
11. Approve or reject the request.
12. Inspect the execution trace.
13. Run an evaluation from `/evaluation`.
14. Review quality metrics.
15. Inspect traces and alerts from `/observability`.

## Steps Requiring External Configuration

- Semantic answers require Ollama or an OpenAI-compatible provider.
- PostgreSQL and pgvector require a running PostgreSQL instance.
- LangGraph requires the optional dependency.
- OCR requires Tesseract.