"""Standalone demonstration seeder for TrafficEye AI presentations.

Clearly separated from production code: populates sample cameras, vehicles,
violations with synthetic evidence snapshots, traffic_stats, and health logs.
"""

# ruff: noqa: E402

import asyncio
import hashlib
import random
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.security import encrypt_secret, hash_password  # noqa: E402
from app.db.seed import seed_defaults  # noqa: E402
from app.db.session import AsyncSessionLocal  # noqa: E402
from app.models.camera import (
    Camera,
    CameraSourceType,
    CameraStatus,
    SignalMode,
)  # noqa: E402
from app.models.evidence import Evidence, EvidenceType  # noqa: E402
from app.models.stats import CameraHealthLog, TrafficStat  # noqa: E402
from app.models.user import User, UserRole  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402
from app.models.violation import Violation, ViolationStatus  # noqa: E402
from app.storage.factory import get_storage_backend  # noqa: E402


def _make_demo_snapshot(plate: str, code: str) -> bytes:
    img = np.full((360, 640, 3), 24, dtype=np.uint8)
    cv2.rectangle(img, (180, 110), (460, 290), (0, 0, 220), 3)
    cv2.rectangle(img, (0, 0), (640, 40), (127, 29, 29), -1)
    cv2.putText(
        img,
        f"DEMO | {code} | PLATE: {plate}",
        (16, 26),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (255, 255, 255),
        2,
    )
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    return buf.tobytes() if ok else b""


