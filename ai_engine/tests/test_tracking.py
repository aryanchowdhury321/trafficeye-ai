"""Unit tests for ByteTrackTracker and DeepSortTracker."""

import numpy as np

from trafficeye.detection.yolo_detector import Detection
from trafficeye.tracking.bytetrack_tracker import ByteTrackTracker
from trafficeye.tracking.deepsort_tracker import DeepSortTracker


def test_bytetrack_persists_id_and_recovers_low_conf() -> None:
    tracker = ByteTrackTracker(high_thresh=0.5, low_thresh=0.15, max_age=3)
    det1 = [
        Detection(bbox=(100.0, 100.0, 160.0, 160.0), class_id=2, class_name="car", confidence=0.9)
    ]
    t1 = tracker.update(det1)
    assert len(t1) == 1
    tid = t1[0].track_id

    # Second frame has lower confidence; ByteTrack Stage 2 should keep same ID
    det2 = [
        Detection(bbox=(104.0, 108.0, 164.0, 168.0), class_id=2, class_name="car", confidence=0.25)
    ]
    t2 = tracker.update(det2)
    assert len(t2) == 1
    assert t2[0].track_id == tid

    # Missing for > max_age frames removes track
    for _ in range(5):
        tracker.update([])
    t3 = tracker.update(det1)
    assert t3[0].track_id != tid


def test_deepsort_tracks_with_appearance_frame() -> None:
    tracker = DeepSortTracker(min_hits=1, max_age=5)
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    frame[50:110, 50:110] = (0, 0, 220)  # Red car block

    det1 = [
        Detection(bbox=(50.0, 50.0, 110.0, 110.0), class_id=2, class_name="car", confidence=0.85)
    ]
    t1 = tracker.update(det1, frame=frame)
    assert len(t1) == 1
    tid = t1[0].track_id

    frame2 = np.zeros((240, 320, 3), dtype=np.uint8)
    frame2[55:115, 60:120] = (0, 0, 220)
    det2 = [
        Detection(bbox=(60.0, 55.0, 120.0, 115.0), class_id=2, class_name="car", confidence=0.88)
    ]
    t2 = tracker.update(det2, frame=frame2)
    assert len(t2) == 1
    assert t2[0].track_id == tid
