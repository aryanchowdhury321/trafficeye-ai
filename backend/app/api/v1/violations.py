"""Violations query, review workflow, bulk review, audited evidence serving, and verification."""

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import get_current_user, require_roles
from app.db.session import get_db
from app.events.ws_manager import get_event_bus
from app.models.camera import Camera
from app.models.evidence import Evidence, EvidenceType
from app.models.user import User, UserRole
from app.models.vehicle import Vehicle
from app.models.violation import Violation, ViolationStatus
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.violation import (
    EvidenceRead,
    IntegrityVerifyResult,
    ViolationBulkReviewRequest,
    ViolationDetailRead,
    ViolationRead,
    ViolationReviewRequest,
)
from app.services.audit_service import record_audit
from app.storage.factory import get_storage_backend

router = APIRouter(prefix="/violations", tags=["violations"])
OperatorDep = Depends(require_roles(UserRole.ADMIN, UserRole.OPERATOR))
ViewerDep = Depends(get_current_user)


async def _upsert_vehicle_for_plate(
    db: AsyncSession,
    *,
    plate: str,
    vehicle_type: str,
    seen_at: datetime,
) -> Vehicle:
    existing = (
        await db.execute(select(Vehicle).where(Vehicle.plate_number == plate))
    ).scalar_one_or_none()
    if existing is None:
        veh = Vehicle(
            plate_number=plate,
            vehicle_type=vehicle_type,
            first_seen_at=seen_at,
            last_seen_at=seen_at,
            total_violations=1,
        )
        db.add(veh)
        await db.flush()
        return veh
    existing.last_seen_at = max(existing.last_seen_at, seen_at)
    existing.total_violations += 1
    return existing


@router.get(
    "",
    response_model=PaginatedResponse[ViolationRead],
    summary="Filter & list violations",
)
async def list_violations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    camera_id: uuid.UUID | None = None,
    violation_code: str | None = None,
    status_filter: ViolationStatus | None = Query(default=None, alias="status"),
    plate: str | None = None,
    vehicle_type: str | None = None,
    min_confidence: float | None = Query(default=None, ge=0.0, le=1.0),
    manual_review_only: bool = False,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    sort_by: str = Query(default="detected_at"),
    sort_dir: str = Query(default="desc"),
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ViolationRead]:
    stmt = select(Violation)
    count_stmt = select(func.count()).select_from(Violation)

    conditions: list[Any] = []
    if camera_id is not None:
        conditions.append(Violation.camera_id == camera_id)
    if violation_code:
        conditions.append(Violation.violation_code == violation_code.upper())
    if status_filter is not None:
        conditions.append(Violation.status == status_filter)
    if plate:
        conditions.append(Violation.plate_number.ilike(f"%{plate.strip()}%"))
    if vehicle_type:
        conditions.append(Violation.vehicle_type == vehicle_type.lower())
    if min_confidence is not None:
        conditions.append(Violation.confidence >= min_confidence)
    if manual_review_only:
        conditions.append(Violation.is_manual_review_required.is_(True))
    if date_from is not None:
        conditions.append(Violation.detected_at >= date_from)
    if date_to is not None:
        conditions.append(Violation.detected_at <= date_to)

    for cond in conditions:
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    sort_col = getattr(Violation, sort_by, Violation.detected_at)
    stmt = stmt.order_by(
        sort_col.asc() if sort_dir.lower() == "asc" else sort_col.desc()
    )
    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size)))
        .scalars()
        .all()
    )

    cam_ids = {r.camera_id for r in rows}
    cam_names: dict[uuid.UUID, str] = {}
    if cam_ids:
        cams = (
            (await db.execute(select(Camera).where(Camera.id.in_(cam_ids))))
            .scalars()
            .all()
        )
        cam_names = {c.id: c.name for c in cams}

    viol_ids = [r.id for r in rows]
    thumbs: dict[uuid.UUID, str] = {}
    if viol_ids:
        evs = (
            (
                await db.execute(
                    select(Evidence).where(
                        Evidence.violation_id.in_(viol_ids),
                        Evidence.type == EvidenceType.ANNOTATED_SNAPSHOT,
                    )
                )
            )
            .scalars()
            .all()
        )
        thumbs = {
            e.violation_id: f"/api/v1/violations/{e.violation_id}/evidence/{e.id}"
            for e in evs
        }

    items = [
        ViolationRead(
            id=r.id,
            violation_code=r.violation_code,
            camera_id=r.camera_id,
            camera_name=cam_names.get(r.camera_id),
            video_upload_id=r.video_upload_id,
            vehicle_id=r.vehicle_id,
            track_id=r.track_id,
            plate_number=r.plate_number,
            plate_confidence=r.plate_confidence,
            vehicle_type=r.vehicle_type,
            detected_at=r.detected_at,
            confidence=r.confidence,
            signal_state_at_event=r.signal_state_at_event,
            details=r.details,
            status=r.status,
            reviewed_by=r.reviewed_by,
            reviewed_at=r.reviewed_at,
            review_notes=r.review_notes,
            fine_amount=float(r.fine_amount),
            is_manual_review_required=r.is_manual_review_required,
            thumbnail_url=thumbs.get(r.id),
            created_at=r.created_at,
        )
        for r in rows
    ]
    return PaginatedResponse[ViolationRead](
        items=items, total=total, page=page, page_size=page_size
    )


