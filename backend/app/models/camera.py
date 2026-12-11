"""Camera ORM model and signal/source enums."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDTimestampMixin
from app.db.types import JSONBType


class CameraSourceType(StrEnum):
    """Supported video source types."""

    FILE = "file"
    RTSP = "rtsp"
    WEBCAM = "webcam"


class CameraStatus(StrEnum):
    """Operational state of a camera worker."""

    ONLINE = "online"
    OFFLINE = "offline"
    ERROR = "error"
    STOPPED = "stopped"


class SignalMode(StrEnum):
    """Traffic signal detection mode."""

    AUTO_DETECT = "auto_detect"
    MANUAL_ROI = "manual_roi"
    EXTERNAL = "external"
    TIMER = "timer"


class Camera(UUIDTimestampMixin, Base):
    """Traffic surveillance camera configuration and calibration."""

    __tablename__ = "cameras"

    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    location_name: Mapped[str] = mapped_column(String(255), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_type: Mapped[CameraSourceType] = mapped_column(
        SAEnum(
            CameraSourceType,
            name="camera_source_type",
            values_callable=lambda x: [e.value for e in x],
        ),
        default=CameraSourceType.RTSP,
        nullable=False,
    )
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    resolution: Mapped[str] = mapped_column(
        String(32), default="1280x720", nullable=False
    )
    fps: Mapped[int] = mapped_column(Integer, default=25, nullable=False)
    status: Mapped[CameraStatus] = mapped_column(
        SAEnum(
            CameraStatus,
            name="camera_status",
            values_callable=lambda x: [e.value for e in x],
        ),
        default=CameraStatus.STOPPED,
        nullable=False,
        index=True,
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    signal_mode: Mapped[SignalMode] = mapped_column(
        SAEnum(
            SignalMode,
            name="signal_mode",
            values_callable=lambda x: [e.value for e in x],
        ),
        default=SignalMode.AUTO_DETECT,
        nullable=False,
    )
    signal_timer_config: Mapped[dict[str, Any]] = mapped_column(
        JSONBType(), default=dict, nullable=False
    )
    calibration: Mapped[dict[str, Any]] = mapped_column(
        JSONBType(), default=dict, nullable=False
    )
    enabled_rules: Mapped[dict[str, Any]] = mapped_column(
        JSONBType(), default=dict, nullable=False
    )
    rule_thresholds: Mapped[dict[str, Any]] = mapped_column(
        JSONBType(), default=dict, nullable=False
    )
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
