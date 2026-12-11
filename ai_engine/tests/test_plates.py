"""Unit tests for Indian licence plate normalization, confusion correction, and voting."""

import numpy as np

from trafficeye.plates.ocr import preprocess_plate_crop, split_two_line_plate
from trafficeye.plates.plate_detector import PlateDetector, compute_blur_variance
from trafficeye.plates.plate_voting import TrackPlateAccumulator
from trafficeye.plates.postprocess import postprocess_plate


def test_indian_plate_postprocessing_standard_and_bh() -> None:
    # Exact valid plates
    r1 = postprocess_plate("MH 12 AB 1234")
    assert r1.normalized == "MH12AB1234"
    assert r1.is_valid_format and r1.state_valid and r1.format_type == "IN_STANDARD"

    r2 = postprocess_plate("DL-3C-AF-0001")
    assert r2.normalized == "DL3CAF0001"
    assert r2.is_valid_format and r2.state_valid

    r3 = postprocess_plate("22BH1234AA")
    assert r3.normalized == "22BH1234AA"
    assert r3.is_valid_format and r3.format_type == "IN_BH"

    # Common OCR confusions fixed by slot
    r4 = postprocess_plate("MHI2ABIZ34")  # I->1, Z->2
    assert r4.normalized == "MH12AB1234"
    assert r4.is_valid_format and r4.state_valid

    r5 = postprocess_plate("KA05M81234")  # 8->B in series? wait KA05MB1234 -> KA05M81234
    assert r5.normalized == "KA05MB1234"
    assert r5.is_valid_format and r5.state_valid

    r6 = postprocess_plate("228H1234AA")  # 8->B in BH
    assert r6.normalized == "22BH1234AA"
    assert r6.is_valid_format and r6.format_type == "IN_BH"

    # Invalid state code flagged
    r7 = postprocess_plate("ZZ12AB1234")
    assert r7.is_valid_format is True
    assert r7.state_valid is False


def test_multi_frame_plate_voting_and_unreadable() -> None:
    acc = TrackPlateAccumulator(min_final_confidence=0.65)
    sharp_crop = np.full((60, 200, 3), 240, dtype=np.uint8)

    acc.add_reading("MH12AB1234", 0.90, sharp_crop)
    acc.add_reading("MH12AB1235", 0.50, sharp_crop)
    acc.add_reading("MH12AB1234", 0.92, sharp_crop)

    res = acc.vote()
    assert res.plate_text == "MH12AB1234"
    assert res.is_unreadable is False
    assert res.confidence >= 0.80
    assert res.best_crop is not None

    # Low confidence readings -> UNREADABLE
    low_acc = TrackPlateAccumulator(min_final_confidence=0.75)
    low_acc.add_reading("MH12AB1234", 0.35, sharp_crop)
    low_res = low_acc.vote()
    assert low_res.plate_text == "UNREADABLE"
    assert low_res.is_unreadable is True


def test_plate_preprocessing_blur_and_two_line_split() -> None:
    # Sharp text-like image vs flat blurry image
    flat = np.full((60, 180, 3), 120, dtype=np.uint8)
    assert compute_blur_variance(flat) < 1.0

    # Two-line synthetic plate with blank horizontal gap in the middle
    two_line = np.full((100, 160, 3), 255, dtype=np.uint8)
    two_line[15:38, 25:135] = 10
    two_line[62:85, 20:140] = 10
    parts = split_two_line_plate(two_line)
    assert len(parts) == 2

    prepped = preprocess_plate_crop(np.full((25, 80, 3), 180, dtype=np.uint8))
    assert prepped.shape[1] >= 180
    assert PlateDetector(weights=None) is not None
