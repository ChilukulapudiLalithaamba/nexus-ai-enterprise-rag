"""Reproducible retrieval benchmark.

Two parts:

1. strategy comparison on the labelled `nexus_demo` dataset (seed documents);
2. scale test on synthetic corpora of 20, 100 and 300 documents.

Everything runs in one process against a temporary SQLite database with the
hashing embedding provider. No external service or model download is needed.
Results describe this machine and this configuration only.

Usage (from the repository root, with the virtual environment active):

    python scripts/benchmark_retrieval.py
    python scripts/benchmark_retrieval.py --sizes 20 100 --searches 5
"""

from __future__ import annotations

import argparse
import asyncio
import json
import resource
import statistics
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "benchmarks" / "reports"
SEED_DIR = ROOT / "benchmarks" / "datasets" / "seed"
REPORT_JSON = REPORTS / "retrieval-benchmark.json"
REPORT_MD = REPORTS / "retrieval-benchmark.md"

WORDS = [
    "retention", "backup", "access", "control", "audit", "policy", "workspace",
    "document", "archive", "restore", "encryption", "token", "gateway", "incident",
    "rollback", "network", "storage", "schedule", "compliance", "review", "evidence",
    "report", "customer", "vendor", "contract", "approval", "tokenization", "region",
    "latency", "cluster", "index", "queue", "worker", "retry", "failure",
    "monitoring", "escalation", "owner", "quarter", "annual", "quarterly", "purge",
    "export", "import", "checksum", "replica",
]


def synthetic_document(number: int, paragraphs: int = 20) -> str:
    lines = []
    for index in range(paragraphs):
        start = (number * 11 + index * 5) % len(WORDS)
        body = " ".join(WORDS[(start + step) % len(WORDS)] for step in range(40))
        lines.append(
            f"Section {index}. {body}. Record REF-{number:04d}-{index:02d} applies to "
            f"workspace group {number % 17}."
        )
    return "\n\n".join(lines)


def memory_mb() -> float:
    # ru_maxrss is KiB on Linux.
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(usage / 1024, 1)


def p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(0.95 * len(ordered) + 0.999999) - 1))
    return round(ordered[index], 2)


def summarise(values: list[float]) -> dict[str, float]:
    return {
        "average_ms": round(statistics.fmean(values), 2) if values else 0.0,
        "p95_ms": p95(values),
        "max_ms": round(max(values), 2) if values else 0.0,
    }


async def build_app(tmp: Path):
    # Imported after the env is set so module-level settings stay harmless.
    from app.core.config import Settings
    from app.core.container import Container
    from app.main import create_app
    from document_service.infrastructure.storage import InMemoryStorage
    from nexus_common.db.session import Database
    from nexus_observability.metrics import NoOpMetrics

    await asyncio.to_thread(tmp.mkdir, parents=True, exist_ok=True)
    settings = Settings(
        environment="test",
        database_url=f"sqlite+aiosqlite:///{tmp}/benchmark.db",
        secret_key="benchmark-secret-key-with-at-least-32-characters",
        rate_limit_enabled=False,
        log_json=False,
        llm_provider="extractive",
        embedding_provider="hashing",
        ingestion_run_mode="inline",
        datasets_dir="benchmarks/datasets",
    )
    database = Database(settings.database_url)
    container = Container.build(
        settings, database=database, storage=InMemoryStorage(), metrics=NoOpMetrics()
    )
    await container.startup()
    return create_app(settings, container), container


