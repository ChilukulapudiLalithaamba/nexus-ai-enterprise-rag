"""Hybrid retrieval API: strategies, filters, expansion, versions and isolation."""

from __future__ import annotations

import httpx

from conftest import BACKUP_TEXT, RETENTION_TEXT, register_account, upload_text

PRODUCT_TEXT = (
    "Release notes for the gateway. The incident reference is SKU-4471 and the error "
    "code is ERR_CONN_7781. Restart the gateway after applying the patch. The rollback "
    "procedure is documented in runbook RB-12."
)

QUARANTINE_TEXT = (
    RETENTION_TEXT
    + "\n\nQuarantine procedure XQ-99. Files that fail the malware scan are moved to the "
    "quarantine bucket and the security team is paged within five minutes."
)


async def _search(account, payload: dict, path: str = "/api/v1/retrieval/search"):
    return await account.post(path, json=payload)


async def test_semantic_search_returns_cosine_scores(account) -> None:
    await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    response = await _search(
        account, {"query": "how long are customer documents kept", "top_k": 3},
        path="/api/v1/retrieval/semantic",
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["strategy"] == "semantic_only"
    assert data["results"]
    for result in data["results"]:
        assert result["retrieval_method"] == "dense"
        assert result["dense_score"] is not None
        assert result["dense_score"] > 0
        assert result["explanation"]["dense_score"] is not None
        assert "cosine similarity" in result["explanation"]["reason"]
    assert data["timings"]["dense_ms"] >= 0
    assert data["timings"]["total_ms"] >= 0


async def test_lexical_search_matches_identifiers_and_phrases(account) -> None:
    await upload_text(account, "release-notes.txt", PRODUCT_TEXT)
    response = await _search(
        account, {"query": "ERR_CONN_7781", "top_k": 3},
        path="/api/v1/retrieval/lexical",
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["strategy"] == "lexical_only"
    assert data["results"], "an exact identifier must be found by lexical search"
    top = data["results"][0]
    assert "ERR_CONN_7781" in top["content"]
    assert top["sparse_score"] is not None and top["sparse_score"] > 0
    assert top["retrieval_method"] == "lexical_bm25"
    assert "ERR_CONN_7781".lower() in [term.lower() for term in top["explanation"]["matched_terms"]]


async def test_phrase_search_prefers_the_quoted_phrase(account) -> None:
    await upload_text(account, "release-notes.txt", PRODUCT_TEXT)
    response = await _search(
        account,
        {"query": '"rollback procedure"', "top_k": 3},
        path="/api/v1/retrieval/lexical",
    )
    data = response.json()["data"]
    assert data["results"]
    assert data["results"][0]["explanation"]["matched_phrases"] == ["rollback procedure"]


async def test_hybrid_search_fuses_and_reports_scores(account) -> None:
    await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    await upload_text(account, "backup-guide.txt", BACKUP_TEXT)
    response = await _search(
        account, {"query": "how often do backups run", "top_k": 4, "diversify": False}
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["strategy"] == "hybrid"
    assert data["results"]
    assert data["candidate_counts"]["dense"] > 0
    assert data["candidate_counts"]["lexical"] > 0
    top = data["results"][0]
    assert top["rrf_score"] is not None and top["rrf_score"] > 0
    assert top["explanation"]["rrf_score"] is not None
    assert top["final_rank"] == 1
    assert data["stats"]["backend"].startswith("sqlite")
    assert data["queries"] == ["how often do backups run"]
    chunk_ids = [result["chunk_id"] for result in data["results"]]
    assert len(chunk_ids) == len(set(chunk_ids)), "fusion must not duplicate chunks"


async def test_metadata_filters_apply_to_both_strategies(account) -> None:
    retention = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    notes = await upload_text(account, "release-notes.txt", PRODUCT_TEXT)
    retention_id = retention["document"]["id"]
    notes_id = notes["document"]["id"]

    filtered = await _search(
        account,
        {"query": "retention policy", "filters": {"document_ids": [retention_id]}},
    )
    assert filtered.status_code == 200
    results = filtered.json()["data"]["results"]
    assert results
    assert {result["document_id"] for result in results} == {retention_id}

    scoped = await _search(
        account,
        {"query": "release notes", "filters": {"document_ids": [notes_id]}},
    )
    assert scoped.json()["data"]["results"]
    assert {
        result["document_id"] for result in scoped.json()["data"]["results"]
    } == {notes_id}

    pdf_only = await _search(
        account, {"query": "release notes", "filters": {"mime_types": ["application/pdf"]}}
    )
    assert pdf_only.json()["data"]["results"] == []

    current = await _search(
        account, {"query": "retention", "filters": {"uploaded_after": "2000-01-01T00:00:00Z"}}
    )
    assert current.json()["data"]["results"]

    future = await _search(
        account, {"query": "retention", "filters": {"uploaded_after": "2999-01-01T00:00:00Z"}}
    )
    assert future.json()["data"]["results"] == []

    wrong_page = await _search(account, {"query": "retention", "filters": {"page_numbers": [7]}})
    assert wrong_page.json()["data"]["results"] == []


async def test_invalid_filters_and_query_limits_are_rejected(account) -> None:
    for payload in (
        {"query": "ok", "filters": {"page_numbers": [0]}},
        {"query": "ok", "filters": {"uploaded_after": "yesterday"}},
        {"query": "ok", "filters": {"version_policy": "specific"}},
        {"query": "ok", "filters": {"unknown_filter": 1}},
        {"query": "ok", "top_k": 51},
        {"query": "x" * 2001},
        {"query": ""},
    ):
        response = await _search(account, payload)
        assert response.status_code == 422, (payload, response.text)


async def test_parent_child_expansion_attaches_parent_context(account) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    document_id = accepted["document"]["id"]
    reprocess = await account.post(
        f"/api/v1/documents/{document_id}/reprocess",
        json={"parent_child": True, "parent_chunk_size": 700, "chunk_size": 300},
    )
    assert reprocess.status_code == 202, reprocess.text

    response = await _search(
        account,
        {"query": "retention policy customer documents", "top_k": 10, "expand_parents": True},
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["stats"]["parent_expansion"] is True
    expanded = [result for result in data["results"] if result["parent_content"]]
    chunks = (
        await account.get(f"/api/v1/documents/{document_id}/chunks?limit=200")
    ).json()["data"]
    assert expanded, {
        "candidate_counts": data["candidate_counts"],
        "results": [
            (result["ordinal"], result["parent_chunk_id"], result["retrieval_method"])
            for result in data["results"]
        ],
        "chunks": [(chunk["ordinal"], chunk["is_parent"], chunk["parent_chunk_id"]) for chunk in chunks],
    }
    for result in expanded:
        assert result["parent_chunk_id"]
        assert len(result["parent_content"]) <= 4000
        assert result["explanation"]["parent_expanded"] is True


async def test_version_specific_and_historical_retrieval(account) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    document_id = accepted["document"]["id"]
    version_two = await account.post(
        f"/api/v1/documents/{document_id}/versions",
        files={"file": ("retention-v2.txt", QUARANTINE_TEXT.encode(), "text/plain")},
    )
    assert version_two.status_code == 201, version_two.text

    current = await _search(
        account, {"query": "quarantine procedure", "strategy": "lexical_only"}
    )
    assert current.json()["data"]["results"], "the current version must be searchable"

    first_version = await _search(
        account,
        {
            "query": "quarantine procedure",
            "strategy": "lexical_only",
            "filters": {"version_policy": "specific", "document_version": 1},
        },
    )
    assert first_version.json()["data"]["results"] == []

    second_version = await _search(
        account,
        {
            "query": "quarantine procedure",
            "strategy": "lexical_only",
            "filters": {"version_policy": "specific", "document_version": 2},
        },
    )
    assert second_version.json()["data"]["results"]

    historical = await _search(
        account,
        {
            "query": "quarantine",
            "strategy": "lexical_only",
            "filters": {"version_policy": "all"},
        },
    )
    versions = {result["document_version"] for result in historical.json()["data"]["results"]}
    assert versions == {2}


async def test_multi_query_retrieval(account) -> None:
    await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    await upload_text(
        account,
        "backup-guide.txt",
        "Backup and recovery. Backups run every six hours. Restores are tested monthly.",
    )
    response = await _search(
        account,
        {"query": "retention policy and backup schedule", "multi_query": True, "top_k": 5},
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert len(data["queries"]) >= 2
    assert data["results"]
    assert data["stats"]["queries"] == len(data["queries"])


async def test_rerank_request_without_model_still_returns_results(account) -> None:
    await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    response = await _search(
        account, {"query": "retention policy", "rerank": True, "rerank_top_n": 5}
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["results"]
    assert data["reranked"] is False, "the default no-op reranker is not a reranker"


async def test_strategies_and_health(account) -> None:
    strategies = await account.get("/api/v1/retrieval/strategies")
    assert strategies.status_code == 200
    names = [item["name"] for item in strategies.json()["data"]["strategies"]]
    assert names == ["hybrid", "semantic_only", "lexical_only"]
    aliases = strategies.json()["data"]["legacy_aliases"]
    assert aliases == {"dense": "semantic_only", "sparse": "lexical_only"}

    health = await account.get("/api/v1/retrieval/health")
    assert health.status_code == 200
    data = health.json()["data"]
    assert data["ready"] is True
    assert data["database_healthy"] is True
    assert data["backend"].startswith("sqlite")
    assert any("fallback" in note.lower() for note in data["notes"])


async def test_cross_tenant_search_isolation(client: httpx.AsyncClient, account) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    document_id = accepted["document"]["id"]

    other = await register_account(
        client,
        email="searcher@example.com",
        organization_name="Other Org",
        workspace_name="Other Space",
    )
    response = await other.post(
        "/api/v1/retrieval/search", json={"query": "retention policy", "top_k": 10}
    )
    assert response.status_code == 200
    assert response.json()["data"]["results"] == []

    forced = await other.post(
        "/api/v1/retrieval/search",
        json={"query": "retention", "filters": {"document_ids": [document_id]}},
    )
    assert forced.status_code == 200
    assert forced.json()["data"]["results"] == []

    owner = await account.post(
        "/api/v1/retrieval/search",
        json={"query": "retention", "filters": {"document_ids": [document_id]}},
    )
    assert owner.json()["data"]["results"]
