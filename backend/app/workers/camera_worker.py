"""Spawn-safe multiprocessing camera worker entrypoint."""

import asyncio
import logging
import time
import uuid
from datetime import UTC, datetime
from multiprocessing.process import BaseProcess
from typing import Any

import cv2
import httpx

from app.core.config import get_settings
from app.core.logging import setup_logging, worker_id_ctx
from app.core.security import decrypt_secret
from app.db.session import AsyncSessionLocal
from app.models.camera import Camera
from app.workers.persistence import (
    persist_violation_bundle,
    record_camera_heartbeat,
    upsert_traffic_stat_bucket,
)

logger = logging.getLogger(__name__)


def _post_internal(
    client: httpx.Client,
    base_url: str,
    token: str,
    path: str,
    *,
    json_body: dict[str, Any] | None = None,
    content: bytes | None = None,
) -> None:
    try:
        headers = {"X-Internal-Token": token}
        if json_body is not None:
            client.post(
                f"{base_url}/api/v1/internal{path}",
                json=json_body,
                headers=headers,
                timeout=2.0,
            )
        elif content is not None:
            client.post(
                f"{base_url}/api/v1/internal{path}",
                content=content,
                headers={**headers, "Content-Type": "image/jpeg"},
                timeout=1.5,
            )
    except Exception:
        pass


def run_camera_worker_process(camera_id_str: str, stop_event: Any) -> None:
    """Entrypoint executed inside a spawned child process for one camera."""
    from trafficeye.pipeline.pipeline import TrafficPipeline, load_pipeline_config

    settings = get_settings()
    setup_logging(settings.log_level)
    worker_id_ctx.set(f"cam-{camera_id_str[:8]}")
    cam_uuid = uuid.UUID(camera_id_str)

    async def _load_camera() -> dict[str, Any] | None:
        async with AsyncSessionLocal() as db:
            cam = await db.get(Camera, cam_uuid)
            if cam is None:
                return None
            return {
                "id": str(cam.id),
                "name": cam.name,
                "source_type": cam.source_type.value,
                "source_url": decrypt_secret(cam.source_url, settings=settings),
                "resolution": cam.resolution,
                "signal_mode": cam.signal_mode.value,
                "signal_timer_config": cam.signal_timer_config,
                "calibration": cam.calibration,
                "enabled_rules": cam.enabled_rules,
                "rule_thresholds": cam.rule_thresholds,
            }

    cam_data = asyncio.run(_load_camera())
    if cam_data is None:
        logger.error("Camera %s not found; worker exiting", camera_id_str)
        return

    cfg = load_pipeline_config()
    cfg["camera_id"] = cam_data["id"]
    cfg["camera_name"] = cam_data["name"]
    cfg["signal_mode"] = cam_data["signal_mode"]
    cfg["signal_timer_config"] = cam_data["signal_timer_config"]
    cfg["calibration"] = cam_data["calibration"]
    cfg["enabled_rules"] = cam_data["enabled_rules"]
    cfg["rule_thresholds"] = cam_data["rule_thresholds"]
    cfg["detection"]["device"] = settings.device
    cfg["detection"]["weights"] = settings.yolo_vehicle_weights
    cfg["plates"]["weights"] = settings.yolo_plate_weights
    cfg["helmet"]["weights"] = settings.yolo_helmet_weights
    cfg["tracking"]["backend"] = settings.tracker
    cfg["evidence"]["output_dir"] = settings.evidence_dir

    if "x" in cam_data["resolution"]:
        try:
            w_s, h_s = cam_data["resolution"].lower().split("x", 1)
            cfg["ingestion"]["process_width"] = int(w_s)
            cfg["ingestion"]["process_height"] = int(h_s)
        except ValueError:
            pass

    pipeline = TrafficPipeline(cfg)
    loop = asyncio.new_event_loop()
    client = httpx.Client()
    last_stat_t = time.monotonic()
    last_frame_t = 0.0

    def _on_violation(viol: dict[str, Any], _artifacts: list[Any]) -> None:
        saved = loop.run_until_complete(
            _persist_viol_async(cam_uuid, None, viol, settings)
        )
        _post_internal(
            client,
            settings.backend_internal_url,
            settings.internal_api_token,
            "/events",
            json_body={
                "event_type": "violation.created",
                "payload": {
                    "id": str(saved.id),
                    "camera_id": str(cam_uuid),
                    "violation_code": saved.violation_code,
                    "plate_number": saved.plate_number,
                    "vehicle_type": saved.vehicle_type,
                    "detected_at": saved.detected_at.isoformat(),
                    "confidence": saved.confidence,
                    "status": saved.status.value,
                },
            },
        )

    def _on_frame(annotated: Any, counts: dict[str, Any], _progress: float) -> None:
        nonlocal last_stat_t, last_frame_t
        if stop_event.is_set():
            pipeline.request_stop()
            return

        now_m = time.monotonic()
        if now_m - last_frame_t >= 0.12:  # Cap relayed live frames ~8 FPS
            last_frame_t = now_m
            ok, buf = cv2.imencode(
                ".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 75]
            )
            if ok:
                _post_internal(
                    client,
                    settings.backend_internal_url,
                    settings.internal_api_token,
                    f"/frames/{camera_id_str}",
                    content=buf.tobytes(),
                )

        if now_m - last_stat_t >= 5.0:
            last_stat_t = now_m
            lat = sum(pipeline.timer.summary_ms().values())
            loop.run_until_complete(
                _persist_stats_and_hb_async(
                    cam_uuid,
                    counts,
                    pipeline.timer.fps,
                    lat,
                    0,
                    "online",
                )
            )
            _post_internal(
                client,
                settings.backend_internal_url,
                settings.internal_api_token,
                "/events",
                json_body={
                    "event_type": "stats.update",
                    "payload": {
                        "camera_id": camera_id_str,
                        "fps": round(pipeline.timer.fps, 2),
                        "latency_ms": round(lat, 2),
                        "counts": counts,
                        "signal_state": pipeline.signal_estimator.current_state.value,
                    },
                },
            )

    try:
        src: str | int = (
            int(cam_data["source_url"])
            if cam_data["source_type"] == "webcam"
            else cam_data["source_url"]
        )
        pipeline.run(
            src,
            source_type=cam_data["source_type"],
            on_frame=_on_frame,
            on_violation=_on_violation,
        )
    finally:
        loop.run_until_complete(
            _persist_stats_and_hb_async(
                cam_uuid, pipeline.counter.snapshot(), 0.0, 0.0, 0, "stopped"
            )
        )
        _post_internal(
            client,
            settings.backend_internal_url,
            settings.internal_api_token,
            "/events",
            json_body={
                "event_type": "camera.status",
                "payload": {"camera_id": camera_id_str, "status": "stopped"},
            },
        )
        client.close()
        loop.close()


