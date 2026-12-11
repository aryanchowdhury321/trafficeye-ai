"""Analytics response schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel


class AnalyticsSummary(BaseModel):
    """Overview KPI metrics for dashboard header cards."""

    total_today: int
    total_yesterday: int
    pct_change_vs_yesterday: float
    total_week: int
    total_month: int
    pending_reviews: int
    vehicles_counted_today: int
    active_cameras: int
    total_cameras: int
    by_type: dict[str, int]
    by_camera: list[dict[str, object]]


class TimeseriesPoint(BaseModel):
    """Single bucket in a violations or traffic volume timeseries."""

    bucket: str
    total: int
    by_type: dict[str, int] = {}


class TrafficVolumePoint(BaseModel):
    """Traffic flow bucket with congestion level and average speed."""

    bucket: datetime
    total_vehicles: int
    vehicle_counts: dict[str, int]
    avg_speed: float | None
    congestion_level: str


class HeatmapCell(BaseModel):
    """Hour-of-day x day-of-week violation count cell."""

    day_of_week: int  # 0=Mon .. 6=Sun
    hour: int  # 0..23
    count: int


class TopOffenderItem(BaseModel):
    """Repeat offender plate summary."""

    vehicle_id: uuid.UUID
    plate_number: str
    vehicle_type: str
    total_violations: int
    last_seen_at: datetime


class CameraHotspotItem(BaseModel):
    """Camera ranked by violation count."""

    camera_id: uuid.UUID
    camera_name: str
    location_name: str
    latitude: float | None
    longitude: float | None
    violation_count: int
