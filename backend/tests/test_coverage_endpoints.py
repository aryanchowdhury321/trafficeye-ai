"""Additional API and persistence tests for cameras, health, filters, and helpers."""

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from httpx import AsyncClient

from app.workers.persistence import (
    persist_violation_bundle,
    record_camera_heartbeat,
    upsert_traffic_stat_bucket,
)


async def _login(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return str(resp.json()["access_token"])


@pytest.mark.asyncio
async def test_camera_lifecycle_snapshot_health_and_violation_filters(
    client: AsyncClient,
    test_app: Any,
    tmp_path: Path,
) -> None:
    token = await _login(client, "admin@trafficeye.ai", "AdminPassword123!")
    headers = {"Authorization": f"Bearer {token}"}

    # Create a tiny valid MP4 file for camera snapshot test
    vid_file = tmp_path / "cam_feed.mp4"
    writer = cv2.VideoWriter(str(vid_file), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (320, 240))
    for _ in range(3):
        writer.write(np.full((240, 320, 3), 90, dtype=np.uint8))
    writer.release()

    cam_resp = await client.post(
        "/api/v1/cameras",
        headers=headers,
        json={
            "name": "Hebbal Flyover",
            "location_name": "Hebbal, Bengaluru",
            "source_type": "file",
            "source_url": str(vid_file),
        },
    )
    assert cam_resp.status_code == 201
    cam_id = cam_resp.json()["id"]

    # Patch, get, snapshot, signal-state, and health
    patch_resp = await client.patch(
        f"/api/v1/cameras/{cam_id}",
        headers=headers,
        json={"location_name": "Hebbal Junction"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["location_name"] == "Hebbal Junction"

    get_resp = await client.get(f"/api/v1/cameras/{cam_id}", headers=headers)
    assert get_resp.status_code == 200

    snap_resp = await client.get(f"/api/v1/cameras/{cam_id}/snapshot", headers=headers)
    assert snap_resp.status_code == 200
    assert snap_resp.headers["content-type"] == "image/jpeg"

    sig_resp = await client.post(
        f"/api/v1/cameras/{cam_id}/signal-state",
        headers=headers,
        json={"state": "RED"},
    )
    assert sig_resp.status_code == 200

    # Persist violation bundle, traffic stat, and heartbeat directly via persistence helpers
    async with test_app.state.session_factory() as db:
        cam_uuid = uuid.UUID(cam_id)
        await record_camera_heartbeat(
            db,
            camera_id=cam_uuid,
            fps=24.5,
            latency_ms=28.0,
            dropped_frames=0,
            status="online",
        )
        await upsert_traffic_stat_bucket(
            db,
            camera_id=cam_uuid,
            bucket_start=datetime.now(UTC),
            vehicle_counts={"car": 5, "motorcycle": 3},
            direction_counts={"in": 4, "out": 4},
            avg_speed=45.0,
            congestion_level="Low",
        )
        await persist_violation_bundle(
            db,
            camera_id=cam_uuid,
            video_upload_id=None,
            violation_data={
                "violation_id": str(uuid.uuid4()),
                "violation_code": "WRONG_WAY",
                "track_id": 77,
                "vehicle_type": "car",
                "plate_number": "KA05MN4321",
                "plate_confidence": 0.92,
                "confidence": 0.88,
                "signal_state": "GREEN",
                "reason": "Wrong-way trajectory",
                "detected_at": datetime.now(UTC).isoformat(),
                "evidence_files": [],
            },
            settings=test_app.state.settings,
        )

    health_resp = await client.get(f"/api/v1/cameras/{cam_id}/health", headers=headers)
    assert health_resp.status_code == 200
    assert len(health_resp.json()) == 1

    # Filter violations across multiple query parameters
    v_resp = await client.get(
        f"/api/v1/violations?camera_id={cam_id}&violation_code=WRONG_WAY"
        "&plate=KA05&vehicle_type=car&min_confidence=0.5&status=pending_review",
        headers=headers,
    )
    assert v_resp.status_code == 200
    assert v_resp.json()["total"] == 1

    # Delete camera
    del_resp = await client.delete(f"/api/v1/cameras/{cam_id}", headers=headers)
    assert del_resp.status_code == 200
