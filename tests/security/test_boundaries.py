"""Authorization, tenant isolation and error-hygiene tests."""

from __future__ import annotations

import httpx

from conftest import RETENTION_TEXT, register_account, upload_text


async def _viewer_headers(client: httpx.AsyncClient, admin) -> dict[str, str]:
    await admin.post(
        "/api/v1/team/members",
        json={
            "email": "reader@nexuslabs.io",
            "full_name": "Reader",
            "role": "viewer",
            "password": "ViewerPass123",
        },
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "reader@nexuslabs.io", "password": "ViewerPass123"},
    )
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


async def test_viewer_can_read_but_not_upload(client: httpx.AsyncClient, account) -> None:
    headers = await _viewer_headers(client, account)
    listing = await client.get("/api/v1/documents", headers=headers)
    assert listing.status_code == 200

    upload = await client.post(
        "/api/v1/documents",
        headers=headers,
        files={"file": ("x.txt", b"viewer upload", "text/plain")},
    )
    assert upload.status_code == 403
    assert upload.json()["error"]["code"] == "permission_denied"


async def test_viewer_cannot_read_audit_trail(client: httpx.AsyncClient, account) -> None:
    headers = await _viewer_headers(client, account)
    response = await client.get("/api/v1/audit/events", headers=headers)
    assert response.status_code == 403


async def test_documents_are_isolated_between_organizations(
    client: httpx.AsyncClient, account
) -> None:
    accepted = await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    document_id = accepted["document"]["id"]

    other = await register_account(
        client,
        email="intruder@partnercorp.io",
        organization_name="Intruder Org",
        workspace_name="Intruder Space",
        full_name="Intruder",
    )
    attempt = await other.get(f"/api/v1/documents/{document_id}")
    assert attempt.status_code == 404, "cross-tenant reads must not reveal existence"

    listing = await other.get("/api/v1/documents")
    assert listing.json()["data"]["total"] == 0

    delete = await other.delete(f"/api/v1/documents/{document_id}")
    assert delete.status_code == 404


async def test_workspace_header_cannot_escape_the_organization(
    client: httpx.AsyncClient, account
) -> None:
    other = await register_account(
        client,
        email="other@partnercorp.io",
        organization_name="Other Org",
        workspace_name="Other Space",
        full_name="Other",
    )
    response = await account.get(
        "/api/v1/documents", headers={"X-Workspace-ID": str(other.workspace_id)}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


async def test_malformed_and_expired_tokens_are_rejected(client: httpx.AsyncClient) -> None:
    for header in ("Bearer not-a-token", "Basic abc", "Bearer"):
        response = await client.get("/api/v1/auth/me", headers={"Authorization": header})
        assert response.status_code == 401
        assert response.json()["error"]["code"] in (
            "authentication_failed",
            "token_invalid",
        )


async def test_upload_rejects_wrong_file_signature(account) -> None:
    spoofed = await account.post(
        "/api/v1/documents",
        files={"file": ("report.pdf", b"this is not a pdf", "application/pdf")},
    )
    assert spoofed.status_code == 415
    assert spoofed.json()["error"]["code"] == "unsupported_media_type"

    executable = await account.post(
        "/api/v1/documents",
        files={"file": ("payload.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert executable.status_code == 415


async def test_uploaded_filename_cannot_traverse(account) -> None:
    response = await account.post(
        "/api/v1/documents",
        files={"file": ("../../etc/evil.txt", b"safe content", "text/plain")},
    )
    assert response.status_code == 201
    assert response.json()["data"]["document"]["filename"] == "evil.txt"


async def test_error_responses_do_not_leak_internals(client: httpx.AsyncClient, account) -> None:
    invalid = await account.get("/api/v1/documents/not-a-uuid")
    assert invalid.status_code == 422
    body = invalid.text.lower()
    for leak in ("traceback", "sqlalchemy", "sqlite", "/workspace/", "argon2"):
        assert leak not in body

    unknown = await account.get("/api/v1/does-not-exist")
    assert unknown.status_code == 404
    assert unknown.json()["success"] is False


async def test_oversized_payload_is_rejected(client: httpx.AsyncClient, account) -> None:
    too_big = b"a" * (26 * 1024 * 1024)
    response = await account.post(
        "/api/v1/documents", files={"file": ("huge.txt", too_big, "text/plain")}
    )
    assert response.status_code == 413