@router.get(
    "/{violation_id}",
    response_model=ViolationDetailRead,
    summary="Get violation detail",
)
async def get_violation(
    violation_id: uuid.UUID,
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> ViolationDetailRead:
    v = await db.get(Violation, violation_id)
    if v is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Violation not found"
        )

    cam = await db.get(Camera, v.camera_id)
    evs = (
        (await db.execute(select(Evidence).where(Evidence.violation_id == v.id)))
        .scalars()
        .all()
    )
    ev_reads = [
        EvidenceRead(
            id=e.id,
            violation_id=e.violation_id,
            type=e.type,
            storage_path=e.storage_path,
            mime_type=e.mime_type,
            file_size=e.file_size,
            sha256=e.sha256,
            url=f"/api/v1/violations/{v.id}/evidence/{e.id}",
            created_at=e.created_at,
        )
        for e in evs
    ]
    thumb = next(
        (e.url for e in ev_reads if e.type == EvidenceType.ANNOTATED_SNAPSHOT), None
    )
    return ViolationDetailRead(
        id=v.id,
        violation_code=v.violation_code,
        camera_id=v.camera_id,
        camera_name=cam.name if cam else None,
        camera_location=cam.location_name if cam else None,
        camera_latitude=cam.latitude if cam else None,
        camera_longitude=cam.longitude if cam else None,
        video_upload_id=v.video_upload_id,
        vehicle_id=v.vehicle_id,
        track_id=v.track_id,
        plate_number=v.plate_number,
        plate_confidence=v.plate_confidence,
        vehicle_type=v.vehicle_type,
        detected_at=v.detected_at,
        confidence=v.confidence,
        signal_state_at_event=v.signal_state_at_event,
        details=v.details,
        status=v.status,
        reviewed_by=v.reviewed_by,
        reviewed_at=v.reviewed_at,
        review_notes=v.review_notes,
        fine_amount=float(v.fine_amount),
        is_manual_review_required=v.is_manual_review_required,
        thumbnail_url=thumb,
        created_at=v.created_at,
        evidence=ev_reads,
    )


@router.patch(
    "/{violation_id}/review", response_model=ViolationRead, summary="Review violation"
)
async def review_violation(
    violation_id: uuid.UUID,
    payload: ViolationReviewRequest,
    request: Request,
    actor: User = OperatorDep,
    db: AsyncSession = Depends(get_db),
) -> ViolationRead:
    v = await db.get(Violation, violation_id)
    if v is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Violation not found"
        )

    v.status = (
        ViolationStatus.CONFIRMED
        if payload.action == "confirm"
        else ViolationStatus.REJECTED
    )
    v.reviewed_by = actor.id
    v.reviewed_at = datetime.now(UTC)
    v.review_notes = payload.review_notes

    if payload.plate_number is not None:
        cleaned_plate = payload.plate_number.strip().upper()
        if cleaned_plate:
            v.plate_number = cleaned_plate
            v.is_manual_review_required = cleaned_plate == "UNREADABLE"
            if cleaned_plate != "UNREADABLE":
                veh = await _upsert_vehicle_for_plate(
                    db,
                    plate=cleaned_plate,
                    vehicle_type=v.vehicle_type,
                    seen_at=v.detected_at,
                )
                v.vehicle_id = veh.id

    await record_audit(
        db,
        user_id=actor.id,
        action=f"violation.{payload.action}",
        entity_type="violation",
        entity_id=str(v.id),
        request=request,
        metadata={
            "status": v.status.value,
            "plate_number": v.plate_number,
            "notes": payload.review_notes,
        },
    )
    await db.commit()
    await db.refresh(v)

    await get_event_bus().publish(
        "violation.updated",
        {
            "id": str(v.id),
            "status": v.status.value,
            "plate_number": v.plate_number,
            "reviewed_by": str(actor.id),
        },
    )
    return ViolationRead(
        id=v.id,
        violation_code=v.violation_code,
        camera_id=v.camera_id,
        video_upload_id=v.video_upload_id,
        vehicle_id=v.vehicle_id,
        track_id=v.track_id,
        plate_number=v.plate_number,
        plate_confidence=v.plate_confidence,
        vehicle_type=v.vehicle_type,
        detected_at=v.detected_at,
        confidence=v.confidence,
        signal_state_at_event=v.signal_state_at_event,
        details=v.details,
        status=v.status,
        reviewed_by=v.reviewed_by,
        reviewed_at=v.reviewed_at,
        review_notes=v.review_notes,
        fine_amount=float(v.fine_amount),
        is_manual_review_required=v.is_manual_review_required,
        created_at=v.created_at,
    )


