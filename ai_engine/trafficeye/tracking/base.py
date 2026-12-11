"""BaseTracker interface and Track state representation."""

from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import numpy as np

from trafficeye.detection.yolo_detector import Detection


@dataclass
class Track:
    """Persistent tracked object across frames with rule memory and plate readings."""

    track_id: int
    class_id: int
    class_name: str
    bbox: tuple[float, float, float, float]
    confidence: float
    center_history: deque[tuple[float, float, datetime]] = field(
        default_factory=lambda: deque(maxlen=60)
    )
    first_seen: datetime = field(default_factory=lambda: datetime.now(UTC))
    last_seen: datetime = field(default_factory=lambda: datetime.now(UTC))
    age: int = 1
    hits: int = 1
    time_since_update: int = 0
    state: dict[str, Any] = field(default_factory=dict)
    plate_readings: list[tuple[str, float]] = field(default_factory=list)
    best_plate: str | None = None
    best_plate_confidence: float = 0.0

    @property
    def center(self) -> tuple[float, float]:
        """Return (cx, cy) of current bounding box."""
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

    @property
    def bottom_center(self) -> tuple[float, float]:
        """Return (cx, y2) ground-contact point for road geometry checks."""
        x1, _, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, y2)


def compute_iou(
    box_a: tuple[float, float, float, float],
    box_b: tuple[float, float, float, float],
) -> float:
    """Compute Intersection-over-Union between two xyxy boxes."""
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b

    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2)
    iy2 = min(ay2, by2)
    iw = max(0.0, ix2 - ix1)
    ih = max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 1e-9 else 0.0


class BaseTracker(ABC):
    """Common multi-object tracker interface."""

    @abstractmethod
    def update(
        self,
        detections: list[Detection],
        frame: np.ndarray | None = None,
        timestamp: datetime | None = None,
    ) -> list[Track]:
        """Associate detections with existing tracks and return active tracks."""
