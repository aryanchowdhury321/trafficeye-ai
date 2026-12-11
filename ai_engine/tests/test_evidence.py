"""Unit tests for EvidenceBuilder (snapshots, crops, async clip, SHA-256) & LocalStorage."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from trafficeye.evidence.evidence_builder import EvidenceBuilder
from trafficeye.geometry.zones import CameraCalibration
from trafficeye.pipeline.ring_buffer import TimestampedFrame
from trafficeye.tracking.base import Track
from trafficeye.violations.base_rule import ViolationCandidate


def test_evidence_builder_creates_hashed_bundle_and_clip(tmp_path: Path) -> None:
    ev_dir = tmp_path / "evidence"
    builder = EvidenceBuilder(
        output_dir=ev_dir,
        save_video_clip=True,
        post_event_seconds=0.3,
        blur_bystanders=True,
    )

    t0 = datetime(2026, 12, 6, 14, 32, 5, tzinfo=UTC)
    frame = np.full((360, 640, 3), 80, dtype=np.uint8)
    ring = [TimestampedFrame(i, t0, frame.copy(), frame.copy()) for i in range(5)]
    track = Track(
        track_id=42,
        class_id=2,
        class_name="car",
        bbox=(200.0, 140.0, 340.0, 260.0),
        confidence=0.92,
        best_plate="MH12AB1234",
        best_plate_confidence=0.91,
    )
    cand = ViolationCandidate(
        violation_code="RED_LIGHT",
        track_id=42,
        vehicle_type="car",
        confidence=0.92,
        reason="Crossed stop line while signal RED",
        detected_at=t0,
        signal_state="RED",
        plate_number="MH12AB1234",
        plate_confidence=0.91,
    )
    plate_crop = np.full((40, 120, 3), 220, dtype=np.uint8)

    vid, artifacts = builder.create_evidence(
        camera_id="cam-1",
        camera_name="Test Cam",
        candidate=cand,
        track=track,
        original_frame=frame,
        process_frame=frame,
        calibration=CameraCalibration(),
        ring_frames=ring,
        fps=10.0,
        best_plate_crop=plate_crop,
    )
    for _ in range(6):
        builder.feed_post_frame(frame)
    clips = builder.close()

    assert len(artifacts) == 4  # annotated, original, vehicle_crop, plate_crop
    assert len(clips) == 1
    clip_art = clips[0]
    assert clip_art.path.exists()
    assert clip_art.sha256 == hashlib.sha256(clip_art.path.read_bytes()).hexdigest()

    meta_path = ev_dir / "cam-1" / "2026" / "12" / "06" / vid / "metadata.json"
    assert meta_path.exists()
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert len(meta["files"]) == 5
