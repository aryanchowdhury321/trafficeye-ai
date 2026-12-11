"""Unit tests for rider association and sliding-window helmet detection."""

import numpy as np

from trafficeye.detection.yolo_detector import Detection
from trafficeye.helmet.helmet_detector import HelmetDetector, HelmetObservation
from trafficeye.helmet.rider_association import associate_riders
from trafficeye.tracking.base import Track


def test_rider_association_driver_pillion_and_triple() -> None:
    moto = Track(
        track_id=7,
        class_id=3,
        class_name="motorcycle",
        bbox=(200.0, 220.0, 320.0, 350.0),
        confidence=0.9,
    )
    p_driver = Detection(
        bbox=(210.0, 150.0, 265.0, 310.0), class_id=0, class_name="person", confidence=0.88
    )
    p_pillion = Detection(
        bbox=(255.0, 155.0, 305.0, 295.0), class_id=0, class_name="person", confidence=0.82
    )
    p_bystander = Detection(
        bbox=(20.0, 150.0, 70.0, 310.0), class_id=0, class_name="person", confidence=0.90
    )

    groups = associate_riders([moto], [p_driver, p_pillion, p_bystander])
    assert 7 in groups
    assert groups[7].rider_count == 2
    assert groups[7].riders[0].role == "driver"
    assert groups[7].riders[1].role == "pillion"


def test_helmet_detector_sliding_window_6_of_10() -> None:
    detector = HelmetDetector(window_frames=10, min_hits=6, confidence=0.4)
    moto = Track(
        track_id=1, class_id=3, class_name="motorcycle", bbox=(100, 100, 180, 220), confidence=0.9
    )
    p1 = Detection(bbox=(110, 60, 160, 190), class_id=0, class_name="person", confidence=0.9)
    group = associate_riders([moto], [p1])[1]
    frame = np.zeros((300, 300, 3), dtype=np.uint8)

    # 5 hits < 6 -> not confirmed yet
    for _ in range(5):
        dec = detector.evaluate_group(
            frame,
            group,
            observations_override=[
                HelmetObservation("driver", (110, 60, 160, 110), "no_helmet", 0.85)
            ],
        )
        assert dec.confirmed_no_helmet is False

    # 6th hit -> confirmed no_helmet
    dec6 = detector.evaluate_group(
        frame,
        group,
        observations_override=[HelmetObservation("driver", (110, 60, 160, 110), "no_helmet", 0.85)],
    )
    assert dec6.confirmed_no_helmet is True
    assert dec6.offending_role == "driver"
