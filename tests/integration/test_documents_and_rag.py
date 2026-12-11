"""End-to-end document → ingestion → retrieval → answer flow."""

from __future__ import annotations

import httpx

from conftest import BACKUP_TEXT, RETENTION_TEXT, upload_text


async def test_upload_index_and_inspect_document(client: httpx.AsyncClient, account) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    assert accepted["duplicate"] is False
    assert accepted["ingestion_job_id"]
    document = accepted["document"]
    assert document["status"] == "extracted", "inline ingestion must finish before the response"
    assert document["chunk_count"] >= 1
    assert document["mime_type"] == "text/plain"

    job = await account.get(f"/api/v1/ingestion/jobs/{accepted['ingestion_job_id']}")
    assert job.status_code == 200
    job_data = job.json()["data"]
    assert job_data["state"] == "succeeded"
    assert job_data["attempts"] == 1
    assert job_data["stats"]["chunks"] == document["chunk_count"]

    detail = await account.get(f"/api/v1/documents/{document['id']}")
    assert detail.status_code == 200
    assert len(detail.json()["data"]["versions"]) == 1

    chunks = await account.get(f"/api/v1/documents/{document['id']}/chunks")
    assert chunks.status_code == 200
    chunk_list = chunks.json()["data"]
    assert chunk_list and "365 days" in chunk_list[0]["content"]

    status = await account.get(f"/api/v1/documents/{document['id']}/index-status")
    assert status.json()["data"]["ready"] is True
    assert status.json()["data"]["embedded_chunks"] == status.json()["data"]["chunk_count"]


async def test_duplicate_upload_is_deduplicated(account) -> None:
    first = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    second = await upload_text(account, "renamed-copy.txt", RETENTION_TEXT)
    assert second["duplicate"] is True
    assert second["ingestion_job_id"] is None
    assert second["document"]["id"] == first["document"]["id"]


async def test_document_listing_search_and_delete(client: httpx.AsyncClient, account) -> None:
    await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    listing = await account.get("/api/v1/documents?page=1&size=10")
    assert listing.status_code == 200
    page = listing.json()["data"]
    assert page["total"] == 1
    document_id = page["items"][0]["id"]

    found = await account.get("/api/v1/documents?search=retention")
    assert found.json()["data"]["total"] == 1
    missing = await account.get("/api/v1/documents?search=nonexistent")
    assert missing.json()["data"]["total"] == 0

    deleted = await account.delete(f"/api/v1/documents/{document_id}")
    assert deleted.status_code == 204
    gone = await account.get(f"/api/v1/documents/{document_id}")
    assert gone.status_code == 404
    after = await account.get("/api/v1/documents")
    assert after.json()["data"]["total"] == 0

    search = await account.post("/api/v1/search", json={"query": "retention policy"})
    assert search.json()["data"]["results"] == []


async def test_hybrid_search_returns_scored_chunks(account) -> None:
    await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    await upload_text(account, "backup-guide.txt", BACKUP_TEXT)

    response = await account.post(
        "/api/v1/search", json={"query": "how often do backups run", "top_k": 3}
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["strategy"] == "hybrid"
    assert data["results"], "hybrid search must return the backup chunk"
    top = data["results"][0]
    assert top["document_title"] == "backup-guide"
    assert top["score"] > 0
    assert data["stats"]["backend"].startswith("sqlite")

    dense = await account.post(
        "/api/v1/search", json={"query": "backups", "strategy": "dense", "top_k": 3}
    )
    assert dense.status_code == 200
    assert dense.json()["data"]["results"]

    filtered = await account.post(
        "/api/v1/search",
        json={"query": "backups", "filters": {"mime_types": ["application/pdf"]}},
    )
    assert filtered.json()["data"]["results"] == []


async def test_grounded_answer_with_citations(account) -> None:
    await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    response = await account.post(
        "/api/v1/chat/query",
        json={"question": "How long are customer documents retained after upload?", "top_k": 3},
    )
    assert response.status_code == 200
    answer = response.json()["data"]
    assert answer["grounded"] is True, answer
    assert answer["insufficient_context"] is False
    assert "365" in answer["answer"]
    assert answer["citations"], "a grounded answer must cite at least one chunk"
    citation = answer["citations"][0]
    assert citation["document_title"] == "retention-policy"
    assert "365" in citation["quote"]
    assert 0.0 < answer["confidence"] <= 0.95
    assert answer["provider"] == "extractive"
    assert answer["context_chunks"] >= 1


async def test_question_outside_the_corpus_is_declined(account) -> None:
    await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    response = await account.post(
        "/api/v1/chat/query", json={"question": "What is the holiday allowance?"}
    )
    assert response.status_code == 200
    answer = response.json()["data"]
    assert answer["grounded"] is False
    assert answer["insufficient_context"] is True
    assert (
        "do not contain enough information" in answer["answer"]
        or "No indexed documents" in answer["answer"]
    )
    assert answer["citations"] == []


async def test_conversation_history_is_persisted(client: httpx.AsyncClient, account) -> None:
    await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    first = await account.post(
        "/api/v1/chat/query", json={"question": "How long are documents retained?"}
    )
    conversation_id = first.json()["data"]["conversation_id"]

    second = await account.post(
        "/api/v1/chat/query",
        json={"question": "And how long are audit events retained?", "conversation_id": conversation_id},
    )
    assert second.json()["data"]["conversation_id"] == conversation_id

    conversations = await account.get("/api/v1/chat/conversations")
    assert conversations.status_code == 200
    assert len(conversations.json()["data"]) == 1

    detail = await account.get(f"/api/v1/chat/conversations/{conversation_id}")
    messages = detail.json()["data"]["messages"]
    assert [message["role"] for message in messages] == ["user", "assistant", "user", "assistant"]
    assert messages[1]["citations"], "citations are stored with the assistant message"


async def test_reindex_is_idempotent(account) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    response = await account.post(f"/api/v1/documents/{accepted['document']['id']}/reindex")
    assert response.status_code == 202
    data = response.json()["data"]["job"]
    assert data["id"] == accepted["ingestion_job_id"]
    assert data["state"] == "succeeded"
