"""Unit tests for VehicleCounter and pipeline smoke test on synthetic video."""

from pathlib import Path

import cv2
import numpy as np

from trafficeye.analytics.counters import VehicleCounter
from trafficeye.detection.yolo_detector import BaseDetector, Detection
from trafficeye.pipeline.pipeline import TrafficPipeline, load_pipeline_config
from trafficeye.tracking.base import Track


def test_vehicle_counter_counts_classes_and_line_crossings() -> None:
    counter = VehicleCounter(count_line=[(0.0, 200.0), (500.0, 200.0)])
    t = Track(track_id=1, class_id=2, class_name="car", bbox=(80, 160, 120, 195), confidence=0.9)
    t.center_history.append((100.0, 180.0, t.first_seen))
    counter.update([t])

    t.bbox = (80, 205, 120, 245)
    t.center_history.append((100.0, 225.0, t.last_seen))
    snap = counter.update([t])
    assert snap["total"] == 1
    assert snap["by_class"]["car"] == 1
    assert snap["line_in"] + snap["line_out"] == 1

    # Moving further after crossing must not double-count
    t.center_history.append((100.0, 260.0, t.last_seen))
    snap2 = counter.update([t])
    assert snap2["line_in"] + snap2["line_out"] == 1


class _ColorBlobDetector(BaseDetector):
    """Deterministic detector for synthetic colored vehicle rectangles in tests."""

    def detect(self, frame: np.ndarray) -> list[Detection]:
        # Detect bright cyan/blue rectangle representing a car
        mask = (frame[:, :, 0] > 180) & (frame[:, :, 2] < 80)
        ys, xs = np.where(mask)
        if len(xs) < 20:
            return []
        return [
            Detection(
                bbox=(float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())),
                class_id=2,
                class_name="car",
                confidence=0.95,
            )
        ]


def test_pipeline_runs_on_synthetic_video(tmp_path: Path) -> None:
    src_video = tmp_path / "synthetic_traffic.mp4"
    out_video = tmp_path / "annotated.mp4"

    writer = cv2.VideoWriter(str(src_video), cv2.VideoWriter_fourcc(*"mp4v"), 15.0, (640, 360))
    for idx in range(20):
        frame = np.full((360, 640, 3), 30, dtype=np.uint8)
        y_top = 40 + idx * 12
        cv2.rectangle(frame, (260, y_top), (340, y_top + 60), (230, 160, 20), -1)
        writer.write(frame)
    writer.release()

    cfg = load_pipeline_config()
    cfg["ingestion"]["process_width"] = 640
    cfg["ingestion"]["process_height"] = 360
    cfg["calibration"] = {"count_line": [[50, 180], [590, 180]]}

    pipeline = TrafficPipeline(cfg, detector=_ColorBlobDetector())
    summary = pipeline.run(str(src_video), save_output=out_video)

    assert summary["frames_processed"] == 20
    assert summary["errors"] == 0
    assert summary["counts"]["total"] == 1
    assert summary["counts"]["by_class"]["car"] == 1
    assert summary["counts"]["line_in"] + summary["counts"]["line_out"] == 1
    assert out_video.exists() and out_video.stat().st_size > 1000
