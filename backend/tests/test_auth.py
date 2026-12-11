"""Authentication & token rotation tests."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_login_refresh_me_logout_flow(client: AsyncClient) -> None:
    """Admin can log in, inspect /me, rotate tokens, and log out."""
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@trafficeye.ai", "password": "AdminPassword123!"},
    )
    assert login_resp.status_code == 200
    bundle = login_resp.json()
    assert bundle["access_token"]
    assert bundle["refresh_token"]
    assert bundle["user"]["role"] == "admin"

    me_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {bundle['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "admin@trafficeye.ai"

    refresh_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": bundle["refresh_token"]},
    )
    assert refresh_resp.status_code == 200
    new_bundle = refresh_resp.json()
    assert new_bundle["access_token"] != bundle["access_token"]

    logout_resp = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {new_bundle['access_token']}"},
    )
    assert logout_resp.status_code == 200


@pytest.mark.asyncio
async def test_login_invalid_credentials(client: AsyncClient) -> None:
    """Wrong password returns 401."""
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@trafficeye.ai", "password": "WrongPassword!"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_me_requires_auth(client: AsyncClient) -> None:
    """Unauthenticated /me request returns 401."""
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401
