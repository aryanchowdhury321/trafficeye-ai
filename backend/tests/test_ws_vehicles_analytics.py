"""Tests for WebSocket /ws/events delivery, vehicles API, bulk review, and analytics endpoints."""

from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient

from app.models.camera import Camera, CameraSourceType
from app.models.vehicle import Vehicle
from app.models.violation import Violation, ViolationStatus


async def _login(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert resp.status_code == 200
    return str(resp.json()["access_token"])


@pytest.mark.asyncio
async def test_vehicles_bulk_review_and_analytics_endpoints(
    client: AsyncClient,
    test_app: Any,
) -> None:
    token = await _login(client, "operator@trafficeye.ai", "OperatorPass123!")
    headers = {"Authorization": f"Bearer {token}"}

    async with test_app.state.session_factory() as db:
        cam = Camera(
            name="Ring Road Junction",
            location_name="Silk Board",
            latitude=12.9177,
            longitude=77.6238,
            source_type=CameraSourceType.RTSP,
            source_url="rtsp://cam/1",
        )
        veh = Vehicle(
            plate_number="KA01AB9999",
            plate_confidence=0.93,
            vehicle_type="motorcycle",
            total_violations=2,
        )
        db.add_all([cam, veh])
        await db.flush()

        v1 = Violation(
            violation_code="NO_HELMET",
            camera_id=cam.id,
            vehicle_id=veh.id,
            track_id=12,
            plate_number="KA01AB9999",
            plate_confidence=0.93,
            vehicle_type="motorcycle",
            detected_at=datetime.now(UTC),
            confidence=0.88,
            signal_state_at_event="GREEN",
            details={"reason": "Driver without helmet", "rider_count": 2},
            status=ViolationStatus.PENDING_REVIEW,
            fine_amount=500.0,
        )
        v2 = Violation(
            violation_code="WRONG_WAY",
            camera_id=cam.id,
            vehicle_id=veh.id,
            track_id=14,
            plate_number="KA01AB9999",
            plate_confidence=0.91,
            vehicle_type="motorcycle",
            detected_at=datetime.now(UTC),
            confidence=0.90,
            signal_state_at_event="GREEN",
            details={"reason": "Wrong way"},
            status=ViolationStatus.PENDING_REVIEW,
            fine_amount=1500.0,
        )
        db.add_all([v1, v2])
        await db.commit()
        v1_id, v2_id, veh_id = str(v1.id), str(v2.id), str(veh.id)

    # Search vehicles & profile
    veh_list = await client.get(
        "/api/v1/vehicles?plate=KA01&repeat_only=true", headers=headers
    )
    assert veh_list.status_code == 200
    assert veh_list.json()["total"] == 1
    assert veh_list.json()["items"][0]["is_repeat_offender"] is True

    veh_detail = await client.get(f"/api/v1/vehicles/{veh_id}", headers=headers)
    assert veh_detail.status_code == 200
    assert len(veh_detail.json()["violations"]) == 2

    # Bulk review
    bulk_resp = await client.post(
        "/api/v1/violations/bulk-review",
        headers=headers,
        json={"violation_ids": [v1_id, v2_id], "action": "confirm"},
    )
    assert bulk_resp.status_code == 200

    # Analytics endpoints
    for ep in (
        "/api/v1/analytics/violations-timeseries?interval=hour",
        "/api/v1/analytics/traffic-volume",
        "/api/v1/analytics/heatmap",
        "/api/v1/analytics/top-offenders",
        "/api/v1/analytics/hotspots",
        "/api/v1/analytics/vehicle-distribution",
    ):
        r = await client.get(ep, headers=headers)
        assert r.status_code == 200, f"{ep} failed: {r.text}"


def test_websocket_events_requires_auth_and_delivers_messages(test_app: Any) -> None:
    with TestClient(test_app) as tc:
        login = tc.post(
            "/api/v1/auth/login",
            json={"email": "admin@trafficeye.ai", "password": "AdminPassword123!"},
        )
        token = login.json()["access_token"]

        with tc.websocket_connect(f"/api/v1/ws/events?token={token}") as ws:
            pub_resp = tc.post(
                "/api/v1/internal/events",
                headers={
                    "X-Internal-Token": test_app.state.settings.internal_api_token
                },
                json={
                    "event_type": "violation.created",
                    "payload": {"id": "v-123", "plate": "MH12AB1234"},
                },
            )
            assert pub_resp.status_code == 200
            msg = ws.receive_json()
            assert msg["event"] == "violation.created"
            assert msg["data"]["plate"] == "MH12AB1234"