async def _persist_viol_async(
    camera_id: uuid.UUID,
    video_upload_id: uuid.UUID | None,
    viol: dict[str, Any],
    settings: Any,
) -> Any:
    async with AsyncSessionLocal() as db:
        return await persist_violation_bundle(
            db,
            camera_id=camera_id,
            video_upload_id=video_upload_id,
            violation_data=viol,
            settings=settings,
        )


async def _persist_stats_and_hb_async(
    camera_id: uuid.UUID,
    counts: dict[str, Any],
    fps: float,
    latency_ms: float,
    dropped: int,
    status: str,
) -> None:
    async with AsyncSessionLocal() as db:
        await upsert_traffic_stat_bucket(
            db,
            camera_id=camera_id,
            bucket_start=datetime.now(UTC),
            vehicle_counts=counts.get("by_class", {}),
            direction_counts={
                "in": counts.get("line_in", 0),
                "out": counts.get("line_out", 0),
            },
            congestion_level=(
                "High"
                if counts.get("total", 0) >= 16
                else ("Medium" if counts.get("total", 0) >= 8 else "Low")
            ),
        )
        await record_camera_heartbeat(
            db,
            camera_id=camera_id,
            fps=fps,
            latency_ms=latency_ms,
            dropped_frames=dropped,
            status=status,
        )


def spawn_camera_worker(camera_id: uuid.UUID) -> tuple[BaseProcess, Any]:
    """Spawn an isolated child process for a camera worker."""
    import multiprocessing as mp

    ctx = mp.get_context("spawn")
    stop_ev = ctx.Event()
    proc = ctx.Process(
        target=run_camera_worker_process,
        args=(str(camera_id), stop_ev),
        daemon=True,
    )
    proc.start()
    return proc, stop_ev
