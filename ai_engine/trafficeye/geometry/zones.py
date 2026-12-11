"""2D geometry utilities and typed camera calibration definitions."""

import math
from typing import Any

from pydantic import BaseModel, Field

Point2D = tuple[float, float]


class LaneConfig(BaseModel):
    """Calibrated traffic lane polygon and allowed travel direction."""

    name: str = "Lane 1"
    polygon: list[Point2D] = Field(default_factory=list)
    allowed_direction: Point2D = (0.0, 1.0)


class SpeedCalibration(BaseModel):
    """Two-line calibration for real-world speed estimation."""

    line_a: list[Point2D] = Field(default_factory=list)
    line_b: list[Point2D] = Field(default_factory=list)
    distance_meters: float = Field(default=10.0, gt=0.0)


class CameraCalibration(BaseModel):
    """Complete per-camera geometric calibration."""

    stop_line: list[Point2D] = Field(default_factory=list)
    red_light_zone: list[Point2D] = Field(default_factory=list)
    traffic_light_roi: list[float] | None = None
    count_line: list[Point2D] = Field(default_factory=list)
    no_helmet_zone: list[Point2D] = Field(default_factory=list)
    lanes: list[LaneConfig] = Field(default_factory=list)
    speed_calibration: SpeedCalibration | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "CameraCalibration":
        """Safely parse calibration dictionary from YAML or DB JSONB."""
        if not data:
            return cls()
        return cls.model_validate(data)


def point_in_polygon(point: Point2D, polygon: list[Point2D]) -> bool:
    """Return True if point (x, y) lies inside or on the edge of polygon using ray casting."""
    if len(polygon) < 3:
        return False

    x, y = point
    inside = False
    n = len(polygon)
    p1x, p1y = polygon[0]
    for i in range(1, n + 1):
        p2x, p2y = polygon[i % n]
        if min(p1y, p2y) < y <= max(p1y, p2y) and x <= max(p1x, p2x):
            if p1y != p2y:
                x_intersect = (y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
            else:
                x_intersect = p1x
            if p1x == p2x or x <= x_intersect:
                inside = not inside
        p1x, p1y = p2x, p2y
    return inside


def _ccw(a: Point2D, b: Point2D, c: Point2D) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(p: Point2D, q: Point2D, r: Point2D) -> bool:
    return min(p[0], r[0]) <= q[0] <= max(p[0], r[0]) and min(p[1], r[1]) <= q[1] <= max(p[1], r[1])


def segments_intersect(p1: Point2D, p2: Point2D, q1: Point2D, q2: Point2D) -> bool:
    """Return True if line segments (p1, p2) and (q1, q2) intersect."""
    d1 = _ccw(q1, q2, p1)
    d2 = _ccw(q1, q2, p2)
    d3 = _ccw(p1, p2, q1)
    d4 = _ccw(p1, p2, q2)

    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and (
        (d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)
    ):
        return True

    if d1 == 0 and _on_segment(q1, p1, q2):
        return True
    if d2 == 0 and _on_segment(q1, p2, q2):
        return True
    if d3 == 0 and _on_segment(p1, q1, p2):
        return True
    return bool(d4 == 0 and _on_segment(p1, q2, p2))


def polyline_crossing_sign(prev_pt: Point2D, curr_pt: Point2D, polyline: list[Point2D]) -> int:
    """Check if movement prev_pt -> curr_pt crosses a polyline.

    Returns:
        +1 if crossed in the positive cross-product side (left-to-right relative to segment),
        -1 if crossed in the opposite direction,
         0 if no crossing occurred.
    """
    if len(polyline) < 2:
        return 0
    for i in range(len(polyline) - 1):
        a = polyline[i]
        b = polyline[i + 1]
        if segments_intersect(prev_pt, curr_pt, a, b):
            side_prev = _ccw(a, b, prev_pt)
            side_curr = _ccw(a, b, curr_pt)
            if side_curr - side_prev > 0:
                return 1
            if side_curr - side_prev < 0:
                return -1
            return 1
    return 0


def angle_between_vectors(v1: Point2D, v2: Point2D) -> float:
    """Return angle in degrees [0, 180] between two 2D vectors."""
    mag1 = math.hypot(v1[0], v1[1])
    mag2 = math.hypot(v2[0], v2[1])
    if mag1 < 1e-9 or mag2 < 1e-9:
        return 0.0
    dot = v1[0] * v2[0] + v1[1] * v2[1]
    cos_theta = max(-1.0, min(1.0, dot / (mag1 * mag2)))
    return math.degrees(math.acos(cos_theta))


def smoothed_motion_vector(
    positions: list[Point2D],
    k: int = 10,
) -> tuple[Point2D, float]:
    """Compute smoothed displacement vector (dx, dy) and Euclidean magnitude over last k points."""
    if len(positions) < 2:
        return (0.0, 0.0), 0.0
    window = positions[-k:]
    half = max(1, len(window) // 2)
    start_x = sum(p[0] for p in window[:half]) / half
    start_y = sum(p[1] for p in window[:half]) / half
    end_pts = window[-half:]
    end_x = sum(p[0] for p in end_pts) / len(end_pts)
    end_y = sum(p[1] for p in end_pts) / len(end_pts)
    dx = end_x - start_x
    dy = end_y - start_y
    return (dx, dy), math.hypot(dx, dy)
