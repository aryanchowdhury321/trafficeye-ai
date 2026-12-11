"""OpenCV frame annotation utilities for live view, CLI output, and evidence snapshots."""

from typing import Any

import cv2
import numpy as np

from trafficeye.geometry.zones import CameraCalibration
from trafficeye.tracking.base import Track

CLASS_COLORS: dict[str, tuple[int, int, int]] = {
    "car": (245, 165, 36),
    "motorcycle": (34, 197, 94),
    "bus": (239, 68, 68),
    "truck": (168, 85, 247),
    "bicycle": (14, 165, 233),
    "person": (200, 200, 200),
    "auto_rickshaw": (234, 179, 8),
    "traffic_light": (255, 255, 255),
}

SIGNAL_COLORS: dict[str, tuple[int, int, int]] = {
    "RED": (0, 0, 255),
    "YELLOW": (0, 215, 255),
    "GREEN": (0, 200, 0),
    "UNKNOWN": (140, 140, 140),
}


def draw_calibration_overlays(
    frame: np.ndarray,
    calibration: CameraCalibration,
) -> None:
    """Draw stop line, red-light zone, count line, traffic light ROI, and lane arrows."""
    if len(calibration.red_light_zone) >= 3:
        pts = np.array(calibration.red_light_zone, dtype=np.int32)
        overlay = frame.copy()
        cv2.fillPoly(overlay, [pts], (0, 0, 200))
        cv2.addWeighted(overlay, 0.14, frame, 0.86, 0, frame)
        cv2.polylines(frame, [pts], isClosed=True, color=(0, 80, 255), thickness=2)

    if len(calibration.stop_line) >= 2:
        pts = np.array(calibration.stop_line, dtype=np.int32)
        cv2.polylines(frame, [pts], isClosed=False, color=(0, 0, 255), thickness=3)
        cv2.putText(
            frame,
            "STOP LINE",
            (int(pts[0][0]), max(20, int(pts[0][1]) - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 0, 255),
            2,
        )

    if len(calibration.count_line) >= 2:
        pts = np.array(calibration.count_line, dtype=np.int32)
        cv2.polylines(frame, [pts], isClosed=False, color=(255, 200, 0), thickness=2)
        cv2.putText(
            frame,
            "COUNT LINE",
            (int(pts[0][0]), max(20, int(pts[0][1]) - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 200, 0),
            2,
        )

    if calibration.traffic_light_roi and len(calibration.traffic_light_roi) == 4:
        x1, y1, x2, y2 = [int(v) for v in calibration.traffic_light_roi]
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 255), 2)

    for lane in calibration.lanes:
        if len(lane.polygon) >= 3:
            pts = np.array(lane.polygon, dtype=np.int32)
            cv2.polylines(frame, [pts], isClosed=True, color=(80, 220, 120), thickness=1)
            cx = int(np.mean(pts[:, 0]))
            cy = int(np.mean(pts[:, 1]))
            dx, dy = lane.allowed_direction
            norm = float(np.hypot(dx, dy)) or 1.0
            tip = (int(cx + (dx / norm) * 40), int(cy + (dy / norm) * 40))
            cv2.arrowedLine(frame, (cx, cy), tip, (80, 220, 120), 2, tipLength=0.3)


def draw_tracks(
    frame: np.ndarray,
    tracks: list[Track],
    violating_ids: set[int] | None = None,
) -> None:
    """Draw tracked bounding boxes, IDs, class names, best plates, and motion trails."""
    violating = violating_ids or set()
    for track in tracks:
        x1, y1, x2, y2 = [int(v) for v in track.bbox]
        is_violating = track.track_id in violating
        color = (0, 0, 255) if is_violating else CLASS_COLORS.get(track.class_name, (0, 255, 0))
        thickness = 3 if is_violating else 2
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, thickness)

        label_parts = [f"#{track.track_id} {track.class_name} {track.confidence:.2f}"]
        if track.best_plate:
            label_parts.append(f"[{track.best_plate}]")
        label = " ".join(label_parts)

        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        ty = max(th + 6, y1)
        cv2.rectangle(frame, (x1, ty - th - 6), (x1 + tw + 6, ty), color, -1)
        cv2.putText(
            frame,
            label,
            (x1 + 3, ty - 4),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 0, 0) if not is_violating else (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

        if len(track.center_history) >= 2:
            trail = np.array([(int(p[0]), int(p[1])) for p in track.center_history], dtype=np.int32)
            cv2.polylines(frame, [trail], isClosed=False, color=color, thickness=2)


def draw_hud(
    frame: np.ndarray,
    *,
    camera_name: str,
    signal_state: str,
    fps: float,
    counts: dict[str, Any],
    timestamp_str: str,
) -> None:
    """Draw top-left telemetry HUD and signal state badge onto the frame."""
    _h, w = frame.shape[:2]
    cv2.rectangle(frame, (0, 0), (w, 36), (15, 23, 42), -1)
    total_count = counts.get("total", 0)
    line_in = counts.get("line_in", 0)
    line_out = counts.get("line_out", 0)
    hud_text = (
        f"{camera_name} | FPS: {fps:.1f} | Vehicles: {total_count} "
        f"(In:{line_in} Out:{line_out}) | {timestamp_str}"
    )
    cv2.putText(
        frame,
        hud_text,
        (12, 24),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (241, 245, 249),
        1,
        cv2.LINE_AA,
    )

    sig_color = SIGNAL_COLORS.get(signal_state.upper(), (140, 140, 140))
    cv2.rectangle(frame, (w - 150, 4), (w - 10, 32), sig_color, -1)
    cv2.putText(
        frame,
        f"SIG: {signal_state.upper()}",
        (w - 140, 23),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
