"""Versioning, change detection, reprocessing and lifecycle endpoints."""

from __future__ import annotations

import httpx

from conftest import RETENTION_TEXT, upload_text

UPDATED_TEXT = (
    RETENTION_TEXT
    + "\n\nAudit events are kept for 730 days. Backup copies are kept for 30 days."
)


async def _upload_version(account, document_id: str, text: str, name: str):
    return await account.post(
        f"/api/v1/documents/{document_id}/versions",
        files={"file": (name, text.encode("utf-8"), "text/plain")},
    )


async def test_new_version_keeps_history_and_reports_changes(account) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    document = accepted["document"]
    document_id = document["id"]
    first_chunk_ids = {
        chunk["id"]
        for chunk in (
            await account.get(f"/api/v1/documents/{document_id}/chunks")
        ).json()["data"]
    }

    response = await _upload_version(
        account, document_id, UPDATED_TEXT, "retention-policy-v2.txt"
    )
    assert response.status_code == 201, response.text
    version = response.json()["data"]
    assert version["version"] == 2
    assert version["parent_version_id"] is not None
    assert version["is_current"] is True
    assert version["parser_version"]
    assert version["extracted_metadata"]["original"]["filename"] == "retention-policy.txt"
    assert version["change_summary"]["has_changes"] is True

    detail = (await account.get(f"/api/v1/documents/{document_id}")).json()["data"]
    assert detail["document"]["current_version"] == 2
    assert len(detail["versions"]) == 2
    assert [item["version"] for item in detail["versions"]] == [1, 2]
    assert detail["document"]["doc_metadata"]["system"]["parser_version"]

    assert first_chunk_ids, "the first version must have chunks"
    new_chunk_ids = {
        chunk["id"]
        for chunk in (
            await account.get(f"/api/v1/documents/{document_id}/chunks")
        ).json()["data"]
    }
    assert new_chunk_ids != first_chunk_ids

    changes = await account.get(
        f"/api/v1/documents/{document_id}/changes?from_version=1&to_version=2"
    )
    assert changes.status_code == 200
    body = changes.json()["data"]
    assert body["from_version"] == 1 and body["to_version"] == 2
    assert body["has_changes"] is True
    assert body["chunks"]["current"] >= body["chunks"]["previous"]


async def test_restore_version_creates_a_new_version(account) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    document_id = accepted["document"]["id"]
    created = await _upload_version(
        account, document_id, UPDATED_TEXT, "retention-policy-v2.txt"
    )
    assert created.status_code == 201

    restored = await account.post(
        f"/api/v1/documents/{document_id}/versions/1/restore"
    )
    assert restored.status_code == 202, restored.text
    version = restored.json()["data"]
    assert version["version"] == 3
    assert version["restored_from_version_id"] is not None
    assert version["is_current"] is True

    detail = (await account.get(f"/api/v1/documents/{document_id}")).json()["data"]
    assert [item["version"] for item in detail["versions"]] == [1, 2, 3]
    assert only_current(detail["versions"]) == 3


def only_current(versions: list[dict]) -> int:
    current = [version["version"] for version in versions if version["is_current"]]
    assert len(current) == 1
    return current[0]


async def test_failed_version_does_not_replace_the_last_good_version(account) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    document_id = accepted["document"]["id"]
    chunk_count = accepted["document"]["chunk_count"]
    assert chunk_count >= 1

    failed = await _upload_version(account, document_id, "   \n\n   ", "empty.txt")
    assert failed.status_code == 201, failed.text
    failed_version = failed.json()["data"]
    assert failed_version["version"] == 2
    assert failed_version["ingested_at"] is None
    assert failed_version["is_current"] is False

    detail = (await account.get(f"/api/v1/documents/{document_id}")).json()["data"]
    assert detail["document"]["status"] == "extracted"
    assert detail["document"]["current_version"] == 1
    assert detail["document"]["chunk_count"] == chunk_count
    assert only_current(detail["versions"]) == 1


async def test_reprocess_with_new_chunking_settings(account) -> None:
    accepted = await upload_text(account, "retention-policy.txt", UPDATED_TEXT)
    document_id = accepted["document"]["id"]

    response = await account.post(
        f"/api/v1/documents/{document_id}/reprocess",
        json={"strategy": "paragraph", "chunk_size": 400, "chunk_overlap": 0},
    )
    assert response.status_code == 202, response.text
    job = response.json()["data"]["job"]
    assert job["state"] == "succeeded"
    assert job["stats"]["chunking_strategy"] == "paragraph"
    assert job["stats"]["chunk_size"] == 400
    assert job["stats"]["integrity"]["ok"] is True

    chunks = (
        await account.get(f"/api/v1/documents/{document_id}/chunks")
    ).json()["data"]
    assert chunks
    assert all(chunk["chunk_id"] and chunk["checksum"] for chunk in chunks)
    assert all(chunk["block_type"] == "paragraph" for chunk in chunks if not chunk["is_parent"])


async def test_reprocess_parent_child_chunks(account) -> None:
    accepted = await upload_text(account, "retention-policy.txt", UPDATED_TEXT)
    document_id = accepted["document"]["id"]
    response = await account.post(
        f"/api/v1/documents/{document_id}/reprocess",
        json={"parent_child": True, "parent_chunk_size": 700, "chunk_size": 300},
    )
    assert response.status_code == 202, response.text
    chunks = (
        await account.get(f"/api/v1/documents/{document_id}/chunks?limit=200")
    ).json()["data"]
    parents = [chunk for chunk in chunks if chunk["is_parent"]]
    children = [chunk for chunk in chunks if not chunk["is_parent"]]
    assert parents and children
    parent_ids = {parent["id"] for parent in parents}
    assert all(child["parent_chunk_id"] in parent_ids for child in children)


async def test_archive_hides_document_and_restore_brings_it_back(
    client: httpx.AsyncClient, account
) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    document_id = accepted["document"]["id"]

    archived = await account.post(f"/api/v1/documents/{document_id}/archive")
    assert archived.status_code == 200
    assert archived.json()["data"]["status"] == "archived"

    search = await account.post("/api/v1/search", json={"query": "retention policy"})
    assert search.json()["data"]["results"] == []

    restored = await account.post(f"/api/v1/documents/{document_id}/restore")
    assert restored.status_code == 200
    assert restored.json()["data"]["status"] == "extracted"

    search = await account.post("/api/v1/search", json={"query": "retention policy"})
    assert search.json()["data"]["results"]


async def test_reprocess_rejects_unknown_options(account) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    document_id = accepted["document"]["id"]
    response = await account.post(
        f"/api/v1/documents/{document_id}/reprocess", json={"unknown_option": 1}
    )
    assert response.status_code == 422
