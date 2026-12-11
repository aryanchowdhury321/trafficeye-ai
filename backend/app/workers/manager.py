"""Supervisor managing camera worker processes and heartbeat watchdog."""

import asyncio
import contextlib
import logging
import uuid
from datetime import UTC, datetime, timedelta
from multiprocessing.process import BaseProcess
from typing import Any

from sqlalchemy import select

from app.db.session import AsyncSessionLocal
from app.events.ws_manager import get_event_bus
from app.models.camera import Camera, CameraStatus
from app.workers.camera_worker import spawn_camera_worker

logger = logging.getLogger(__name__)


class WorkerProcessManager:
    """Starts, stops, and monitors per-camera AI worker processes."""

    def __init__(self) -> None:
        self._workers: dict[uuid.UUID, tuple[BaseProcess, Any]] = {}
        self._watchdog_task: asyncio.Task[None] | None = None
        self._stop_watchdog = False

    def is_running(self, camera_id: uuid.UUID) -> bool:
        entry = self._workers.get(camera_id)
        if entry is None:
            return False
        proc, _ = entry
        if proc.is_alive():
            return True
        self._workers.pop(camera_id, None)
        return False

    def active_count(self) -> int:
        alive = [
            cid for cid, (proc, _) in list(self._workers.items()) if proc.is_alive()
        ]
        for cid in list(self._workers.keys()):
            if cid not in alive:
                self._workers.pop(cid, None)
        return len(alive)

    def start_camera(self, camera_id: uuid.UUID) -> bool:
        """Spawn worker process for camera_id if not already active."""
        if self.is_running(camera_id):
            return False
        proc, stop_ev = spawn_camera_worker(camera_id)
        self._workers[camera_id] = (proc, stop_ev)
        logger.info("Started AI worker pid=%s for camera %s", proc.pid, camera_id)
        return True

    def stop_camera(self, camera_id: uuid.UUID) -> bool:
        """Gracefully terminate worker process for camera_id."""
        entry = self._workers.pop(camera_id, None)
        if entry is None:
            return False
        proc, stop_ev = entry
        stop_ev.set()
        proc.join(timeout=4.0)
        if proc.is_alive():
            proc.terminate()
            proc.join(timeout=2.0)
        logger.info("Stopped AI worker for camera %s", camera_id)
        return True

    def stop_all(self) -> None:
        """Stop all active camera worker processes on shutdown."""
        self._stop_watchdog = True
        for cid in list(self._workers.keys()):
            self.stop_camera(cid)

    async def start_watchdog(self) -> None:
        """Start periodic heartbeat checker marking cameras offline after 3 missed beats (15s)."""
        self._stop_watchdog = False
        if self._watchdog_task is None or self._watchdog_task.done():
            self._watchdog_task = asyncio.create_task(self._watchdog_loop())

    async def stop_watchdog(self) -> None:
        self._stop_watchdog = True
        if self._watchdog_task is not None:
            self._watchdog_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._watchdog_task

    async def _watchdog_loop(self) -> None:
        bus = get_event_bus()
        while not self._stop_watchdog:
            try:
                await asyncio.sleep(5.0)
                cutoff = datetime.now(UTC) - timedelta(seconds=15)
                async with AsyncSessionLocal() as db:
                    rows = (
                        (
                            await db.execute(
                                select(Camera).where(
                                    Camera.status == CameraStatus.ONLINE
                                )
                            )
                        )
                        .scalars()
                        .all()
                    )
                    for cam in rows:
                        if cam.last_heartbeat_at is not None:
                            hb = (
                                cam.last_heartbeat_at
                                if cam.last_heartbeat_at.tzinfo
                                else cam.last_heartbeat_at.replace(tzinfo=UTC)
                            )
                            if hb < cutoff:
                                cam.status = CameraStatus.OFFLINE
                                await db.commit()
                                await bus.publish(
                                    "camera.status",
                                    {
                                        "camera_id": str(cam.id),
                                        "name": cam.name,
                                        "status": "offline",
                                        "reason": "Missed 3 consecutive heartbeats",
                                    },
                                )
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Heartbeat watchdog iteration failed")


worker_manager = WorkerProcessManager()
