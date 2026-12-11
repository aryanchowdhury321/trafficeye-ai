"""System health check endpoint."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.health import ComponentHealth, HealthResponse
from app.workers.manager import worker_manager

router = APIRouter(tags=["health"])


@router.get(
    "/health", response_model=HealthResponse, summary="Check API, DB, storage & workers"
)
async def health_check(
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Verify database connectivity, evidence storage directory accessibility, and worker status."""
    db_health = ComponentHealth(status="ok", detail="connected")
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - defensive
        db_health = ComponentHealth(status="error", detail=str(exc))

    storage_health = ComponentHealth(status="ok", detail=settings.evidence_storage)
    if settings.evidence_storage == "local":
        try:
            evidence_path = Path(settings.evidence_dir)
            evidence_path.mkdir(parents=True, exist_ok=True)
            storage_health = ComponentHealth(
                status="ok", detail=f"local:{evidence_path}"
            )
        except Exception as exc:  # pragma: no cover - defensive
            storage_health = ComponentHealth(status="error", detail=str(exc))

    active_workers = worker_manager.active_count()
    workers_health = ComponentHealth(
        status="ok", detail=f"supervisor ready ({active_workers} active)"
    )
    overall: Literal["healthy", "degraded", "unhealthy"] = "healthy"
    if db_health.status == "error" or storage_health.status == "error":
        overall = "unhealthy"

    return HealthResponse(
        status=overall,
        version=settings.app_version,
        timestamp=datetime.now(UTC),
        database=db_health,
        storage=storage_health,
        workers=workers_health,
    )
