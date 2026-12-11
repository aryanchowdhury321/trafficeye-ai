"""Database persistence helpers for AI worker violations, vehicles, evidence, stats, and health."""

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.models.camera import Camera, CameraStatus
from app.models.evidence import Evidence, EvidenceType
from app.models.stats import CameraHealthLog, TrafficStat
from app.models.vehicle import Vehicle
from app.models.violation import Violation, ViolationStatus, ViolationType
from app.storage.factory import get_storage_backend


async def persist_violation_bundle(
    db: AsyncSession,
    *,
    camera_id: uuid.UUID,
    video_upload_id: uuid.UUID | None,
    violation_data: dict[str, Any],
    settings: Settings | None = None,
) -> Violation:
    """Persist a violation, upsert vehicle profile, and record hashed evidence artifacts."""
    cfg = settings or get_settings()
    storage = get_storage_backend(cfg)

    vid_str = str(violation_data.get("violation_id") or uuid.uuid4())
    violation_uuid = uuid.UUID(vid_str)
    code = str(violation_data["violation_code"])
    plate_raw = violation_data.get("plate_number")
    plate = str(plate_raw).strip().upper() if plate_raw else None
    plate_for_vehicle = None if plate == "UNREADABLE" else plate

    detected_raw = violation_data.get("detected_at")
    detected_at = (
        datetime.fromisoformat(str(detected_raw)) if detected_raw else datetime.now(UTC)
    )
    if detected_at.tzinfo is None:
        detected_at = detected_at.replace(tzinfo=UTC)

    vehicle: Vehicle | None = None
    if plate_for_vehicle:
        vehicle = (
            await db.execute(
                select(Vehicle).where(Vehicle.plate_number == plate_for_vehicle)
            )
        ).scalar_one_or_none()
        if vehicle is None:
            vehicle = Vehicle(
                plate_number=plate_for_vehicle,
                plate_confidence=violation_data.get("plate_confidence"),
                vehicle_type=str(violation_data.get("vehicle_type", "car")),
                first_seen_at=detected_at,
                last_seen_at=detected_at,
                total_violations=1,
            )
            db.add(vehicle)
            await db.flush()
        else:
            vehicle.last_seen_at = detected_at
            vehicle.total_violations += 1
            if violation_data.get("plate_confidence"):
                vehicle.plate_confidence = max(
                    float(vehicle.plate_confidence or 0.0),
                    float(violation_data["plate_confidence"]),
                )
    else:
        vehicle = Vehicle(
            plate_number=None,
            plate_confidence=violation_data.get("plate_confidence"),
            vehicle_type=str(violation_data.get("vehicle_type", "car")),
            first_seen_at=detected_at,
            last_seen_at=detected_at,
            total_violations=1,
        )
        db.add(vehicle)
        await db.flush()

    vtype = (
        await db.execute(select(ViolationType).where(ViolationType.code == code))
    ).scalar_one_or_none()
    fine_amount = float(vtype.default_fine) if vtype is not None else 500.0

    details = dict(violation_data.get("details") or {})
    if violation_data.get("reason"):
        details.setdefault("reason", violation_data["reason"])

    violation = Violation(
        id=violation_uuid,
        violation_code=code,
        camera_id=camera_id,
        video_upload_id=video_upload_id,
        vehicle_id=vehicle.id,
        track_id=int(violation_data.get("track_id", 0)),
        plate_number=plate,
        plate_confidence=violation_data.get("plate_confidence"),
        vehicle_type=str(violation_data.get("vehicle_type", "car")),
        detected_at=detected_at,
        confidence=float(violation_data.get("confidence", 0.5)),
        signal_state_at_event=violation_data.get("signal_state"),
        details=details,
        status=ViolationStatus.PENDING_REVIEW,
        fine_amount=fine_amount,
        is_manual_review_required=bool(
            violation_data.get("is_manual_review_required", plate_for_vehicle is None)
        ),
    )
    db.add(violation)

    evidence_dir = Path(cfg.evidence_dir)
    for ev_item in violation_data.get("evidence_files", []):
        rel_path = str(ev_item["relative_path"])
        if cfg.evidence_storage == "s3":
            local_file = evidence_dir / rel_path
            if local_file.is_file():
                storage.save_bytes(
                    rel_path, local_file.read_bytes(), str(ev_item["mime_type"])
                )
        db.add(
            Evidence(
                violation_id=violation.id,
                type=EvidenceType(str(ev_item["type"])),
                storage_path=rel_path,
                mime_type=str(ev_item["mime_type"]),
                file_size=int(ev_item["file_size"]),
                sha256=str(ev_item["sha256"]),
            )
        )

    await db.commit()
    await db.refresh(violation)
    return violation


async def upsert_traffic_stat_bucket(
    db: AsyncSession,
    *,
    camera_id: uuid.UUID,
    bucket_start: datetime,
    vehicle_counts: dict[str, Any],
    direction_counts: dict[str, Any],
    avg_speed: float | None = None,
    congestion_level: str = "Low",
) -> TrafficStat:
    """Insert or update a 1-minute traffic statistics bucket."""
    norm_bucket = bucket_start.replace(second=0, microsecond=0)
    existing = (
        await db.execute(
            select(TrafficStat).where(
                TrafficStat.camera_id == camera_id,
                TrafficStat.bucket_start == norm_bucket,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        stat = TrafficStat(
            camera_id=camera_id,
            bucket_start=norm_bucket,
            vehicle_counts=vehicle_counts,
            direction_counts=direction_counts,
            avg_speed=avg_speed,
            congestion_level=congestion_level,
        )
        db.add(stat)
    else:
        existing.vehicle_counts = vehicle_counts
        existing.direction_counts = direction_counts
        if avg_speed is not None:
            existing.avg_speed = avg_speed
        existing.congestion_level = congestion_level
        stat = existing
    await db.commit()
    return stat


async def record_camera_heartbeat(
    db: AsyncSession,
    *,
    camera_id: uuid.UUID,
    fps: float,
    latency_ms: float,
    dropped_frames: int,
    status: str,
    message: str | None = None,
) -> None:
    """Persist camera health metric row and refresh Camera.last_heartbeat_at."""
    now = datetime.now(UTC)
    cam = (
        await db.execute(select(Camera).where(Camera.id == camera_id))
    ).scalar_one_or_none()
    if cam is not None:
        cam.last_heartbeat_at = now
        if status in {e.value for e in CameraStatus}:
            cam.status = CameraStatus(status)
    db.add(
        CameraHealthLog(
            camera_id=camera_id,
            timestamp=now,
            fps=fps,
            latency_ms=latency_ms,
            dropped_frames=dropped_frames,
            status=status,
            message=message,
        )
    )
    await db.commit()
