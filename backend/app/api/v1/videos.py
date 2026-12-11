"""Video upload, background AI processing, progress tracking, and annotated download."""

import uuid
from pathlib import Path

import aiofiles
import cv2
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import get_current_user, require_roles
from app.db.session import AsyncSessionLocal, get_db
from app.models.user import User, UserRole
from app.models.video_upload import VideoUpload, VideoUploadStatus
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.video import VideoProcessRequest, VideoUploadRead
from app.services.audit_service import record_audit
from app.workers.video_worker import process_uploaded_video_task

router = APIRouter(prefix="/videos", tags=["videos"])
OperatorDep = Depends(require_roles(UserRole.ADMIN, UserRole.OPERATOR))
ViewerDep = Depends(get_current_user)
ALLOWED_EXTENSIONS = {".mp4", ".avi", ".mkv", ".mov"}
MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024  # 2 GB


@router.post(
    "/upload",
    response_model=VideoUploadRead,
    status_code=status.HTTP_201_CREATED,
    summary="Upload traffic video file (streamed)",
)
async def upload_video(
    request: Request,
    file: UploadFile = File(...),
    camera_id: uuid.UUID | None = Form(default=None),
    actor: User = OperatorDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VideoUploadRead:
    orig_name = Path(file.filename or "upload.mp4").name
    ext = Path(orig_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    upload_dir = Path(settings.upload_dir).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)
    vid_uuid = uuid.uuid4()
    dest = (upload_dir / f"{vid_uuid}{ext}").resolve()
    if not dest.is_relative_to(upload_dir):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename"
        )

    total_written = 0
    async with aiofiles.open(dest, "wb") as out_f:
        while chunk := await file.read(1024 * 1024):
            total_written += len(chunk)
            if total_written > MAX_UPLOAD_BYTES:
                await out_f.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="Uploaded video exceeds 2 GB limit",
                )
            await out_f.write(chunk)

    fps_val: float | None = None
    dur_val: float | None = None
    cap = cv2.VideoCapture(str(dest))
    try:
        if cap.isOpened():
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            frames = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
            if fps > 0:
                fps_val = round(fps, 2)
                if frames > 0:
                    dur_val = round(frames / fps, 2)
    finally:
        cap.release()

    record = VideoUpload(
        id=vid_uuid,
        camera_id=camera_id,
        original_filename=orig_name,
        storage_path=str(dest),
        duration_s=dur_val,
        fps=fps_val,
        status=VideoUploadStatus.QUEUED,
        progress_pct=0.0,
        uploaded_by=actor.id,
    )
    db.add(record)
    await record_audit(
        db,
        user_id=actor.id,
        action="video.uploaded",
        entity_type="video_upload",
        entity_id=str(vid_uuid),
        request=request,
        metadata={"filename": orig_name, "bytes": total_written},
    )
    await db.commit()
    await db.refresh(record)
    return VideoUploadRead.model_validate(record)


@router.get(
    "",
    response_model=PaginatedResponse[VideoUploadRead],
    summary="List uploaded videos",
)
async def list_videos(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[VideoUploadRead]:
    total = (
        await db.execute(select(func.count()).select_from(VideoUpload))
    ).scalar_one()
    rows = (
        (
            await db.execute(
                select(VideoUpload)
                .order_by(VideoUpload.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return PaginatedResponse[VideoUploadRead](
        items=[VideoUploadRead.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{video_id}", response_model=VideoUploadRead, summary="Get video upload status"
)
async def get_video(
    video_id: uuid.UUID,
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> VideoUploadRead:
    rec = await db.get(VideoUpload, video_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Video not found"
        )
    return VideoUploadRead.model_validate(rec)


@router.post(
    "/{video_id}/process",
    response_model=VideoUploadRead,
    summary="Process uploaded video",
)
async def process_video(
    video_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    request: Request,
    payload: VideoProcessRequest | None = None,
    actor: User = OperatorDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VideoUploadRead:
    rec = await db.get(VideoUpload, video_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Video not found"
        )

    if payload and payload.camera_id is not None:
        rec.camera_id = payload.camera_id
    rec.status = VideoUploadStatus.QUEUED
    rec.progress_pct = 0.0
    await record_audit(
        db,
        user_id=actor.id,
        action="video.process_started",
        entity_type="video_upload",
        entity_id=str(video_id),
        request=request,
        metadata={"camera_id": str(rec.camera_id) if rec.camera_id else None},
    )
    await db.commit()
    await db.refresh(rec)

    # Use AsyncSessionLocal or test-injected sessionmaker if attached on app.state
    session_factory = getattr(request.app.state, "session_factory", AsyncSessionLocal)
    background_tasks.add_task(
        process_uploaded_video_task,
        video_id,
        session_factory,
        settings=settings,
    )
    return VideoUploadRead.model_validate(rec)


@router.get("/{video_id}/annotated", summary="Download processed annotated video")
async def download_annotated_video(
    video_id: uuid.UUID,
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    rec = await db.get(VideoUpload, video_id)
    if rec is None or not rec.annotated_storage_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Annotated video not available yet",
        )
    path = Path(rec.annotated_storage_path)
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Annotated video file missing on disk",
        )
    return FileResponse(
        path=path,
        media_type="video/mp4",
        filename=f"{Path(rec.original_filename).stem}_annotated.mp4",
    )


@router.delete(
    "/{video_id}", response_model=MessageResponse, summary="Delete uploaded video"
)
async def delete_video(
    video_id: uuid.UUID,
    request: Request,
    actor: User = OperatorDep,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    rec = await db.get(VideoUpload, video_id)
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Video not found"
        )
    for p in (rec.storage_path, rec.annotated_storage_path):
        if p:
            Path(p).unlink(missing_ok=True)
    await db.delete(rec)
    await record_audit(
        db,
        user_id=actor.id,
        action="video.deleted",
        entity_type="video_upload",
        entity_id=str(video_id),
        request=request,
    )
    await db.commit()
    return MessageResponse(message="Video deleted")
