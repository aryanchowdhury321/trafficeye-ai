"""Camera CRUD, worker start/stop, live MJPEG stream, calibration, rules, and health."""

import asyncio
import re
import uuid
from collections.abc import AsyncGenerator
from pathlib import Path

import cv2
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import (
    decrypt_secret,
    encrypt_secret,
    get_current_user,
    require_roles,
)
from app.db.session import get_db
from app.events.ws_manager import get_event_bus, ws_manager
from app.models.camera import Camera, CameraStatus
from app.models.stats import CameraHealthLog
from app.models.user import User, UserRole
from app.schemas.camera import (
    CameraCalibrationSchema,
    CameraCreate,
    CameraHealthPoint,
    CameraRead,
    CameraRulesUpdate,
    CameraUpdate,
    SignalStateUpdate,
)
from app.schemas.common import MessageResponse, PaginatedResponse
from app.services.audit_service import record_audit
from app.workers.manager import worker_manager

router = APIRouter(prefix="/cameras", tags=["cameras"])
OperatorDep = Depends(require_roles(UserRole.ADMIN, UserRole.OPERATOR))
ViewerDep = Depends(get_current_user)

_CRED_RE = re.compile(r"(https?|rtsp)://([^:@/\s]+):([^@/\s]+)@")


def _mask_source_url(decrypted_url: str) -> str:
    return _CRED_RE.sub(r"\1://***:***@", decrypted_url)


def _to_camera_read(cam: Camera, settings: Settings) -> CameraRead:
    raw_url = decrypt_secret(cam.source_url, settings=settings)
    return CameraRead(
        id=cam.id,
        name=cam.name,
        location_name=cam.location_name,
        latitude=cam.latitude,
        longitude=cam.longitude,
        source_type=cam.source_type,
        source_url_masked=_mask_source_url(raw_url),
        resolution=cam.resolution,
        fps=cam.fps,
        status=cam.status,
        is_enabled=cam.is_enabled,
        signal_mode=cam.signal_mode,
        signal_timer_config=cam.signal_timer_config,
        calibration=cam.calibration,
        enabled_rules=cam.enabled_rules,
        rule_thresholds=cam.rule_thresholds,
        last_heartbeat_at=cam.last_heartbeat_at,
        created_at=cam.created_at,
        updated_at=cam.updated_at,
    )


