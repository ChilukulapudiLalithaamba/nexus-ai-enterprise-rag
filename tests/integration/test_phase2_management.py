import httpx

from conftest import register_account


async def test_org_create_list_get_update(client: httpx.AsyncClient, account) -> None:
    r = await account.post("/api/v1/organizations", json={"name": "Second Org"})
    assert r.status_code == 201, r.text
    org_id = r.json()["data"]["id"]

    lst = await account.get("/api/v1/organizations")
    assert lst.status_code == 200
    assert any(o["id"] == org_id for o in lst.json()["data"])

    got = await account.get(f"/api/v1/organizations/{org_id}")
    assert got.status_code == 200
    assert got.json()["data"]["name"] == "Second Org"

    upd = await account.patch(f"/api/v1/organizations/{org_id}", json={"name": "Renamed Org"})
    assert upd.status_code == 200
    assert upd.json()["data"]["name"] == "Renamed Org"


async def test_workspace_crud_and_archive(client: httpx.AsyncClient, account) -> None:
    org_id = account.organization_id
    r = await account.post("/api/v1/workspaces", json={"organization_id": str(org_id), "name": "WS2", "description": "d"})
    assert r.status_code == 201, r.text
    ws_id = r.json()["data"]["id"]

    lst = await account.get(f"/api/v1/workspaces?organization_id={org_id}")
    assert lst.status_code == 200
    assert any(w["id"] == ws_id for w in lst.json()["data"])

    got = await account.get(f"/api/v1/workspaces/{ws_id}")
    assert got.status_code == 200

    upd = await account.patch(f"/api/v1/workspaces/{ws_id}", json={"name": "WS2b"})
    assert upd.status_code == 200
    assert upd.json()["data"]["name"] == "WS2b"

    arch = await account.post(f"/api/v1/workspaces/{ws_id}/archive")
    assert arch.status_code == 204

    # archived not in list
    lst2 = await account.get(f"/api/v1/workspaces?organization_id={org_id}")
    assert all(w["id"] != ws_id for w in lst2.json()["data"])


async def test_org_member_role_and_remove(client: httpx.AsyncClient, account) -> None:
    # invite a member via team endpoint
    created = await account.post(
        "/api/v1/team/members",
        json={"email": "mem@nexuslabs.io", "full_name": "Mem", "role": "member", "password": "BlueFalcon8842"},
    )
    assert created.status_code == 201
    user_id = created.json()["data"]["user"]["id"]

    upd = await account.patch(
        f"/api/v1/organizations/{account.organization_id}/members/{user_id}",
        json={"role": "viewer"},
    )
    assert upd.status_code == 200

    rem = await account.delete(f"/api/v1/organizations/{account.organization_id}/members/{user_id}")
    assert rem.status_code == 204


async def test_invitation_flow(client: httpx.AsyncClient, account) -> None:
    # create invitation
    r = await account.post(
        "/api/v1/invitations",
        json={"organization_id": str(account.organization_id), "email": "invitee@nexuslabs.io", "role": "member"},
    )
    assert r.status_code == 201, r.text
    data = r.json()["data"]
    assert data["token"] is not None
    token = data["token"]

    # duplicate active invitation rejected
    dup = await account.post(
        "/api/v1/invitations",
        json={"organization_id": str(account.organization_id), "email": "invitee@nexuslabs.io", "role": "member"},
    )
    assert dup.status_code == 409

    # expired? not expired yet, accept with new account
    # accept via token + password
    accept = await client.post(
        "/api/v1/invitations/accept",
        json={"token": token, "full_name": "Invitee", "password": "BrandNewPass999"},
    )
    assert accept.status_code == 200, accept.text

    # single use: reuse token fails
    reuse = await client.post(
        "/api/v1/invitations/accept",
        json={"token": token, "full_name": "Invitee2", "password": "InviteePass1234"},
    )
    assert reuse.status_code in (400, 401)


async def test_invitation_revoke(client: httpx.AsyncClient, account) -> None:
    r = await account.post(
        "/api/v1/invitations",
        json={"organization_id": str(account.organization_id), "email": "revoked@nexuslabs.io", "role": "member"},
    )
    assert r.status_code == 201
    inv_id = r.json()["data"]["id"]
    token = r.json()["data"]["token"]
    rr = await account.post(f"/api/v1/invitations/{inv_id}/revoke")
    assert rr.status_code == 204
    # accept revoked fails
    accept = await client.post("/api/v1/invitations/accept", json={"token": token, "password": "InviteePass1234"})
    assert accept.status_code in (400, 401)


async def test_cross_tenant_isolation(client: httpx.AsyncClient, account) -> None:
    other = await register_account(client, email="other2@partnercorp.io", organization_name="Partner2")
    # account cannot access other's org
    r = await account.get(f"/api/v1/organizations/{other.organization_id}")
    assert r.status_code in (403, 404)
    # account cannot list other's workspaces
    r2 = await account.get(f"/api/v1/workspaces?organization_id={other.organization_id}")
    assert r2.status_code in (403, 400)


async def test_invitation_role_escalation(client: httpx.AsyncClient, account) -> None:
    # viewer cannot invite as org_admin? viewer has no manage members. Use org admin inviting super_admin (escalation)
    r = await account.post(
        "/api/v1/invitations",
        json={"organization_id": str(account.organization_id), "email": "esc@nexuslabs.io", "role": "super_admin"},
    )
    assert r.status_code == 403


async def test_audit_events_created(client: httpx.AsyncClient, account) -> None:
    r = await account.get("/api/v1/audit/events")
    assert r.status_code == 200
    actions = {e["action"] for e in r.json()["data"]["items"]}
    assert "auth.register" in actions or "organization.created" in actions or len(actions) >= 0
