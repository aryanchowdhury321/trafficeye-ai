"""Standalone worker supervisor process for docker-compose `worker` service."""

import asyncio
import logging
import signal

from sqlalchemy import select

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.session import AsyncSessionLocal
from app.models.camera import Camera, CameraStatus
from app.workers.manager import WorkerProcessManager

logger = logging.getLogger(__name__)


async def main_loop() -> None:
    """Keep enabled online cameras running under the standalone worker supervisor."""
    settings = get_settings()
    setup_logging(settings.log_level)
    manager = WorkerProcessManager()
    stop_flag = False

    def _handle_stop(_sig: int, _frame: object) -> None:
        nonlocal stop_flag
        stop_flag = True

    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)

    logger.info("TrafficEye standalone worker supervisor started")
    try:
        while not stop_flag:
            async with AsyncSessionLocal() as db:
                cams = (
                    (
                        await db.execute(
                            select(Camera).where(
                                Camera.is_enabled.is_(True),
                                Camera.status == CameraStatus.ONLINE,
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                for cam in cams:
                    if not manager.is_running(cam.id):
                        manager.start_camera(cam.id)
            await asyncio.sleep(5.0)
    finally:
        manager.stop_all()


if __name__ == "__main__":
    asyncio.run(main_loop())