@router.get("", response_model=PaginatedResponse[CameraRead], summary="List cameras")
async def list_cameras(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PaginatedResponse[CameraRead]:
    total = (await db.execute(select(func.count()).select_from(Camera))).scalar_one()
    rows = (
        (
            await db.execute(
                select(Camera)
                .order_by(Camera.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return PaginatedResponse[CameraRead](
        items=[_to_camera_read(c, settings) for c in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "",
    response_model=CameraRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create camera",
)
async def create_camera(
    payload: CameraCreate,
    request: Request,
    actor: User = OperatorDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CameraRead:
    cam = Camera(
        name=payload.name.strip(),
        location_name=payload.location_name.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        source_type=payload.source_type,
        source_url=encrypt_secret(payload.source_url.strip(), settings=settings),
        resolution=payload.resolution,
        fps=payload.fps,
        is_enabled=payload.is_enabled,
        signal_mode=payload.signal_mode,
        signal_timer_config=payload.signal_timer_config,
        calibration=payload.calibration.model_dump(),
        enabled_rules=payload.enabled_rules,
        rule_thresholds=payload.rule_thresholds,
        status=CameraStatus.STOPPED,
    )
    db.add(cam)
    await db.flush()
    await record_audit(
        db,
        user_id=actor.id,
        action="camera.created",
        entity_type="camera",
        entity_id=str(cam.id),
        request=request,
        metadata={"name": cam.name, "source_type": cam.source_type.value},
    )
    await db.commit()
    await db.refresh(cam)
    return _to_camera_read(cam, settings)


@router.get("/{camera_id}", response_model=CameraRead, summary="Get camera details")
async def get_camera(
    camera_id: uuid.UUID,
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CameraRead:
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found"
        )
    return _to_camera_read(cam, settings)


@router.patch("/{camera_id}", response_model=CameraRead, summary="Update camera")
async def update_camera(
    camera_id: uuid.UUID,
    payload: CameraUpdate,
    request: Request,
    actor: User = OperatorDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CameraRead:
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found"
        )

    data = payload.model_dump(exclude_none=True)
    if "source_url" in data:
        data["source_url"] = encrypt_secret(
            str(data["source_url"]).strip(), settings=settings
        )
    for k, v in data.items():
        setattr(cam, k, v)

    await record_audit(
        db,
        user_id=actor.id,
        action="camera.updated",
        entity_type="camera",
        entity_id=str(cam.id),
        request=request,
        metadata={k: v for k, v in data.items() if k != "source_url"},
    )
    await db.commit()
    await db.refresh(cam)
    return _to_camera_read(cam, settings)


@router.delete("/{camera_id}", response_model=MessageResponse, summary="Delete camera")
async def delete_camera(
    camera_id: uuid.UUID,
    request: Request,
    actor: User = OperatorDep,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found"
        )
    worker_manager.stop_camera(camera_id)
    await db.delete(cam)
    await record_audit(
        db,
        user_id=actor.id,
        action="camera.deleted",
        entity_type="camera",
        entity_id=str(camera_id),
        request=request,
    )
    await db.commit()
    return MessageResponse(message="Camera deleted")


@router.post(
    "/{camera_id}/start", response_model=CameraRead, summary="Start camera AI worker"
)
async def start_camera(
    camera_id: uuid.UUID,
    request: Request,
    actor: User = OperatorDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CameraRead:
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found"
        )
    worker_manager.start_camera(camera_id)
    cam.status = CameraStatus.ONLINE
    await record_audit(
        db,
        user_id=actor.id,
        action="camera.started",
        entity_type="camera",
        entity_id=str(camera_id),
        request=request,
    )
    await db.commit()
    await db.refresh(cam)
    await get_event_bus().publish(
        "camera.status",
        {"camera_id": str(cam.id), "name": cam.name, "status": "online"},
    )
    return _to_camera_read(cam, settings)


@router.post(
    "/{camera_id}/stop", response_model=CameraRead, summary="Stop camera AI worker"
)
async def stop_camera(
    camera_id: uuid.UUID,
    request: Request,
    actor: User = OperatorDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CameraRead:
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found"
        )
    worker_manager.stop_camera(camera_id)
    cam.status = CameraStatus.STOPPED
    await record_audit(
        db,
        user_id=actor.id,
        action="camera.stopped",
        entity_type="camera",
        entity_id=str(camera_id),
        request=request,
    )
    await db.commit()
    await db.refresh(cam)
    await get_event_bus().publish(
        "camera.status",
        {"camera_id": str(cam.id), "name": cam.name, "status": "stopped"},
    )
    return _to_camera_read(cam, settings)


@router.put(
    "/{camera_id}/calibration", response_model=CameraRead, summary="Save camera zones"
)
async def update_calibration(
    camera_id: uuid.UUID,
    payload: CameraCalibrationSchema,
    request: Request,
    actor: User = OperatorDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CameraRead:
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found"
        )
    cam.calibration = payload.model_dump()
    await record_audit(
        db,
        user_id=actor.id,
        action="camera.calibration_updated",
        entity_type="camera",
        entity_id=str(camera_id),
        request=request,
    )
    await db.commit()
    await db.refresh(cam)
    return _to_camera_read(cam, settings)


@router.put(
    "/{camera_id}/rules", response_model=CameraRead, summary="Update camera rules"
)
async def update_rules(
    camera_id: uuid.UUID,
    payload: CameraRulesUpdate,
    request: Request,
    actor: User = OperatorDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CameraRead:
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found"
        )
    cam.enabled_rules = payload.enabled_rules
    cam.rule_thresholds = payload.rule_thresholds
    await record_audit(
        db,
        user_id=actor.id,
        action="camera.rules_updated",
        entity_type="camera",
        entity_id=str(camera_id),
        request=request,
        metadata=payload.model_dump(),
    )
    await db.commit()
    await db.refresh(cam)
    return _to_camera_read(cam, settings)


@router.post(
    "/{camera_id}/signal-state",
    response_model=MessageResponse,
    summary="Set external signal",
)
async def set_signal_state(
    camera_id: uuid.UUID,
    payload: SignalStateUpdate,
    actor: User = OperatorDep,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    del actor
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found"
        )
    await get_event_bus().publish(
        "signal.update",
        {"camera_id": str(camera_id), "state": payload.state},
    )
    return MessageResponse(message=f"Signal state updated to {payload.state}")


@router.get("/{camera_id}/snapshot", summary="Get latest JPEG snapshot for zone editor")
async def get_camera_snapshot(
    camera_id: uuid.UUID,
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    cached = ws_manager.latest_frames.get(str(camera_id))
    if cached is not None:
        return Response(content=cached, media_type="image/jpeg")

    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found"
        )

    src = decrypt_secret(cam.source_url, settings=settings)
    if cam.source_type.value == "file" and not Path(src).exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Source file not found"
        )

    cap = cv2.VideoCapture(int(src) if cam.source_type.value == "webcam" else src)
    try:
        ok, frame = cap.read()
    finally:
        cap.release()
    if not ok or frame is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to grab frame",
        )

    resized = cv2.resize(frame, (1280, 720))
    ok_enc, buf = cv2.imencode(".jpg", resized, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    if not ok_enc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="JPEG encode failed",
        )
    return Response(content=buf.tobytes(), media_type="image/jpeg")


@router.get("/{camera_id}/stream", summary="MJPEG live annotated stream")
async def stream_camera_mjpeg(
    camera_id: uuid.UUID,
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found"
        )

    cid_str = str(camera_id)

    async def _mjpeg_generator() -> AsyncGenerator[bytes, None]:
        ev = ws_manager.frame_events[cid_str]
        while True:
            frame = ws_manager.latest_frames.get(cid_str)
            if frame is not None:
                yield (
                    b"--frame\r\n" b"Content-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
                )
            try:
                await asyncio.wait_for(ev.wait(), timeout=1.0)
            except TimeoutError:
                if cid_str not in ws_manager.latest_frames:
                    await asyncio.sleep(0.25)

    return StreamingResponse(
        _mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@router.get(
    "/{camera_id}/health",
    response_model=list[CameraHealthPoint],
    summary="Get recent camera health metrics",
)
async def get_camera_health(
    camera_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=500),
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> list[CameraHealthPoint]:
    rows = (
        (
            await db.execute(
                select(CameraHealthLog)
                .where(CameraHealthLog.camera_id == camera_id)
                .order_by(CameraHealthLog.timestamp.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return [CameraHealthPoint.model_validate(r) for r in rows]
