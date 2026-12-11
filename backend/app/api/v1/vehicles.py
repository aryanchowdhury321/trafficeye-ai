"""Vehicle search and violation history profile endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.models.vehicle import Vehicle
from app.models.violation import Violation
from app.schemas.common import PaginatedResponse
from app.schemas.vehicle import VehicleDetailRead, VehicleRead
from app.schemas.violation import ViolationRead

router = APIRouter(prefix="/vehicles", tags=["vehicles"])
ViewerDep = Depends(get_current_user)


@router.get(
    "",
    response_model=PaginatedResponse[VehicleRead],
    summary="Search vehicles by plate",
)
async def list_vehicles(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    plate: str | None = None,
    repeat_only: bool = False,
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[VehicleRead]:
    stmt = select(Vehicle)
    count_stmt = select(func.count()).select_from(Vehicle)
    if plate:
        cond = Vehicle.plate_number.ilike(f"%{plate.strip()}%")
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if repeat_only:
        cond_rep = Vehicle.total_violations >= 2
        stmt = stmt.where(cond_rep)
        count_stmt = count_stmt.where(cond_rep)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        (
            await db.execute(
                stmt.order_by(
                    Vehicle.total_violations.desc(), Vehicle.last_seen_at.desc()
                )
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    items = [
        VehicleRead(
            id=v.id,
            plate_number=v.plate_number,
            plate_confidence=v.plate_confidence,
            vehicle_type=v.vehicle_type,
            first_seen_at=v.first_seen_at,
            last_seen_at=v.last_seen_at,
            total_violations=v.total_violations,
            is_repeat_offender=v.total_violations >= 2,
        )
        for v in rows
    ]
    return PaginatedResponse[VehicleRead](
        items=items, total=total, page=page, page_size=page_size
    )


@router.get(
    "/{vehicle_id}", response_model=VehicleDetailRead, summary="Get vehicle profile"
)
async def get_vehicle(
    vehicle_id: uuid.UUID,
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> VehicleDetailRead:
    veh = await db.get(Vehicle, vehicle_id)
    if veh is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found"
        )

    viols = (
        (
            await db.execute(
                select(Violation)
                .where(Violation.vehicle_id == veh.id)
                .order_by(Violation.detected_at.desc())
            )
        )
        .scalars()
        .all()
    )
    v_reads = [
        ViolationRead(
            id=r.id,
            violation_code=r.violation_code,
            camera_id=r.camera_id,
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
            created_at=r.created_at,
        )
        for r in viols
    ]
    return VehicleDetailRead(
        id=veh.id,
        plate_number=veh.plate_number,
        plate_confidence=veh.plate_confidence,
        vehicle_type=veh.vehicle_type,
        first_seen_at=veh.first_seen_at,
        last_seen_at=veh.last_seen_at,
        total_violations=veh.total_violations,
        is_repeat_offender=veh.total_violations >= 2,
        violations=v_reads,
    )
