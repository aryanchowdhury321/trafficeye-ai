"""Traffic statistics and camera health log ORM models."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow
from app.db.types import GUID, JSONBType


class TrafficStat(Base):
    """1-minute aggregated traffic counts, speed, and congestion level per camera."""

    __tablename__ = "traffic_stats"
    __table_args__ = (
        Index("ix_traffic_stats_camera_bucket", "camera_id", "bucket_start"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    camera_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    bucket_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    vehicle_counts: Mapped[dict[str, Any]] = mapped_column(
        JSONBType(), default=dict, nullable=False
    )
    direction_counts: Mapped[dict[str, Any]] = mapped_column(
        JSONBType(), default=dict, nullable=False
    )
    avg_speed: Mapped[float | None] = mapped_column(Float, nullable=True)
    congestion_level: Mapped[str] = mapped_column(
        String(24), default="Low", nullable=False
    )


class CameraHealthLog(Base):
    """Periodic worker performance and heartbeat log."""

    __tablename__ = "camera_health_logs"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    camera_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    fps: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    dropped_frames: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
