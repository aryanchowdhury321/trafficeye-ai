"""Integration tests for cameras, video upload processing, and EventBus/WebSocket alerts."""

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from httpx import AsyncClient

from app.events.bus import BusEvent
from app.events.ws_manager import get_event_bus
from app.workers import manager as worker_mgr_mod
from app.workers.video_worker import process_uploaded_video_task


async def _login(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert resp.status_code == 200
    return str(resp.json()["access_token"])


@pytest.mark.asyncio
async def test_camera_crud_calibration_rules_and_start_stop(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = await _login(client, "operator@trafficeye.ai", "OperatorPass123!")
    headers = {"Authorization": f"Bearer {token}"}

    # Mock worker process spawning in unit tests
    started: list[uuid.UUID] = []
    monkeypatch.setattr(
        worker_mgr_mod.worker_manager,
        "start_camera",
        lambda cid: started.append(cid) or True,
    )
    monkeypatch.setattr(
        worker_mgr_mod.worker_manager,
        "stop_camera",
        lambda cid: True,
    )

    create_resp = await client.post(
        "/api/v1/cameras",
        headers=headers,
        json={
            "name": "MG Road Signal",
            "location_name": "MG Road & Brigade Rd",
            "latitude": 12.9756,
            "longitude": 77.6066,
            "source_type": "rtsp",
            "source_url": "rtsp://admin:secretpass@192.168.1.50:554/stream1",
            "signal_mode": "timer",
        },
    )
    assert create_resp.status_code == 201
    cam = create_resp.json()
    assert "secretpass" not in cam["source_url_masked"]
    cam_id = cam["id"]

    cal_resp = await client.put(
        f"/api/v1/cameras/{cam_id}/calibration",
        headers=headers,
        json={
            "stop_line": [[100, 400], [900, 400]],
            "red_light_zone": [[100, 400], [900, 400], [900, 650], [100, 650]],
            "lanes": [
                {
                    "name": "North",
                    "polygon": [[100, 100], [500, 100], [500, 650], [100, 650]],
                    "allowed_direction": [0, 1],
                }
            ],
        },
    )
    assert cal_resp.status_code == 200
    assert len(cal_resp.json()["calibration"]["stop_line"]) == 2

    rules_resp = await client.put(
        f"/api/v1/cameras/{cam_id}/rules",
        headers=headers,
        json={
            "enabled_rules": {"red_light": True, "wrong_way": True, "no_helmet": False},
            "rule_thresholds": {"red_light_grace_seconds": 0.8},
        },
    )
    assert rules_resp.status_code == 200
    assert rules_resp.json()["enabled_rules"]["no_helmet"] is False

    start_resp = await client.post(f"/api/v1/cameras/{cam_id}/start", headers=headers)
    assert start_resp.status_code == 200
    assert start_resp.json()["status"] == "online"

    stop_resp = await client.post(f"/api/v1/cameras/{cam_id}/stop", headers=headers)
    assert stop_resp.status_code == 200
    assert stop_resp.json()["status"] == "stopped"


@pytest.mark.asyncio
async def test_video_upload_and_processing_persists_violations_and_emits_events(
    client: AsyncClient,
    test_app: Any,
    tmp_path: Path,
) -> None:
    token = await _login(client, "operator@trafficeye.ai", "OperatorPass123!")
    headers = {"Authorization": f"Bearer {token}"}

    cam_resp = await client.post(
        "/api/v1/cameras",
        headers=headers,
        json={
            "name": "Upload Cam",
            "location_name": "Indiranagar 100ft Rd",
            "source_type": "file",
            "source_url": "sample.mp4",
        },
    )
    assert cam_resp.status_code == 201
    cam_id = cam_resp.json()["id"]

    # Create a tiny valid MP4 on disk to upload
    mp4_path = tmp_path / "sample.mp4"
    writer = cv2.VideoWriter(
        str(mp4_path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (320, 240)
    )
    for _ in range(5):
        writer.write(np.zeros((240, 320, 3), dtype=np.uint8))
    writer.release()

    with open(mp4_path, "rb") as fh:
        up_resp = await client.post(
            "/api/v1/videos/upload",
            headers=headers,
            data={"camera_id": cam_id},
            files={"file": ("sample.mp4", fh, "video/mp4")},
        )
    assert up_resp.status_code == 201
    video_id = uuid.UUID(up_resp.json()["id"])

    # Capture EventBus events emitted during processing
    received_events: list[BusEvent] = []

    async def _capture(ev: BusEvent) -> None:
        received_events.append(ev)

    bus = get_event_bus()
    bus.add_subscriber(_capture)

    class _FakePipeline:
        def __init__(self, cfg: dict[str, Any]) -> None:
            self.cfg = cfg

        def run(
            self,
            source: str,
            *,
            source_type: str = "file",
            save_output: Path | None = None,
            on_frame: Any = None,
            on_violation: Any = None,
        ) -> dict[str, Any]:
            del source, source_type
            if save_output is not None:
                save_output.write_bytes(b"fake-annotated-mp4")
            if on_frame:
                on_frame(
                    np.zeros((240, 320, 3), dtype=np.uint8),
                    {"by_class": {"car": 1}},
                    50.0,
                )
            ev_img = tmp_path / "snap.jpg"
            ev_img.write_bytes(b"fake-jpg")
            # Place inside configured evidence_dir so LocalStorage can read it
            ev_dir = Path(test_app.state.settings.evidence_dir) / "test"
            ev_dir.mkdir(parents=True, exist_ok=True)
            (ev_dir / "snap.jpg").write_bytes(b"fake-jpg")
            import hashlib

            digest = hashlib.sha256(b"fake-jpg").hexdigest()
            if on_violation:
                on_violation(
                    {
                        "violation_id": str(uuid.uuid4()),
                        "violation_code": "RED_LIGHT",
                        "track_id": 1,
                        "vehicle_type": "car",
                        "plate_number": "MH12AB1234",
                        "plate_confidence": 0.91,
                        "confidence": 0.89,
                        "signal_state": "RED",
                        "reason": "Crossed stop line on RED",
                        "detected_at": datetime.now(UTC).isoformat(),
                        "details": {"red_duration_s": 2.1},
                        "evidence_files": [
                            {
                                "type": "annotated_snapshot",
                                "relative_path": "test/snap.jpg",
                                "mime_type": "image/jpeg",
                                "file_size": 8,
                                "sha256": digest,
                            }
                        ],
                    },
                    [],
                )
            return {
                "counts": {"by_class": {"car": 1}, "line_in": 1, "line_out": 0},
                "violations": [1],
            }

    await process_uploaded_video_task(
        video_id,
        test_app.state.session_factory,
        settings=test_app.state.settings,
        pipeline_factory=lambda cfg: _FakePipeline(cfg),
    )
    bus.remove_subscriber(_capture)

    event_types = [e.event_type for e in received_events]
    assert "video.progress" in event_types
    assert "violation.created" in event_types

    # Verify violation persisted in DB and reviewable via REST API
    list_resp = await client.get("/api/v1/violations", headers=headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    viol = list_resp.json()["items"][0]
    assert viol["plate_number"] == "MH12AB1234"
    assert viol["status"] == "pending_review"

    detail_resp = await client.get(f"/api/v1/violations/{viol['id']}", headers=headers)
    assert detail_resp.status_code == 200
    ev_item = detail_resp.json()["evidence"][0]

    # Verify evidence download + SHA-256 integrity
    dl_resp = await client.get(ev_item["url"], headers=headers)
    assert dl_resp.status_code == 200
    assert dl_resp.content == b"fake-jpg"

    ver_resp = await client.get(f"{ev_item['url']}/verify", headers=headers)
    assert ver_resp.status_code == 200
    assert ver_resp.json()["verified"] is True

    # Review violation & check analytics summary
    rev_resp = await client.patch(
        f"/api/v1/violations/{viol['id']}/review",
        headers=headers,
        json={"action": "confirm", "review_notes": "Confirmed clear red-light run"},
    )
    assert rev_resp.status_code == 200
    assert rev_resp.json()["status"] == "confirmed"

    summary_resp = await client.get("/api/v1/analytics/summary", headers=headers)
    assert summary_resp.status_code == 200
    assert summary_resp.json()["total_today"] == 1
    assert summary_resp.json()["vehicles_counted_today"] >= 1
