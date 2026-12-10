"""Evaluation run and audit trail tests over the seed corpus."""

from __future__ import annotations

import httpx
import pytest

from conftest import SEED_DOCUMENTS, upload_text


@pytest.fixture
async def seeded(account) -> None:
    for filename, text in SEED_DOCUMENTS.items():
        await upload_text(account, filename, text)


async def test_dataset_listing_and_evaluation_run(account, seeded) -> None:
    datasets = await account.get("/api/v1/evaluation/datasets")
    assert datasets.status_code == 200
    assert "nexus_demo" in datasets.json()["data"]

    response = await account.post(
        "/api/v1/evaluation/runs",
        json={"dataset_name": "nexus_demo", "top_k": 3, "strategy": "hybrid"},
    )
    assert response.status_code == 200, response.text
    report = response.json()["data"]
    run = report["run"]
    assert run["status"] == "completed"
    assert run["case_count"] == 6
    metrics = run["metrics"]
    assert metrics["recall@3"] >= 0.5, metrics
    assert metrics["mrr"] > 0.0
    assert metrics["answer_quality"] == "not_run", "answer quality must be explicit when not run"
    assert len(report["per_case"]) == 6, "the report must include per-case results"
    assert report["per_case"][0]["recall_at_k"] >= 0.0
    assert "mrr" in report["per_case"][0]

    runs = await account.get("/api/v1/evaluation/runs")
    assert runs.status_code == 200
    assert runs.json()["data"]["total"] == 1

    detail = await account.get(f"/api/v1/evaluation/runs/{run['id']}")
    assert detail.status_code == 200
    report_metrics = detail.json()["data"]["metrics"]
    assert report_metrics
    names = {metric["name"] for metric in report_metrics}
    assert {"mrr", "recall@3", "precision@3", "ndcg@3"} <= names


async def test_unknown_dataset_is_404(account, seeded) -> None:
    response = await account.post(
        "/api/v1/evaluation/runs",
        json={"dataset_name": "../../etc/passwd", "top_k": 3},
    )
    assert response.status_code == 422 or response.status_code == 404


async def test_evaluation_requires_workspace_documents(client: httpx.AsyncClient, account) -> None:
    response = await account.post(
        "/api/v1/evaluation/runs", json={"dataset_name": "nexus_demo", "top_k": 3}
    )
    assert response.status_code == 200
    metrics = response.json()["data"]["run"]["metrics"]
    assert metrics["recall@3"] == 0.0, "an empty index must not produce non-zero scores"


async def test_audit_trail_records_security_relevant_actions(account, seeded) -> None:
    response = await account.get("/api/v1/audit/events?size=50")
    assert response.status_code == 200
    actions = {event["action"] for event in response.json()["data"]["items"]}
    assert "auth.register" in actions
    assert "document.uploaded" in actions
    assert "ingestion.completed" in actions

    filtered = await account.get("/api/v1/audit/events?action=auth.register")
    items = filtered.json()["data"]["items"]
    assert items and all(event["action"] == "auth.register" for event in items)
    assert items[0]["actor_email"] == "admin@nexuslabs.io"
    assert "password" not in str(items[0]["detail"]).lower()


async def test_failed_login_is_audited(client: httpx.AsyncClient, account) -> None:
    await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@nexuslabs.io", "password": "WrongPassword1"},
    )
    events = await account.get("/api/v1/audit/events?action=auth.login_failed")
    items = events.json()["data"]["items"]
    assert items, "a failed login must appear in the audit trail"
    assert items[0]["outcome"] == "failure"
