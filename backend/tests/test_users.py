"""User CRUD and RBAC enforcement tests."""

import pytest
from httpx import AsyncClient


async def _login(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert resp.status_code == 200
    return str(resp.json()["access_token"])


@pytest.mark.asyncio
async def test_admin_can_crud_users(client: AsyncClient) -> None:
    """Admin can list, create, update, and delete users."""
    admin_token = await _login(client, "admin@trafficeye.ai", "AdminPassword123!")
    headers = {"Authorization": f"Bearer {admin_token}"}

    list_resp = await client.get("/api/v1/users", headers=headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 3

    create_resp = await client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "full_name": "New Operator",
            "email": "new.op@trafficeye.ai",
            "password": "StrongPassword1!",
            "role": "operator",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["role"] == "operator"

    patch_resp = await client.patch(
        f"/api/v1/users/{created['id']}",
        headers=headers,
        json={"role": "viewer", "is_active": False},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["role"] == "viewer"
    assert patch_resp.json()["is_active"] is False

    del_resp = await client.delete(f"/api/v1/users/{created['id']}", headers=headers)
    assert del_resp.status_code == 200


@pytest.mark.asyncio
async def test_non_admin_forbidden_from_user_management(client: AsyncClient) -> None:
    """Operator and viewer roles cannot access admin user endpoints."""
    op_token = await _login(client, "operator@trafficeye.ai", "OperatorPass123!")
    viewer_token = await _login(client, "viewer@trafficeye.ai", "ViewerPass123!")

    for token in (op_token, viewer_token):
        resp = await client.get(
            "/api/v1/users", headers={"Authorization": f"Bearer {token}"}
        )
        assert resp.status_code == 403
