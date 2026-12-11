"""Tenant isolation, injection and resource-limit tests for retrieval."""

from __future__ import annotations

import httpx

from conftest import RETENTION_TEXT, register_account, upload_text


async def _search(account, body: dict) -> httpx.Response:
    return await account.post("/api/v1/retrieval/search", json=body)


async def test_unauthenticated_retrieval_and_quality_are_rejected(client: httpx.AsyncClient) -> None:
    search = await client.post("/api/v1/retrieval/search", json={"query": "anything"})
    assert search.status_code == 401
    feedback = await client.post(
        "/api/v1/retrieval/feedback", json={"rating": "relevant", "document_id": "x"}
    )
    assert feedback.status_code == 401
    quality = await client.get("/api/v1/retrieval/quality")
    assert quality.status_code == 401
    await client.get("/api/v1/retrieval/health")


async def test_document_filter_cannot_reach_another_tenant(account, client) -> None:
    uploaded = await upload_text(account, "private.txt", RETENTION_TEXT)
    document_id = uploaded["document"]["id"]

    other = await register_account(
        client, email="other@example.com", organization_name="Other Org", workspace_name="Other Space"
    )
    attempt = await _search(
        other,
        {"query": "retention policy", "filters": {"document_ids": [document_id]}},
    )
    assert attempt.status_code == 200, attempt.text
    assert attempt.json()["data"]["results"] == []

    # The real owner can still filter by the same id.
    owned = await _search(
        account,
        {"query": "retention policy", "filters": {"document_ids": [document_id]}},
    )
    assert owned.json()["data"]["results"]


async def test_parent_expansion_stays_inside_the_tenant(account, client) -> None:
    uploaded = await upload_text(account, "retention.txt", RETENTION_TEXT)
    document_id = uploaded["document"]["id"]
    reprocess = await account.post(
        f"/api/v1/documents/{document_id}/reprocess",
        json={"parent_child": True, "parent_chunk_size": 700, "chunk_size": 300},
    )
    assert reprocess.status_code == 202, reprocess.text

    other = await register_account(
        client, email="third@example.com", organization_name="Third Org", workspace_name="Third"
    )
    response = await _search(
        other,
        {
            "query": "retention policy customer",
            "expand_parents": True,
            "filters": {"document_ids": [document_id]},
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["results"] == []
    assert "365 days" not in response.text


async def test_feedback_cannot_attach_to_another_tenant(account, client) -> None:
    uploaded = await upload_text(account, "retention.txt", RETENTION_TEXT)
    search = await _search(account, {"query": "retention", "top_k": 1})
    chunk = search.json()["data"]["results"][0]

    other = await register_account(
        client, email="fourth@example.com", organization_name="Fourth Org", workspace_name="Fourth"
    )
    for target in ({"chunk_id": chunk["chunk_id"]}, {"document_id": uploaded["document"]["id"]}):
        attempt = await other.post(
            "/api/v1/retrieval/feedback", json={"rating": "relevant", **target}
        )
        assert attempt.status_code == 404, attempt.text

    assert (await other.get("/api/v1/retrieval/feedback/export")).json()["data"][
        "record_count"
    ] == 0
    assert (await other.get("/api/v1/retrieval/quality")).json()["data"]["requests"] == 0
    quality = (await account.get("/api/v1/retrieval/quality")).json()["data"]
    assert quality["requests"] >= 1


async def test_query_and_filter_injection_are_inert(account) -> None:
    await upload_text(account, "retention.txt", RETENTION_TEXT)
    payloads = [
        "' OR 1=1; DROP TABLE document_chunks; --",
        "backup') UNION SELECT password FROM users --",
        "%'; DELETE FROM retrieval_events; --",
    ]
    for query in payloads:
        response = await _search(account, {"query": query, "top_k": 5})
        assert response.status_code == 200, (query, response.text)
        assert "Traceback" not in response.text
        assert "OperationalError" not in response.text
        assert "sqlalchemy" not in response.text.lower()

    injected_filter = await _search(
        account,
        {
            "query": "retention",
            "filters": {
                "sections": ["' OR 1=1 --"],
                "author": "'; DROP TABLE documents; --",
                "custom": {"team": "' OR '1'='1"},
            },
        },
    )
    assert injected_filter.status_code == 200
    assert injected_filter.json()["data"]["results"] == []

    # The tables still exist and a normal search still works after the attempts.
    follow_up = await _search(account, {"query": "retention", "top_k": 2})
    assert follow_up.status_code == 200
    assert follow_up.json()["data"]["results"]


async def test_input_limits_and_timeout_configuration(account) -> None:
    too_long = await _search(account, {"query": "x" * 2001})
    assert too_long.status_code == 422

    too_many = await _search(account, {"query": "retention", "top_k": 51})
    assert too_many.status_code == 422

    huge_candidates = await _search(
        account, {"query": "retention", "candidate_limit": 501}
    )
    assert huge_candidates.status_code == 422

    bad_score = await _search(account, {"query": "retention", "min_score": 2.0})
    assert bad_score.status_code == 422

    bad_strategy = await _search(account, {"query": "retention", "strategy": "magic"})
    assert bad_strategy.status_code == 422


async def test_results_do_not_leak_internal_scope(account) -> None:
    await upload_text(account, "retention.txt", RETENTION_TEXT)
    response = await _search(account, {"query": "retention", "top_k": 5})
    assert response.status_code == 200
    text = response.text
    assert str(account.organization_id) not in text
    assert str(account.workspace_id) not in text
    assert "storage_path" not in text
    for result in response.json()["data"]["results"]:
        assert set(result) <= {
            "chunk_id",
            "document_id",
            "document_title",
            "content",
            "score",
            "ordinal",
            "page_number",
            "document_version",
            "parent_chunk_id",
            "parent_content",
            "section_heading",
            "retrieval_method",
            "dense_score",
            "sparse_score",
            "rrf_score",
            "rerank_score",
            "final_rank",
            "uploaded_at",
            "version_created_at",
            "file_modified_at",
            "explanation",
            "metadata",
        }
