"""Background processor for uploaded video files with live progress & EventBus alerts."""

import asyncio
import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.events.ws_manager import get_event_bus
from app.models.camera import Camera
from app.models.video_upload import VideoUpload, VideoUploadStatus
from app.workers.persistence import persist_violation_bundle, upsert_traffic_stat_bucket

logger = logging.getLogger(__name__)


def _default_pipeline_factory(cfg: dict[str, Any]) -> Any:
    from trafficeye.pipeline.pipeline import TrafficPipeline

    return TrafficPipeline(cfg)


async def process_uploaded_video_task(
    video_id: uuid.UUID,
    session_factory: async_sessionmaker[AsyncSession],
    *,
    settings: Settings | None = None,
    pipeline_factory: Callable[[dict[str, Any]], Any] | None = None,
) -> None:
    """Process a queued VideoUpload end-to-end and emit WebSocket progress & violation events."""
    from trafficeye.pipeline.pipeline import load_pipeline_config

    cfg_settings = settings or get_settings()
    bus = get_event_bus()
    factory = pipeline_factory or _default_pipeline_factory

    async with session_factory() as db:
        upload = await db.get(VideoUpload, video_id)
        if upload is None:
            return

        upload.status = VideoUploadStatus.PROCESSING
        upload.progress_pct = 0.0
        upload.error_message = None
        await db.commit()

        cam: Camera | None = None
        if upload.camera_id is not None:
            cam = await db.get(Camera, upload.camera_id)

        camera_id = cam.id if cam is not None else uuid.uuid4()
        camera_name = cam.name if cam is not None else upload.original_filename
        source_path = upload.storage_path

        pipe_cfg = load_pipeline_config()
        pipe_cfg["camera_id"] = str(camera_id)
        pipe_cfg["camera_name"] = camera_name
        pipe_cfg["detection"]["device"] = cfg_settings.device
        pipe_cfg["detection"]["weights"] = cfg_settings.yolo_vehicle_weights
        pipe_cfg["plates"]["weights"] = cfg_settings.yolo_plate_weights
        pipe_cfg["helmet"]["weights"] = cfg_settings.yolo_helmet_weights
        pipe_cfg["tracking"]["backend"] = cfg_settings.tracker
        pipe_cfg["evidence"]["output_dir"] = cfg_settings.evidence_dir
        if cam is not None:
            pipe_cfg["signal_mode"] = cam.signal_mode.value
            pipe_cfg["signal_timer_config"] = cam.signal_timer_config
            pipe_cfg["calibration"] = cam.calibration
            pipe_cfg["enabled_rules"] = cam.enabled_rules
            pipe_cfg["rule_thresholds"] = cam.rule_thresholds

    await bus.publish(
        "video.progress",
        {"video_id": str(video_id), "status": "processing", "progress_pct": 0.0},
    )

    annotated_out = (
        Path(cfg_settings.upload_dir) / "annotated" / f"{video_id}_annotated.mp4"
    )
    annotated_out.parent.mkdir(parents=True, exist_ok=True)
    main_loop = asyncio.get_running_loop()
    last_reported_pct = -5.0

    def _run_sync() -> dict[str, Any]:
        pipeline = factory(pipe_cfg)

        def _on_frame(_ann: Any, _counts: dict[str, Any], pct: float) -> None:
            nonlocal last_reported_pct
            if pct - last_reported_pct >= 10.0:
                last_reported_pct = pct
                asyncio.run_coroutine_threadsafe(
                    _update_progress(session_factory, video_id, pct, bus),
                    main_loop,
                )

        def _on_violation(viol: dict[str, Any], _arts: list[Any]) -> None:
            if cam is None:
                return
            fut = asyncio.run_coroutine_threadsafe(
                _persist_and_publish_violation(
                    session_factory, cam.id, video_id, viol, cfg_settings, bus
                ),
                main_loop,
            )
            fut.result(timeout=15.0)

        return dict(
            pipeline.run(
                source_path,
                source_type="file",
                save_output=annotated_out,
                on_frame=_on_frame,
                on_violation=_on_violation,
            )
        )

    try:
        summary = await asyncio.to_thread(_run_sync)
        async with session_factory() as db:
            upload = await db.get(VideoUpload, video_id)
            if upload is not None:
                upload.status = VideoUploadStatus.COMPLETED
                upload.progress_pct = 100.0
                upload.annotated_storage_path = str(annotated_out)
                upload.processed_at = datetime.now(UTC)
                await db.commit()
            if cam is not None:
                counts = summary.get("counts", {})
                await upsert_traffic_stat_bucket(
                    db,
                    camera_id=cam.id,
                    bucket_start=datetime.now(UTC),
                    vehicle_counts=counts.get("by_class", {}),
                    direction_counts={
                        "in": counts.get("line_in", 0),
                        "out": counts.get("line_out", 0),
                    },
                )
        await bus.publish(
            "video.progress",
            {
                "video_id": str(video_id),
                "status": "completed",
                "progress_pct": 100.0,
                "violations_count": len(summary.get("violations", [])),
            },
        )
    except Exception as exc:
        logger.exception("Video processing failed for %s", video_id)
        async with session_factory() as db:
            upload = await db.get(VideoUpload, video_id)
            if upload is not None:
                upload.status = VideoUploadStatus.FAILED
                upload.error_message = str(exc)
                await db.commit()
        await bus.publish(
            "video.progress",
            {
                "video_id": str(video_id),
                "status": "failed",
                "progress_pct": 0.0,
                "error_message": str(exc),
            },
        )


async def _update_progress(
    session_factory: async_sessionmaker[AsyncSession],
    video_id: uuid.UUID,
    pct: float,
    bus: Any,
) -> None:
    async with session_factory() as db:
        upload = await db.get(VideoUpload, video_id)
        if upload is not None:
            upload.progress_pct = round(pct, 1)
            await db.commit()
    await bus.publish(
        "video.progress",
        {
            "video_id": str(video_id),
            "status": "processing",
            "progress_pct": round(pct, 1),
        },
    )


async def _persist_and_publish_violation(
    session_factory: async_sessionmaker[AsyncSession],
    camera_id: uuid.UUID,
    video_id: uuid.UUID,
    viol: dict[str, Any],
    settings: Settings,
    bus: Any,
) -> None:
    async with session_factory() as db:
        saved = await persist_violation_bundle(
            db,
            camera_id=camera_id,
            video_upload_id=video_id,
            violation_data=viol,
            settings=settings,
        )
    await bus.publish(
        "violation.created",
        {
            "id": str(saved.id),
            "camera_id": str(camera_id),
            "video_upload_id": str(video_id),
            "violation_code": saved.violation_code,
            "plate_number": saved.plate_number,
            "vehicle_type": saved.vehicle_type,
            "detected_at": saved.detected_at.isoformat(),
            "confidence": saved.confidence,
            "status": saved.status.value,
        },
    )