async def seed_demo_data() -> None:
    """Populate realistic Indian traffic demo records idempotently."""
    settings = get_settings()
    storage = get_storage_backend(settings)

    async with AsyncSessionLocal() as db:
        await seed_defaults(db, settings=settings)

        # Ensure demo operator and viewer accounts exist
        for email, name, role, pwd in [
            (
                "operator@trafficeye.ai",
                "Control Room Operator",
                UserRole.OPERATOR,
                "Operator@123",
            ),
            (
                "viewer@trafficeye.ai",
                "Traffic Analyst Viewer",
                UserRole.VIEWER,
                "Viewer@123",
            ),
        ]:
            existing_u = (
                await db.execute(select(User).where(User.email == email))
            ).scalar_one_or_none()
            if existing_u is None:
                db.add(
                    User(
                        full_name=name,
                        email=email,
                        password_hash=hash_password(pwd),
                        role=role,
                        is_active=True,
                    )
                )

        cam_specs = [
            (
                "MG Road Junction",
                "MG Road & Brigade Rd, Bengaluru",
                12.9756,
                77.6066,
                CameraStatus.ONLINE,
            ),
            (
                "Silk Board Flyover",
                "Outer Ring Rd, Bengaluru",
                12.9177,
                77.6238,
                CameraStatus.ONLINE,
            ),
            (
                "Bandra Worli Entry",
                "Worli Sea Face, Mumbai",
                19.0176,
                72.8162,
                CameraStatus.STOPPED,
            ),
        ]
        cams: list[Camera] = []
        for cname, loc, lat, lon, st in cam_specs:
            existing_c = (
                await db.execute(select(Camera).where(Camera.name == cname))
            ).scalar_one_or_none()
            if existing_c is None:
                c = Camera(
                    name=cname,
                    location_name=loc,
                    latitude=lat,
                    longitude=lon,
                    source_type=CameraSourceType.RTSP,
                    source_url=encrypt_secret(
                        "rtsp://demo:demo@127.0.0.1:554/stream", settings=settings
                    ),
                    status=st,
                    signal_mode=SignalMode.AUTO_DETECT,
                    calibration={
                        "stop_line": [[150, 440], [1100, 440]],
                        "red_light_zone": [
                            [150, 440],
                            [1100, 440],
                            [1100, 680],
                            [150, 680],
                        ],
                    },
                    enabled_rules={
                        "red_light": True,
                        "wrong_way": True,
                        "no_helmet": True,
                    },
                )
                db.add(c)
                await db.flush()
                cams.append(c)
            else:
                cams.append(existing_c)

        plates = [
            ("MH12AB1234", "car"),
            ("KA01MJ4321", "motorcycle"),
            ("DL3CAF0001", "car"),
            ("22BH1234AA", "car"),
            ("KA05EQ9012", "motorcycle"),
        ]
        vehicles: list[Vehicle] = []
        for plate_str, vtype in plates:
            veh = (
                await db.execute(
                    select(Vehicle).where(Vehicle.plate_number == plate_str)
                )
            ).scalar_one_or_none()
            if veh is None:
                veh = Vehicle(
                    plate_number=plate_str,
                    plate_confidence=0.91,
                    vehicle_type=vtype,
                    total_violations=0,
                )
                db.add(veh)
                await db.flush()
            vehicles.append(veh)

        now = datetime.now(UTC)
        codes = [("RED_LIGHT", 1000.0), ("WRONG_WAY", 1500.0), ("NO_HELMET", 500.0)]
        statuses = [
            ViolationStatus.PENDING_REVIEW,
            ViolationStatus.CONFIRMED,
            ViolationStatus.REJECTED,
        ]

        existing_v_count = len((await db.execute(select(Violation.id).limit(1))).all())
        if existing_v_count == 0:
            rng = random.Random(42)
            for idx in range(18):
                cam = cams[idx % len(cams)]
                veh = vehicles[idx % len(vehicles)]
                code, fine = codes[idx % len(codes)]
                if veh.vehicle_type != "motorcycle" and code == "NO_HELMET":
                    code, fine = "RED_LIGHT", 1000.0
                det_at = now - timedelta(hours=idx * 6)
                vid = uuid.uuid4()
                viol = Violation(
                    id=vid,
                    violation_code=code,
                    camera_id=cam.id,
                    vehicle_id=veh.id,
                    track_id=100 + idx,
                    plate_number=veh.plate_number,
                    plate_confidence=0.89,
                    vehicle_type=veh.vehicle_type,
                    detected_at=det_at,
                    confidence=round(0.78 + rng.random() * 0.2, 3),
                    signal_state_at_event="RED" if code == "RED_LIGHT" else "GREEN",
                    details={"reason": f"Demo {code} violation at {cam.name}"},
                    status=statuses[idx % len(statuses)],
                    fine_amount=fine,
                    is_manual_review_required=False,
                )
                db.add(viol)
                veh.total_violations += 1

                snap_bytes = _make_demo_snapshot(veh.plate_number or "UNREADABLE", code)
                rel = f"{cam.id}/{det_at:%Y/%m/%d}/{vid}/annotated_snapshot.jpg"
                storage.save_bytes(rel, snap_bytes, "image/jpeg")
                db.add(
                    Evidence(
                        violation_id=vid,
                        type=EvidenceType.ANNOTATED_SNAPSHOT,
                        storage_path=rel,
                        mime_type="image/jpeg",
                        file_size=len(snap_bytes),
                        sha256=hashlib.sha256(snap_bytes).hexdigest(),
                    )
                )

            for h in range(12):
                bucket = (now - timedelta(hours=h)).replace(
                    minute=0, second=0, microsecond=0
                )
                for cam in cams[:2]:
                    db.add(
                        TrafficStat(
                            camera_id=cam.id,
                            bucket_start=bucket,
                            vehicle_counts={
                                "car": 14 + h,
                                "motorcycle": 18 + h,
                                "bus": 3,
                            },
                            direction_counts={"in": 20 + h, "out": 15 + h},
                            avg_speed=42.5,
                            congestion_level="Medium" if h % 2 == 0 else "Low",
                        )
                    )
                    db.add(
                        CameraHealthLog(
                            camera_id=cam.id,
                            timestamp=bucket,
                            fps=24.2,
                            latency_ms=34.5,
                            dropped_frames=0,
                            status="online",
                        )
                    )

        await db.commit()
        print("Demo data seeded successfully.")


if __name__ == "__main__":
    asyncio.run(seed_demo_data())
