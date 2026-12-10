"""Registration, login, session rotation and profile tests."""

from __future__ import annotations

import httpx

from conftest import register_account


async def test_registration_creates_org_workspace_and_admin_role(account) -> None:
    me = await account.get("/api/v1/auth/me")
    assert me.status_code == 200
    data = me.json()["data"]
    assert data["user"]["email"] == "admin@nexuslabs.io"
    assert data["organization"]["name"] == "Nexus Labs"
    assert data["workspace"]["name"] == "Knowledge Base"
    assert data["membership"]["role"] == "org_admin"
    assert "document:create" in data["permissions"]


async def test_duplicate_email_is_rejected(client: httpx.AsyncClient, account) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "admin@nexuslabs.io",
            "password": "NexusTestPass1",
            "full_name": "Duplicate",
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


async def test_weak_password_is_rejected_with_problems(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "weak@nexuslabs.io", "password": "weak", "full_name": "Weak User"},
    )
    assert response.status_code == 422
    assert "at least 12 characters" in response.text


async def test_login_and_generic_failure_message(client: httpx.AsyncClient, account) -> None:
    ok = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@nexuslabs.io", "password": "NexusTestPass1"},
    )
    assert ok.status_code == 200
    assert ok.json()["data"]["access_token"]

    wrong = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@nexuslabs.io", "password": "WrongPassword1"},
    )
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "invalid_credentials"

    unknown = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@nexuslabs.io", "password": "WrongPassword1"},
    )
    assert unknown.status_code == 401
    assert unknown.json()["error"]["message"] == wrong.json()["error"]["message"]


async def test_refresh_rotation_and_reuse_detection(client: httpx.AsyncClient, account) -> None:
    first = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": account.refresh_token}
    )
    assert first.status_code == 200
    new_tokens = first.json()["data"]
    assert new_tokens["refresh_token"] != account.refresh_token

    reuse = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": account.refresh_token}
    )
    assert reuse.status_code == 401
    assert reuse.json()["error"]["code"] == "refresh_token_reused"

    # Reuse revokes the whole family.
    after = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]}
    )
    assert after.status_code == 401


async def test_logout_revokes_refresh_token(client: httpx.AsyncClient, account) -> None:
    response = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": account.refresh_token},
        headers=account.headers,
    )
    assert response.status_code == 200
    assert response.json()["data"]["revoked_tokens"] == 1
    blocked = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": account.refresh_token}
    )
    assert blocked.status_code == 401


async def test_change_password_requires_current_password(client: httpx.AsyncClient, account) -> None:
    wrong = await account.post(
        "/api/v1/auth/change-password",
        json={"current_password": "NopeNopeNope1", "new_password": "BrandNewPass1"},
    )
    assert wrong.status_code == 401

    changed = await account.post(
        "/api/v1/auth/change-password",
        json={"current_password": "NexusTestPass1", "new_password": "BrandNewPass1"},
    )
    assert changed.status_code == 204

    old = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@nexuslabs.io", "password": "NexusTestPass1"},
    )
    assert old.status_code == 401
    new = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@nexuslabs.io", "password": "BrandNewPass1"},
    )
    assert new.status_code == 200


async def test_team_listing_and_invite_permissions(client: httpx.AsyncClient, account) -> None:
    created = await account.post(
        "/api/v1/team/members",
        json={
            "email": "viewer@nexuslabs.io",
            "full_name": "Read Only",
            "role": "viewer",
            "password": "BlueFalcon8842",
        },
    )
    assert created.status_code == 201, created.text

    members = await account.get("/api/v1/team/members")
    assert members.status_code == 200
    emails = {member["user"]["email"] for member in members.json()["data"]}
    assert emails == {"admin@nexuslabs.io", "viewer@nexuslabs.io"}

    viewer_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@nexuslabs.io", "password": "BlueFalcon8842"},
    )
    viewer_headers = {"Authorization": f"Bearer {viewer_login.json()['data']['access_token']}"}
    denied = await client.post(
        "/api/v1/team/members",
        headers=viewer_headers,
        json={"email": "xavier@nexuslabs.io", "full_name": "Xavier", "role": "member"},
    )
    assert denied.status_code == 403


async def test_second_organization_is_isolated(client: httpx.AsyncClient, account) -> None:
    other = await register_account(
        client,
        email="other@partnercorp.io",
        organization_name="Partner Org",
        workspace_name="Partner Space",
        full_name="Partner Admin",
    )
    mine = await account.get("/api/v1/team/members")
    theirs = await other.get("/api/v1/team/members")
    assert mine.json()["data"][0]["membership"]["organization_id"] != (
        theirs.json()["data"][0]["membership"]["organization_id"]
    )
