"""Camera, calibration, rules, signal state, and health schemas."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.camera import CameraSourceType, CameraStatus, SignalMode


class LaneSchema(BaseModel):
    """Calibrated lane polygon and directional vector."""

    name: str = "Lane 1"
    polygon: list[tuple[float, float]] = Field(default_factory=list)
    allowed_direction: tuple[float, float] = (0.0, 1.0)


class SpeedCalibrationSchema(BaseModel):
    """Two-line speed calibration geometry."""

    line_a: list[tuple[float, float]] = Field(default_factory=list)
    line_b: list[tuple[float, float]] = Field(default_factory=list)
    distance_meters: float = Field(default=10.0, gt=0.0)


class CameraCalibrationSchema(BaseModel):
    """Validated per-camera geometric calibration payload."""

    stop_line: list[tuple[float, float]] = Field(default_factory=list)
    red_light_zone: list[tuple[float, float]] = Field(default_factory=list)
    traffic_light_roi: list[float] | None = None
    count_line: list[tuple[float, float]] = Field(default_factory=list)
    no_helmet_zone: list[tuple[float, float]] = Field(default_factory=list)
    lanes: list[LaneSchema] = Field(default_factory=list)
    speed_calibration: SpeedCalibrationSchema | None = None


class CameraRulesUpdate(BaseModel):
    """Enabled rule toggles and per-camera threshold overrides."""

    enabled_rules: dict[str, bool] = Field(default_factory=dict)
    rule_thresholds: dict[str, Any] = Field(default_factory=dict)


class CameraCreate(BaseModel):
    """Create a camera source."""

    name: str = Field(min_length=2, max_length=150)
    location_name: str = Field(min_length=2, max_length=255)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    source_type: CameraSourceType = CameraSourceType.RTSP
    source_url: str = Field(min_length=1)
    resolution: str = "1280x720"
    fps: int = Field(default=25, ge=1, le=120)
    is_enabled: bool = True
    signal_mode: SignalMode = SignalMode.AUTO_DETECT
    signal_timer_config: dict[str, Any] = Field(
        default_factory=lambda: {
            "red_s": 60,
            "green_s": 45,
            "yellow_s": 5,
            "offset_s": 0,
        }
    )
    calibration: CameraCalibrationSchema = Field(
        default_factory=CameraCalibrationSchema
    )
    enabled_rules: dict[str, bool] = Field(
        default_factory=lambda: {
            "red_light": True,
            "wrong_way": True,
            "no_helmet": True,
        }
    )
    rule_thresholds: dict[str, Any] = Field(default_factory=dict)


class CameraUpdate(BaseModel):
    """Patch camera settings."""

    name: str | None = Field(default=None, min_length=2, max_length=150)
    location_name: str | None = Field(default=None, min_length=2, max_length=255)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    source_type: CameraSourceType | None = None
    source_url: str | None = None
    resolution: str | None = None
    fps: int | None = Field(default=None, ge=1, le=120)
    is_enabled: bool | None = None
    signal_mode: SignalMode | None = None
    signal_timer_config: dict[str, Any] | None = None


class CameraRead(BaseModel):
    """Public camera response (credentials masked)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    location_name: str
    latitude: float | None
    longitude: float | None
    source_type: CameraSourceType
    source_url_masked: str
    resolution: str
    fps: int
    status: CameraStatus
    is_enabled: bool
    signal_mode: SignalMode
    signal_timer_config: dict[str, Any]
    calibration: dict[str, Any]
    enabled_rules: dict[str, Any]
    rule_thresholds: dict[str, Any]
    last_heartbeat_at: datetime | None
    created_at: datetime
    updated_at: datetime


class SignalStateUpdate(BaseModel):
    """External signal controller override."""

    state: Literal["RED", "YELLOW", "GREEN", "UNKNOWN"]


class CameraHealthPoint(BaseModel):
    """Single camera worker health metric point."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    camera_id: uuid.UUID
    timestamp: datetime
    fps: float
    latency_ms: float
    dropped_frames: int
    status: str
    message: str | None
