"""Traffic signal state classification using HSV masking, lamp position, or timer/external."""

from collections import Counter, deque
from datetime import datetime
from enum import StrEnum
from typing import Any

import cv2
import numpy as np

from trafficeye.detection.yolo_detector import Detection
from trafficeye.tracking.base import compute_iou


class SignalState(StrEnum):
    """Traffic signal lamp state."""

    RED = "RED"
    YELLOW = "YELLOW"
    GREEN = "GREEN"
    UNKNOWN = "UNKNOWN"


def classify_signal_crop(crop: np.ndarray, min_brightness: int = 90) -> SignalState:
    """Classify a BGR crop of a vertical traffic light head into RED, YELLOW, GREEN, or UNKNOWN."""
    if crop is None or crop.size == 0 or crop.shape[0] < 6 or crop.shape[1] < 4:
        return SignalState.UNKNOWN

    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    h_img, w_img = crop.shape[:2]

    # Mask bright saturated regions
    sat_mask = hsv[:, :, 1] >= 70
    val_mask = hsv[:, :, 2] >= min_brightness
    active = sat_mask & val_mask

    h_chan = hsv[:, :, 0]
    v_chan = hsv[:, :, 2].astype(np.float32)

    red_mask = active & ((h_chan <= 10) | (h_chan >= 165))
    yellow_mask = active & (h_chan >= 14) & (h_chan <= 35)
    green_mask = active & (h_chan >= 36) & (h_chan <= 95)

    # Weight by vertical lamp position (top=red, middle=yellow, bottom=green)
    top_third = slice(0, max(1, h_img // 3))
    mid_third = slice(max(1, h_img // 3), max(2, (2 * h_img) // 3))
    bot_third = slice(max(2, (2 * h_img) // 3), h_img)

    red_score = float(np.sum(v_chan[red_mask])) + 0.5 * float(
        np.sum(v_chan[top_third][red_mask[top_third]])
    )
    yellow_score = float(np.sum(v_chan[yellow_mask])) + 0.5 * float(
        np.sum(v_chan[mid_third][yellow_mask[mid_third]])
    )
    green_score = float(np.sum(v_chan[green_mask])) + 0.5 * float(
        np.sum(v_chan[bot_third][green_mask[bot_third]])
    )

    scores = {
        SignalState.RED: red_score,
        SignalState.YELLOW: yellow_score,
        SignalState.GREEN: green_score,
    }
    best_state = max(scores, key=lambda k: scores[k])
    min_required = float(min_brightness) * max(2.0, (h_img * w_img) * 0.015)
    if scores[best_state] < min_required:
        return SignalState.UNKNOWN
    return best_state


class TrafficLightStateEstimator:
    """Estimates and smooths the active traffic light state across 3+ configurable modes."""

    def __init__(
        self,
        *,
        mode: str = "auto_detect",
        roi: list[float] | None = None,
        smoothing_window: int = 5,
        min_brightness: int = 90,
        timer_config: dict[str, Any] | None = None,
    ) -> None:
        self.mode = mode.lower()
        self.roi = roi
        self.min_brightness = min_brightness
        self.timer_config = timer_config or {
            "red_s": 60,
            "green_s": 45,
            "yellow_s": 5,
            "offset_s": 0,
        }
        self._window: deque[SignalState] = deque(maxlen=max(1, smoothing_window))
        self._external_state: SignalState = SignalState.UNKNOWN
        self._current_state: SignalState = SignalState.UNKNOWN
        self._red_since: datetime | None = None
        self._start_ts: datetime | None = None

    def set_external_state(self, state: str | SignalState) -> SignalState:
        """Update signal state from an external controller API call."""
        parsed = SignalState(str(state).upper())
        self._external_state = parsed
        return parsed

    def _timer_state(self, ts: datetime) -> SignalState:
        if self._start_ts is None:
            self._start_ts = ts
        red_s = max(1.0, float(self.timer_config.get("red_s", 60)))
        green_s = max(1.0, float(self.timer_config.get("green_s", 45)))
        yellow_s = max(1.0, float(self.timer_config.get("yellow_s", 5)))
        offset_s = float(self.timer_config.get("offset_s", 0))
        cycle = green_s + yellow_s + red_s
        elapsed = (ts - self._start_ts).total_seconds() + offset_s
        pos = elapsed % cycle
        if pos < green_s:
            return SignalState.GREEN
        if pos < green_s + yellow_s:
            return SignalState.YELLOW
        return SignalState.RED

    def _pick_roi_or_detection(
        self,
        frame: np.ndarray,
        detections: list[Detection],
    ) -> np.ndarray | None:
        h, w = frame.shape[:2]
        roi_box = (
            (self.roi[0], self.roi[1], self.roi[2], self.roi[3])
            if self.roi and len(self.roi) == 4
            else None
        )

        if self.mode == "manual_roi":
            if roi_box is None:
                return None
            x1, y1, x2, y2 = [int(v) for v in roi_box]
            return frame[max(0, y1) : min(h, y2), max(0, x1) : min(w, x2)]

        tl_dets = [d for d in detections if d.class_name == "traffic_light"]
        if tl_dets:
            if roi_box is not None:
                best = max(tl_dets, key=lambda d: (compute_iou(d.bbox, roi_box), d.confidence))
            else:
                best = max(tl_dets, key=lambda d: d.confidence)
            x1, y1, x2, y2 = [int(v) for v in best.bbox]
            return frame[max(0, y1) : min(h, y2), max(0, x1) : min(w, x2)]

        if roi_box is not None:
            x1, y1, x2, y2 = [int(v) for v in roi_box]
            return frame[max(0, y1) : min(h, y2), max(0, x1) : min(w, x2)]
        return None

    def update(
        self,
        frame: np.ndarray,
        detections: list[Detection],
        timestamp: datetime,
    ) -> SignalState:
        """Compute smoothed signal state and update red-phase duration tracking."""
        if self.mode == "external":
            raw_state = self._external_state
            smoothed = raw_state
        elif self.mode == "timer":
            raw_state = self._timer_state(timestamp)
            smoothed = raw_state
        else:
            crop = self._pick_roi_or_detection(frame, detections)
            raw_state = (
                classify_signal_crop(crop, min_brightness=self.min_brightness)
                if crop is not None
                else SignalState.UNKNOWN
            )
            self._window.append(raw_state)
            non_unknown = [s for s in self._window if s != SignalState.UNKNOWN]
            if non_unknown:
                smoothed = Counter(non_unknown).most_common(1)[0][0]
            else:
                smoothed = SignalState.UNKNOWN

        if smoothed == SignalState.RED:
            if self._red_since is None:
                self._red_since = timestamp
        else:
            self._red_since = None

        self._current_state = smoothed
        return smoothed

    @property
    def current_state(self) -> SignalState:
        """Latest estimated signal state."""
        return self._current_state

    def red_duration_seconds(self, now: datetime) -> float:
        """Seconds elapsed since the signal transitioned to RED (0.0 if not RED)."""
        if self._current_state != SignalState.RED or self._red_since is None:
            return 0.0
        return max(0.0, (now - self._red_since).total_seconds())
