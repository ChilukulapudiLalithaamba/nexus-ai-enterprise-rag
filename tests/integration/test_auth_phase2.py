import httpx

from conftest import register_account


async def test_logout_all(client: httpx.AsyncClient) -> None:
    acc = await register_account(client)
    # create second session via login
    login = await client.post("/api/v1/auth/login", json={"email": acc.payload["user"]["email"], "password": "NexusTestPass1"})
    second_refresh = login.json()["data"]["refresh_token"]
    # logout all
    r = await client.post("/api/v1/auth/logout-all", headers=acc.headers)
    assert r.status_code == 200
    # both refresh tokens revoked
    r1 = await client.post("/api/v1/auth/refresh", json={"refresh_token": acc.refresh_token})
    r2 = await client.post("/api/v1/auth/refresh", json={"refresh_token": second_refresh})
    assert r1.status_code == 401
    assert r2.status_code == 401


async def test_forgot_and_reset(client: httpx.AsyncClient) -> None:
    await register_account(client, email="reset@nexuslabs.io")
    r = await client.post("/api/v1/auth/forgot-password", json={"email": "reset@nexuslabs.io"})
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["reset_token"] is not None
    token = data["reset_token"]
    # unknown email same status
    r2 = await client.post("/api/v1/auth/forgot-password", json={"email": "nobody@nexuslabs.io"})
    assert r2.status_code == 200

    rr = await client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "BrandNewPass9"})
    assert rr.status_code == 204
    # old password fails
    old = await client.post("/api/v1/auth/login", json={"email": "reset@nexuslabs.io", "password": "NexusTestPass1"})
    assert old.status_code == 401
    new = await client.post("/api/v1/auth/login", json={"email": "reset@nexuslabs.io", "password": "BrandNewPass9"})
    assert new.status_code == 200
    # token single use
    reuse = await client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "AnotherPass1"})
    assert reuse.status_code == 401


async def test_reset_invalid_token(client: httpx.AsyncClient) -> None:
    r = await client.post("/api/v1/auth/reset-password", json={"token": "a" * 40, "new_password": "BrandNewPass9"})
    assert r.status_code == 401
