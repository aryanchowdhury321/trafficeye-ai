"""Health check endpoint tests."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_check_ok(client: AsyncClient) -> None:
    """GET /api/v1/health reports healthy DB, storage, and workers."""
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert data["database"]["status"] == "ok"
    assert data["storage"]["status"] == "ok"
    assert data["workers"]["status"] == "ok"