async def register(client: httpx.AsyncClient) -> dict[str, str]:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "benchmark@example.com",
            "password": "NexusBenchPass1",
            "full_name": "Benchmark User",
            "organization_name": "Benchmark Org",
            "workspace_name": "Benchmark Space",
        },
    )
    response.raise_for_status()
    token = response.json()["data"]["tokens"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def upload(
    client: httpx.AsyncClient, headers: dict[str, str], filename: str, text: str
) -> float:
    started = time.perf_counter()
    response = await client.post(
        "/api/v1/documents",
        headers=headers,
        files={"file": (filename, text.encode("utf-8"), "text/plain")},
    )
    response.raise_for_status()
    return (time.perf_counter() - started) * 1000


async def run_comparison(client, headers) -> dict:
    for path in sorted(SEED_DIR.glob("*.txt")):
        await upload(client, headers, f"{path.stem}.txt", path.read_text(encoding="utf-8"))
    response = await client.post(
        "/api/v1/evaluation/compare",
        headers=headers,
        json={"dataset_name": "nexus_demo", "top_k": 3},
    )
    response.raise_for_status()
    return response.json()["data"]


async def run_scale(client, headers, size: int, searches: int) -> dict:
    ingestion: list[float] = []
    for number in range(size):
        ingestion.append(
            await upload(
                client,
                headers,
                f"corpus-{number:03d}.txt",
                synthetic_document(number),
            )
        )
    strategies = ["semantic_only", "lexical_only", "hybrid", "hybrid_rerank"]
    latency: dict[str, dict[str, float]] = {}
    candidates: dict[str, float] = {}
    for strategy in strategies:
        times: list[float] = []
        fused: list[int] = []
        for index in range(searches):
            body = {
                "query": f"retention REF-{index:03d} backup",
                "top_k": 8,
                "strategy": "hybrid" if strategy == "hybrid_rerank" else strategy,
                "rerank": strategy == "hybrid_rerank",
            }
            started = time.perf_counter()
            response = await client.post(
                "/api/v1/retrieval/search", headers=headers, json=body
            )
            response.raise_for_status()
            times.append((time.perf_counter() - started) * 1000)
            fused.append(response.json()["data"]["candidate_counts"].get("fused", 0))
        latency[strategy] = summarise(times)
        candidates[strategy] = round(statistics.fmean(fused), 1) if fused else 0.0
    return {
        "documents": size,
        "chunks": None,
        "ingestion_ms": summarise(ingestion),
        "searches_per_strategy": searches,
        "latency": latency,
        "average_fused_candidates": candidates,
        "memory_max_rss_mb": memory_mb(),
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[20, 100, 300])
    parser.add_argument("--searches", type=int, default=8)
    parser.add_argument("--skip-compare", action="store_true")
    args = parser.parse_args()

    REPORTS.mkdir(parents=True, exist_ok=True)
    report: dict[str, object] = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "environment": {
            "database": "sqlite (exact cosine + BM25 in Python)",
            "embedding_provider": "hashing (deterministic, no model download)",
            "reranker": "none installed; hybrid_rerank degrades with a warning",
            "python_process": "single process, in-memory ASGI transport",
        },
    }

    with tempfile.TemporaryDirectory(prefix="nexus-benchmark-") as directory:
        tmp = Path(directory)
        comparison_app, comparison_container = await build_app(tmp / "compare")
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=comparison_app),
                base_url="http://benchmark",
                timeout=120.0,
            ) as client:
                headers = await register(client)
                if not args.skip_compare:
                    report["comparison"] = await run_comparison(client, headers)
        finally:
            await comparison_container.shutdown()

        scale: list[dict] = []
        for size in args.sizes:
            scale_app, scale_container = await build_app(tmp / f"scale-{size}")
            try:
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=scale_app),
                    base_url="http://benchmark",
                    timeout=180.0,
                ) as client:
                    headers = await register(client)
                    scale.append(await run_scale(client, headers, size, args.searches))
            finally:
                await scale_container.shutdown()
        report["scale"] = scale

    REPORT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    REPORT_MD.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"\nWritten to {REPORT_JSON} and {REPORT_MD}")


def render_markdown(report: dict) -> str:
    lines = [
        "# Retrieval benchmark report",
        "",
        f"Generated: {report['generated_at']}",
        "",
        "Database: SQLite with exact cosine and Python BM25. Embedding provider:",
        "deterministic hashing. These numbers describe a small local run; they are",
        "not a production throughput claim.",
        "",
    ]
    comparison = report.get("comparison")
    if comparison:
        lines += [
            "## Strategy comparison (`nexus_demo`, k=3, 6 cases)",
            "",
            "| Strategy | Recall@3 | nDCG@3 | MRR | Hit rate@3 | MAP@3 | Avg latency (ms) |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
        for item in comparison["strategies"]:
            metrics = item["metrics"]
            lines.append(
                f"| {item['label']} | {metrics.get('recall@3', 0):.4f} | "
                f"{metrics.get('ndcg@3', 0):.4f} | {metrics.get('mrr', 0):.4f} | "
                f"{metrics.get('hit_rate@3', 0):.4f} | {metrics.get('map@3', 0):.4f} | "
                f"{item['latency_ms']['average']:.1f} |"
            )
        lines += [
            "",
            f"Best per metric: `{json.dumps(comparison['best_by_metric'], sort_keys=True)}`.",
            "",
            "Reranking requested but unavailable is reported as `reranked_results=false`.",
            "",
        ]
    scale = report.get("scale") or []
    if scale:
        lines += [
            "## Scale test",
            "",
            "| Documents | Ingest avg (ms) | Semantic avg (ms) | Lexical avg (ms) | "
            "Hybrid avg (ms) | Hybrid p95 (ms) | Hybrid+rerank avg (ms) | Max RSS (MB) |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for item in scale:
            latency = item["latency"]
            lines.append(
                f"| {item['documents']} | {item['ingestion_ms']['average_ms']:.1f} | "
                f"{latency['semantic_only']['average_ms']:.1f} | "
                f"{latency['lexical_only']['average_ms']:.1f} | "
                f"{latency['hybrid']['average_ms']:.1f} | "
                f"{latency['hybrid']['p95_ms']:.1f} | "
                f"{latency['hybrid_rerank']['average_ms']:.1f} | "
                f"{item['memory_max_rss_mb']:.1f} |"
            )
        lines += [
            "",
            "SQLite scoring is in Python, so latency grows with the candidate window.",
            "PostgreSQL with pgvector and GIN indexes was not available for this run.",
            "",
        ]
    return "\n".join(lines)


if __name__ == "__main__":
    asyncio.run(main())
