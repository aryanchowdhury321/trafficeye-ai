"""Daily evidence retention cleanup job preserving confirmed violations and challans."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.models.evidence import Evidence
from app.models.stats import CameraHealthLog
from app.models.violation import Violation, ViolationStatus
from app.storage.factory import get_storage_backend

logger = logging.getLogger(__name__)


async def run_retention_cleanup(
    db: AsyncSession,
    *,
    retention_days: int | None = None,
    settings: Settings | None = None,
) -> dict[str, int]:
    """Delete unconfirmed/rejected violation evidence older than retention_days."""
    cfg = settings or get_settings()
    days = retention_days if retention_days is not None else cfg.retention_days
    cutoff = datetime.now(UTC) - timedelta(days=max(1, days))
    storage = get_storage_backend(cfg)

    protected = {ViolationStatus.CONFIRMED, ViolationStatus.CHALLAN_ISSUED}
    old_viols = (
        (await db.execute(select(Violation).where(Violation.detected_at < cutoff)))
        .scalars()
        .all()
    )

    deleted_files = 0
    deleted_violations = 0
    for v in old_viols:
        if v.status in protected:
            continue
        evs = (
            (await db.execute(select(Evidence).where(Evidence.violation_id == v.id)))
            .scalars()
            .all()
        )
        for ev in evs:
            storage.delete(ev.storage_path)
            deleted_files += 1
        await db.delete(v)
        deleted_violations += 1

    old_health = (
        (
            await db.execute(
                select(CameraHealthLog).where(CameraHealthLog.timestamp < cutoff)
            )
        )
        .scalars()
        .all()
    )
    for row in old_health:
        await db.delete(row)

    await db.commit()
    logger.info(
        "Retention cleanup complete: removed %d violations, %d files, %d health logs",
        deleted_violations,
        deleted_files,
        len(old_health),
    )
    return {
        "deleted_violations": deleted_violations,
        "deleted_files": deleted_files,
        "deleted_health_logs": len(old_health),
    }
