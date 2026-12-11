"""Tests for reports (PDF/CSV/XLSX), e-Challan PDF, admin settings, audit log, and retention."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from app.models.camera import Camera, CameraSourceType
from app.models.evidence import Evidence, EvidenceType
from app.models.violation import Violation, ViolationStatus
from app.services.report_service import generate_report_job_task
from app.services.retention_service import run_retention_cleanup
from app.storage.factory import get_storage_backend


async def _login(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert resp.status_code == 200
    return str(resp.json()["access_token"])


@pytest.mark.asyncio
async def test_reports_challan_settings_audit_and_retention(
    client: AsyncClient,
    test_app: Any,
) -> None:
    admin_token = await _login(client, "admin@trafficeye.ai", "AdminPassword123!")
    headers = {"Authorization": f"Bearer {admin_token}"}
    storage = get_storage_backend(test_app.state.settings)

    # Seed one old rejected violation (should be purged) and one old confirmed violation (must stay)
    async with test_app.state.session_factory() as db:
        cam = Camera(
            name="Report Junction",
            location_name="MG Road",
            source_type=CameraSourceType.FILE,
            source_url="demo.mp4",
        )
        db.add(cam)
        await db.flush()

        snap_rel_old = "ret/old.jpg"
        snap_rel_keep = "ret/keep.jpg"
        storage.save_bytes(snap_rel_old, b"old-bytes", "image/jpeg")
        storage.save_bytes(snap_rel_keep, b"keep-bytes", "image/jpeg")

        old_ts = datetime.now(UTC) - timedelta(days=120)
        v_old = Violation(
            violation_code="RED_LIGHT",
            camera_id=cam.id,
            track_id=1,
            plate_number="MH12AA1111",
            vehicle_type="car",
            detected_at=old_ts,
            confidence=0.9,
            status=ViolationStatus.REJECTED,
            fine_amount=1000.0,
        )
        v_keep = Violation(
            violation_code="NO_HELMET",
            camera_id=cam.id,
            track_id=2,
            plate_number="MH12BB2222",
            vehicle_type="motorcycle",
            detected_at=old_ts,
            confidence=0.92,
            status=ViolationStatus.CONFIRMED,
            fine_amount=500.0,
        )
        db.add_all([v_old, v_keep])
        await db.flush()
        db.add(
            Evidence(
                violation_id=v_old.id,
                type=EvidenceType.ANNOTATED_SNAPSHOT,
                storage_path=snap_rel_old,
                mime_type="image/jpeg",
                file_size=9,
                sha256="a" * 64,
            )
        )
        db.add(
            Evidence(
                violation_id=v_keep.id,
                type=EvidenceType.ANNOTATED_SNAPSHOT,
                storage_path=snap_rel_keep,
                mime_type="image/jpeg",
                file_size=10,
                sha256="b" * 64,
            )
        )
        await db.commit()
        v_keep_id = str(v_keep.id)

    # 1. Generate & download CSV, XLSX, and PDF reports
    import uuid

    for fmt in ("csv", "xlsx", "pdf"):
        gen_resp = await client.post(
            "/api/v1/reports/generate",
            headers=headers,
            json={"report_type": "custom", "format": fmt},
        )
        assert gen_resp.status_code == 202
        rep_id = uuid.UUID(gen_resp.json()["id"])
        await generate_report_job_task(
            rep_id, test_app.state.session_factory, settings=test_app.state.settings
        )
        dl_resp = await client.get(
            f"/api/v1/reports/{rep_id}/download", headers=headers
        )
        assert dl_resp.status_code == 200
        assert len(dl_resp.content) > 20

    # 2. Download single-violation e-Challan Draft PDF
    ch_resp = await client.get(
        f"/api/v1/violations/{v_keep_id}/challan", headers=headers
    )
    assert ch_resp.status_code == 200
    assert ch_resp.headers["content-type"] == "application/pdf"
    assert ch_resp.content[:4] == b"%PDF"

    # 3. Admin settings GET & PUT
    st_get = await client.get("/api/v1/settings", headers=headers)
    assert st_get.status_code == 200
    st_put = await client.put(
        "/api/v1/settings",
        headers=headers,
        json={
            "settings": {"general": {"retention_days": 60}},
            "violation_fines": {"RED_LIGHT": 1500.0},
        },
    )
    assert st_put.status_code == 200
    rl = next(v for v in st_put.json()["violation_types"] if v["code"] == "RED_LIGHT")
    assert rl["default_fine"] == 1500.0

    # 4. Audit logs recorded actions
    aud_resp = await client.get("/api/v1/audit-logs", headers=headers)
    assert aud_resp.status_code == 200
    assert aud_resp.json()["total"] >= 3

    # 5. Retention cleanup removes unconfirmed/rejected old evidence, preserves confirmed
    async with test_app.state.session_factory() as db:
        res = await run_retention_cleanup(
            db, retention_days=90, settings=test_app.state.settings
        )
        assert res["deleted_violations"] == 1
        assert res["deleted_files"] == 1
    assert storage.exists("ret/old.jpg") is False
    assert storage.exists("ret/keep.jpg") is True
