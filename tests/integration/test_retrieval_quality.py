"""Retrieval quality intelligence, feedback and strategy comparison tests."""

from __future__ import annotations

import httpx

from conftest import SEED_DOCUMENTS, upload_text


async def _search(account, body: dict) -> httpx.Response:
    return await account.post("/api/v1/retrieval/search", json=body)


async def _seed(account) -> None:
    for filename, text in SEED_DOCUMENTS.items():
        await upload_text(account, filename, text)


async def test_search_records_quality_event_without_query_text(account) -> None:
    await _seed(account)
    response = await _search(account, {"query": "backup frequency", "top_k": 3})
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["original_query"] == "backup frequency"
    assert data["processed_query"]
    assert data["query_expansions"] == []

    quality = await account.get("/api/v1/retrieval/quality?window_days=7")
    assert quality.status_code == 200, quality.text
    summary = quality.json()["data"]
    assert summary["requests"] >= 1
    assert summary["strategy_usage"]["hybrid"] >= 1
    assert summary["average_latency_ms"] > 0
    assert 0.0 <= summary["empty_rate"] <= 1.0
    assert summary["feedback_total"] == 0
    assert "backup frequency" not in str(summary), "query text must never be stored"


async def test_feedback_is_stored_and_summarised(account) -> None:
    await _seed(account)
    search = await _search(account, {"query": "backup frequency", "top_k": 2})
    chunk = search.json()["data"]["results"][0]

    created = await account.post(
        "/api/v1/retrieval/feedback",
        json={"rating": "relevant", "chunk_id": chunk["chunk_id"]},
    )
    assert created.status_code == 200, created.text
    body = created.json()["data"]
    assert body["rating"] == "relevant"
    assert body["chunk_id"] == chunk["chunk_id"]

    partial = await account.post(
        "/api/v1/retrieval/feedback",
        json={
            "rating": "partially_relevant",
            "document_id": chunk["document_id"],
            "comment": "Partly answers the question.",
        },
    )
    assert partial.status_code == 200, partial.text

    quality = await account.get("/api/v1/retrieval/quality")
    summary = quality.json()["data"]
    assert summary["feedback_total"] == 2
    assert summary["feedback"]["relevant"] == 1
    assert summary["feedback"]["partially_relevant"] == 1


async def test_feedback_requires_a_target_and_valid_rating(account) -> None:
    empty = await account.post("/api/v1/retrieval/feedback", json={"rating": "relevant"})
    assert empty.status_code == 422

    bad_rating = await account.post(
        "/api/v1/retrieval/feedback",
        json={"rating": "excellent", "document_id": "00000000-0000-0000-0000-000000000001"},
    )
    assert bad_rating.status_code == 422

    unknown = await account.post(
        "/api/v1/retrieval/feedback",
        json={
            "rating": "relevant",
            "document_id": "00000000-0000-0000-0000-000000000099",
        },
    )
    assert unknown.status_code == 404


async def test_feedback_export_is_anonymized(account) -> None:
    await _seed(account)
    search = await _search(account, {"query": "retention", "top_k": 1})
    chunk = search.json()["data"]["results"][0]
    await account.post(
        "/api/v1/retrieval/feedback",
        json={"rating": "not_relevant", "chunk_id": chunk["chunk_id"]},
    )

    export = await account.get("/api/v1/retrieval/feedback/export?window_days=30")
    assert export.status_code == 200, export.text
    data = export.json()["data"]
    assert data["record_count"] == 1
    record = data["records"][0]
    assert record["rating"] == "not_relevant"
    assert record["had_chunk"] is True
    serialized = str(data)
    assert str(account.organization_id) not in serialized
    assert str(account.workspace_id) not in serialized
    assert str(chunk["document_id"]) not in serialized
    assert "retention" not in serialized


async def test_strategy_comparison_uses_one_dataset_for_every_strategy(account) -> None:
    await _seed(account)
    response = await account.post(
        "/api/v1/evaluation/compare",
        json={"dataset_name": "nexus_demo", "top_k": 3},
    )
    assert response.status_code == 200, response.text
    report = response.json()["data"]
    assert report["dataset_name"] == "nexus_demo"
    assert report["case_count"] == 6
    assert report["dataset_version"] == "1.1.0"
    names = [item["name"] for item in report["strategies"]]
    assert names == [
        "semantic_only",
        "lexical_only",
        "hybrid",
        "hybrid_rerank",
        "hybrid_multi_query",
    ]
    for strategy in report["strategies"]:
        assert f"recall@{report['top_k']}" in strategy["metrics"]
        assert "ndcg@3" in strategy["metrics"]
        assert "hit_rate@3" in strategy["metrics"]
        assert "map@3" in strategy["metrics"]
        assert strategy["latency_ms"]["average"] >= 0.0
        assert strategy["cases_without_relevance"] == 0
        assert len(strategy["per_case"]) == 6
        assert strategy["metrics"]["recall@3"] >= 0.0
    assert report["strategies"][3]["rerank_requested"] is True
    assert report["strategies"][4]["multi_query_requested"] is True
    assert "ndcg@3" in report["best_by_metric"]
    assert report["run_id"]

    runs = await account.get("/api/v1/evaluation/runs")
    strategies = {run["strategy"] for run in runs.json()["data"]["items"]}
    assert "comparison" in strategies

    quality = await account.get("/api/v1/retrieval/quality")
    assert quality.json()["data"]["evaluation_runs"] >= 1


async def test_compare_rejects_unknown_strategy(account) -> None:
    response = await account.post(
        "/api/v1/evaluation/compare",
        json={"dataset_name": "nexus_demo", "strategies": ["magic"]},
    )
    assert response.status_code == 422
