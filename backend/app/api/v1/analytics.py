"""Traffic analytics endpoints: summary KPIs, timeseries, volume, heatmap, hotspots."""

import uuid
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.camera import Camera, CameraStatus
from app.models.stats import TrafficStat
from app.models.user import User
from app.models.vehicle import Vehicle
from app.models.violation import Violation, ViolationStatus
from app.schemas.analytics import (
    AnalyticsSummary,
    CameraHotspotItem,
    HeatmapCell,
    TimeseriesPoint,
    TopOffenderItem,
    TrafficVolumePoint,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])
ViewerDep = Depends(get_current_user)


def _to_local(dt: datetime, tz: ZoneInfo) -> datetime:
    aware = dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    return aware.astimezone(tz)


@router.get(
    "/summary", response_model=AnalyticsSummary, summary="Dashboard KPI summary"
)
async def analytics_summary(
    camera_id: uuid.UUID | None = None,
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnalyticsSummary:
    tz = ZoneInfo(settings.timezone)
    now_local = datetime.now(tz)
    today_start_utc = now_local.replace(
        hour=0, minute=0, second=0, microsecond=0
    ).astimezone(UTC)
    yesterday_start_utc = (
        (now_local - timedelta(days=1))
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .astimezone(UTC)
    )
    week_start_utc = (now_local - timedelta(days=7)).astimezone(UTC)
    month_start_utc = (now_local - timedelta(days=30)).astimezone(UTC)

    stmt = select(Violation).where(Violation.detected_at >= month_start_utc)
    if camera_id is not None:
        stmt = stmt.where(Violation.camera_id == camera_id)
    violations = (await db.execute(stmt)).scalars().all()

    total_today = 0
    total_yesterday = 0
    total_week = 0
    total_month = len(violations)
    pending_reviews = 0
    by_type: Counter[str] = Counter()
    by_cam_counts: Counter[uuid.UUID] = Counter()

    for v in violations:
        det = (
            v.detected_at if v.detected_at.tzinfo else v.detected_at.replace(tzinfo=UTC)
        )
        if det >= today_start_utc:
            total_today += 1
        elif det >= yesterday_start_utc:
            total_yesterday += 1
        if det >= week_start_utc:
            total_week += 1
        if v.status == ViolationStatus.PENDING_REVIEW:
            pending_reviews += 1
        by_type[v.violation_code] += 1
        by_cam_counts[v.camera_id] += 1

    pct_change = (
        round(((total_today - total_yesterday) / total_yesterday) * 100.0, 1)
        if total_yesterday > 0
        else (100.0 if total_today > 0 else 0.0)
    )

    cams = (await db.execute(select(Camera))).scalars().all()
    cam_map = {c.id: c.name for c in cams}
    active_cameras = sum(1 for c in cams if c.status == CameraStatus.ONLINE)

    stats_stmt = select(TrafficStat).where(TrafficStat.bucket_start >= today_start_utc)
    if camera_id is not None:
        stats_stmt = stats_stmt.where(TrafficStat.camera_id == camera_id)
    stats_rows = (await db.execute(stats_stmt)).scalars().all()
    vehicles_today = sum(
        sum(int(val) for val in (row.vehicle_counts or {}).values())
        for row in stats_rows
    )

    by_camera = [
        {"camera_id": str(cid), "camera_name": cam_map.get(cid, str(cid)), "count": cnt}
        for cid, cnt in by_cam_counts.most_common()
    ]

    return AnalyticsSummary(
        total_today=total_today,
        total_yesterday=total_yesterday,
        pct_change_vs_yesterday=pct_change,
        total_week=total_week,
        total_month=total_month,
        pending_reviews=pending_reviews,
        vehicles_counted_today=vehicles_today,
        active_cameras=active_cameras,
        total_cameras=len(cams),
        by_type=dict(by_type),
        by_camera=by_camera,
    )


@router.get(
    "/violations-timeseries",
    response_model=list[TimeseriesPoint],
    summary="Violations over time",
)
async def violations_timeseries(
    interval: Literal["hour", "day"] = "day",
    camera_id: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[TimeseriesPoint]:
    tz = ZoneInfo(settings.timezone)
    start = date_from or (datetime.now(UTC) - timedelta(days=14))
    stmt = select(Violation).where(Violation.detected_at >= start)
    if date_to is not None:
        stmt = stmt.where(Violation.detected_at <= date_to)
    if camera_id is not None:
        stmt = stmt.where(Violation.camera_id == camera_id)
    rows = (await db.execute(stmt)).scalars().all()

    buckets: dict[str, Counter[str]] = defaultdict(Counter)
    for v in rows:
        loc = _to_local(v.detected_at, tz)
        key = (
            loc.strftime("%Y-%m-%d %H:00")
            if interval == "hour"
            else loc.strftime("%Y-%m-%d")
        )
        buckets[key][v.violation_code] += 1

    return [
        TimeseriesPoint(bucket=k, total=sum(c.values()), by_type=dict(c))
        for k, c in sorted(buckets.items())
    ]


@router.get(
    "/traffic-volume",
    response_model=list[TrafficVolumePoint],
    summary="Traffic volume & congestion buckets",
)
async def traffic_volume(
    camera_id: uuid.UUID | None = None,
    hours: int = Query(default=24, ge=1, le=720),
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> list[TrafficVolumePoint]:
    cutoff = datetime.now(UTC) - timedelta(hours=hours)
    stmt = select(TrafficStat).where(TrafficStat.bucket_start >= cutoff)
    if camera_id is not None:
        stmt = stmt.where(TrafficStat.camera_id == camera_id)
    rows = (
        (await db.execute(stmt.order_by(TrafficStat.bucket_start.asc())))
        .scalars()
        .all()
    )
    return [
        TrafficVolumePoint(
            bucket=r.bucket_start,
            total_vehicles=sum(int(v) for v in (r.vehicle_counts or {}).values()),
            vehicle_counts={
                str(k): int(v) for k, v in (r.vehicle_counts or {}).items()
            },
            avg_speed=r.avg_speed,
            congestion_level=r.congestion_level,
        )
        for r in rows
    ]


@router.get(
    "/heatmap", response_model=list[HeatmapCell], summary="Hour x weekday heatmap"
)
async def violations_heatmap(
    camera_id: uuid.UUID | None = None,
    days: int = Query(default=30, ge=1, le=365),
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[HeatmapCell]:
    tz = ZoneInfo(settings.timezone)
    cutoff = datetime.now(UTC) - timedelta(days=days)
    stmt = select(Violation).where(Violation.detected_at >= cutoff)
    if camera_id is not None:
        stmt = stmt.where(Violation.camera_id == camera_id)
    rows = (await db.execute(stmt)).scalars().all()

    counts: Counter[tuple[int, int]] = Counter()
    for v in rows:
        loc = _to_local(v.detected_at, tz)
        counts[(loc.weekday(), loc.hour)] += 1

    return [
        HeatmapCell(day_of_week=dow, hour=hr, count=cnt)
        for (dow, hr), cnt in sorted(counts.items())
    ]


@router.get(
    "/top-offenders",
    response_model=list[TopOffenderItem],
    summary="Top repeat offenders",
)
async def top_offenders(
    limit: int = Query(default=10, ge=1, le=50),
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> list[TopOffenderItem]:
    rows = (
        (
            await db.execute(
                select(Vehicle)
                .where(Vehicle.plate_number.is_not(None))
                .order_by(Vehicle.total_violations.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return [
        TopOffenderItem(
            vehicle_id=v.id,
            plate_number=v.plate_number or "",
            vehicle_type=v.vehicle_type,
            total_violations=v.total_violations,
            last_seen_at=v.last_seen_at,
        )
        for v in rows
    ]


@router.get(
    "/hotspots",
    response_model=list[CameraHotspotItem],
    summary="Cameras ranked by violations",
)
async def hotspot_cameras(
    limit: int = Query(default=10, ge=1, le=50),
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> list[CameraHotspotItem]:
    cams = (await db.execute(select(Camera))).scalars().all()
    viols = (await db.execute(select(Violation.camera_id))).all()
    counts: Counter[uuid.UUID] = Counter(row[0] for row in viols)
    items = [
        CameraHotspotItem(
            camera_id=c.id,
            camera_name=c.name,
            location_name=c.location_name,
            latitude=c.latitude,
            longitude=c.longitude,
            violation_count=counts.get(c.id, 0),
        )
        for c in cams
    ]
    items.sort(key=lambda i: i.violation_count, reverse=True)
    return items[:limit]


@router.get("/vehicle-distribution", summary="Violations & counts by vehicle class")
async def vehicle_distribution(
    camera_id: uuid.UUID | None = None,
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, object]]:
    stmt = select(Violation.vehicle_type)
    if camera_id is not None:
        stmt = stmt.where(Violation.camera_id == camera_id)
    rows = (await db.execute(stmt)).all()
    counts = Counter(row[0] for row in rows)
    return [{"vehicle_type": vt, "count": cnt} for vt, cnt in counts.most_common()]
