"""Unit tests for TrafficLightStateEstimator across HSV, smoothing, timer, and external modes."""

from datetime import UTC, datetime, timedelta

import cv2
import numpy as np

from trafficeye.traffic_light.light_state import (
    SignalState,
    TrafficLightStateEstimator,
    classify_signal_crop,
)


def _synthetic_signal_crop(active_lamp: str) -> np.ndarray:
    img = np.full((90, 30, 3), 15, dtype=np.uint8)
    if active_lamp == "RED":
        cv2.circle(img, (15, 15), 9, (0, 0, 255), -1)
    elif active_lamp == "YELLOW":
        cv2.circle(img, (15, 45), 9, (0, 230, 255), -1)
    elif active_lamp == "GREEN":
        cv2.circle(img, (15, 75), 9, (0, 255, 0), -1)
    return img


def test_hsv_signal_crop_classifier() -> None:
    assert classify_signal_crop(_synthetic_signal_crop("RED")) == SignalState.RED
    assert classify_signal_crop(_synthetic_signal_crop("YELLOW")) == SignalState.YELLOW
    assert classify_signal_crop(_synthetic_signal_crop("GREEN")) == SignalState.GREEN
    assert classify_signal_crop(_synthetic_signal_crop("OFF")) == SignalState.UNKNOWN


def test_manual_roi_smoothing_and_red_duration() -> None:
    est = TrafficLightStateEstimator(mode="manual_roi", roi=[10, 10, 40, 100], smoothing_window=5)
    frame = np.zeros((150, 150, 3), dtype=np.uint8)
    frame[10:100, 10:40] = _synthetic_signal_crop("RED")

    t0 = datetime(2026, 12, 6, 10, 0, 0, tzinfo=UTC)
    assert est.update(frame, [], t0) == SignalState.RED
    assert est.red_duration_seconds(t0 + timedelta(seconds=2.5)) == 2.5


def test_timer_and_external_modes() -> None:
    t0 = datetime(2026, 12, 6, 10, 0, 0, tzinfo=UTC)
    est = TrafficLightStateEstimator(
        mode="timer",
        timer_config={"green_s": 10, "yellow_s": 2, "red_s": 10, "offset_s": 0},
    )
    frame = np.zeros((20, 20, 3), dtype=np.uint8)
    assert est.update(frame, [], t0) == SignalState.GREEN
    assert est.update(frame, [], t0 + timedelta(seconds=11)) == SignalState.YELLOW
    assert est.update(frame, [], t0 + timedelta(seconds=15)) == SignalState.RED

    ext = TrafficLightStateEstimator(mode="external")
    ext.set_external_state("RED")
    assert ext.update(frame, [], t0) == SignalState.RED
