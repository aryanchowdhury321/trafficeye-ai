"""BaseViolationRule interface, FrameContext, and ViolationCandidate."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import numpy as np

from trafficeye.detection.yolo_detector import Detection
from trafficeye.geometry.zones import CameraCalibration
from trafficeye.helmet.helmet_detector import HelmetDetector
from trafficeye.helmet.rider_association import RiderGroup
from trafficeye.tracking.base import Track


@dataclass(slots=True)
class ViolationCandidate:
    """Detected violation emitted by a rule prior to deduplication and evidence capture."""

    violation_code: str
    track_id: int
    vehicle_type: str
    confidence: float
    reason: str
    detected_at: datetime
    signal_state: str
    plate_number: str | None = None
    plate_confidence: float | None = None
    details: dict[str, Any] = field(default_factory=dict)
    highlight_boxes: list[tuple[float, float, float, float]] = field(default_factory=list)


@dataclass
class FrameContext:
    """Shared per-frame context passed to every violation rule."""

    frame: np.ndarray
    original_frame: np.ndarray
    frame_index: int
    timestamp: datetime
    calibration: CameraCalibration
    signal_state: str
    signal_red_duration_s: float
    detections: list[Detection]
    tracks: list[Track]
    rider_groups: dict[int, RiderGroup]
    helmet_detector: HelmetDetector | None = None
    config: dict[str, Any] = field(default_factory=dict)


class BaseViolationRule(ABC):
    """Abstract plugin interface for all traffic violation rules."""

    code: str = ""
    name: str = ""
    default_enabled: bool = False

    def __init__(self, thresholds: dict[str, Any] | None = None) -> None:
        self.thresholds = thresholds or {}

    @abstractmethod
    def evaluate(self, track: Track, ctx: FrameContext) -> ViolationCandidate | None:
        """Evaluate a single tracked object against this rule in the current frame context."""