@router.post(
    "/bulk-review", response_model=MessageResponse, summary="Bulk review violations"
)
async def bulk_review_violations(
    payload: ViolationBulkReviewRequest,
    request: Request,
    actor: User = OperatorDep,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    rows = (
        (
            await db.execute(
                select(Violation).where(Violation.id.in_(payload.violation_ids))
            )
        )
        .scalars()
        .all()
    )
    next_status = (
        ViolationStatus.CONFIRMED
        if payload.action == "confirm"
        else ViolationStatus.REJECTED
    )
    now = datetime.now(UTC)
    for v in rows:
        v.status = next_status
        v.reviewed_by = actor.id
        v.reviewed_at = now
        if payload.review_notes:
            v.review_notes = payload.review_notes

    await record_audit(
        db,
        user_id=actor.id,
        action=f"violation.bulk_{payload.action}",
        entity_type="violation",
        entity_id=",".join(str(v.id) for v in rows[:10]),
        request=request,
        metadata={"count": len(rows)},
    )
    await db.commit()
    for v in rows:
        await get_event_bus().publish(
            "violation.updated", {"id": str(v.id), "status": v.status.value}
        )
    return MessageResponse(
        message=f"Updated {len(rows)} violations to {next_status.value}"
    )


@router.get(
    "/{violation_id}/evidence/{evidence_id}",
    summary="Serve evidence file with audit logging",
)
async def download_evidence(
    violation_id: uuid.UUID,
    evidence_id: uuid.UUID,
    request: Request,
    actor: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    ev = (
        await db.execute(
            select(Evidence).where(
                Evidence.id == evidence_id, Evidence.violation_id == violation_id
            )
        )
    ).scalar_one_or_none()
    if ev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found"
        )

    storage = get_storage_backend(settings)
    try:
        data = storage.read_bytes(ev.storage_path)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Evidence file missing"
        ) from exc

    await record_audit(
        db,
        user_id=actor.id,
        action="evidence.viewed",
        entity_type="evidence",
        entity_id=str(ev.id),
        request=request,
        metadata={"violation_id": str(violation_id), "type": ev.type.value},
    )
    await db.commit()

    return Response(content=data, media_type=ev.mime_type)


@router.get(
    "/{violation_id}/evidence/{evidence_id}/verify",
    response_model=IntegrityVerifyResult,
    summary="Verify SHA-256 tamper integrity of an evidence file",
)
async def verify_evidence_integrity(
    violation_id: uuid.UUID,
    evidence_id: uuid.UUID,
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> IntegrityVerifyResult:
    ev = (
        await db.execute(
            select(Evidence).where(
                Evidence.id == evidence_id, Evidence.violation_id == violation_id
            )
        )
    ).scalar_one_or_none()
    if ev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found"
        )

    storage = get_storage_backend(settings)
    data = storage.read_bytes(ev.storage_path)
    actual = hashlib.sha256(data).hexdigest()
    return IntegrityVerifyResult(
        evidence_id=ev.id,
        expected_sha256=ev.sha256,
        actual_sha256=actual,
        verified=(actual == ev.sha256),
    )
