"""Core AI pipeline orchestrator tying ingestion, detection, tracking, plates, rules, and evidence."""

import logging
import signal
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import yaml

from trafficeye.analytics.counters import VehicleCounter
from trafficeye.analytics.speed_estimator import SpeedEstimator
from trafficeye.detection.class_map import VEHICLE_CLASSES, ClassMap
from trafficeye.detection.yolo_detector import BaseDetector, YOLODetector
from trafficeye.evidence.evidence_builder import EvidenceArtifact, EvidenceBuilder
from trafficeye.geometry.zones import CameraCalibration
from trafficeye.helmet.helmet_detector import HelmetDetector
from trafficeye.helmet.rider_association import associate_riders
from trafficeye.pipeline.frame_reader import FrameReader
from trafficeye.pipeline.ring_buffer import FrameRingBuffer, TimestampedFrame
from trafficeye.plates.ocr import PlateOCR
from trafficeye.plates.plate_detector import PlateDetector
from trafficeye.plates.plate_voting import TrackPlateAccumulator
from trafficeye.tracking.base import BaseTracker, Track
from trafficeye.tracking.bytetrack_tracker import ByteTrackTracker
from trafficeye.tracking.deepsort_tracker import DeepSortTracker
from trafficeye.traffic_light.light_state import TrafficLightStateEstimator
from trafficeye.utils.drawing import draw_calibration_overlays, draw_hud, draw_tracks
from trafficeye.utils.timing import StageTimer
from trafficeye.violations.base_rule import FrameContext, ViolationCandidate
from trafficeye.violations.dedup import ViolationDeduplicator
from trafficeye.violations.registry import default_rule_registry

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "default_pipeline.yaml"


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k] = _deep_merge(merged[k], v)
        else:
            merged[k] = v
    return merged


def load_pipeline_config(camera_config_path: str | Path | None = None) -> dict[str, Any]:
    """Load default_pipeline.yaml merged with optional per-camera YAML overrides."""
    with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as fh:
        cfg: dict[str, Any] = yaml.safe_load(fh) or {}
    if camera_config_path:
        with open(camera_config_path, encoding="utf-8") as fh:
            cam_cfg: dict[str, Any] = yaml.safe_load(fh) or {}
        cfg = _deep_merge(cfg, cam_cfg)
    return cfg


def build_tracker(cfg: dict[str, Any]) -> BaseTracker:
    """Instantiate configured tracker backend (bytetrack or deepsort)."""
    tcfg = cfg.get("tracking", {})
    backend = str(tcfg.get("backend", "bytetrack")).lower()
    if backend == "deepsort":
        return DeepSortTracker(
            match_iou_thresh=float(tcfg.get("match_iou_thresh", 0.20)),
            max_age=int(tcfg.get("max_age", 35)),
            min_hits=int(tcfg.get("min_hits", 2)),
            history_size=int(tcfg.get("history_size", 60)),
        )
    return ByteTrackTracker(
        high_thresh=float(tcfg.get("high_thresh", 0.50)),
        low_thresh=float(tcfg.get("low_thresh", 0.15)),
        match_iou_thresh=float(tcfg.get("match_iou_thresh", 0.25)),
        max_age=int(tcfg.get("max_age", 30)),
        history_size=int(tcfg.get("history_size", 60)),
    )


class TrafficPipeline:
    """End-to-end video processing pipeline from ingestion to evidence generation."""

    def __init__(
        self,
        config: dict[str, Any],
        *,
        detector: BaseDetector | None = None,
        tracker: BaseTracker | None = None,
        helmet_detector: HelmetDetector | None = None,
        plate_detector: PlateDetector | None = None,
        plate_ocr: PlateOCR | None = None,
        evidence_builder: EvidenceBuilder | None = None,
    ) -> None:
        self.config = config
        self.camera_id = str(config.get("camera_id", "local-cam"))
        self.camera_name = str(config.get("camera_name", "TrafficEye Camera"))
        self.calibration = CameraCalibration.from_dict(config.get("calibration"))

        det_cfg = config.get("detection", {})
        if detector is not None:
            self.detector = detector
        else:
            class_map = ClassMap(det_cfg.get("class_map"))
            self.detector = YOLODetector(
                weights=det_cfg.get("weights", "ai_engine/weights/yolo11n.pt"),
                class_map=class_map,
                confidence=float(det_cfg.get("confidence", 0.35)),
                iou=float(det_cfg.get("iou", 0.50)),
                imgsz=int(det_cfg.get("imgsz", 640)),
                device=str(det_cfg.get("device", "auto")),
                half=bool(det_cfg.get("half", True)),
            )

        self.tracker = tracker or build_tracker(config)
        self.counter = VehicleCounter(self.calibration.count_line)
        self.speed_estimator = SpeedEstimator(self.calibration.speed_calibration)
        self.timer = StageTimer()

        tl_cfg = config.get("traffic_light", {})
        signal_mode = str(config.get("signal_mode") or tl_cfg.get("mode", "auto_detect"))
        timer_cfg = config.get("signal_timer_config") or tl_cfg.get("timer_cycle")
        self.signal_estimator = TrafficLightStateEstimator(
            mode=signal_mode,
            roi=self.calibration.traffic_light_roi,
            smoothing_window=int(tl_cfg.get("smoothing_window", 5)),
            min_brightness=int(tl_cfg.get("min_brightness", 90)),
            timer_config=timer_cfg,
        )

        helmet_cfg = config.get("helmet", {})
        self.helmet_detector = helmet_detector or HelmetDetector(
            weights=helmet_cfg.get("weights"),
            confidence=float(helmet_cfg.get("confidence", 0.40)),
            device=str(det_cfg.get("device", "auto")),
            window_frames=int(helmet_cfg.get("window_frames", 10)),
            min_hits=int(helmet_cfg.get("min_hits", 6)),
            check_pillion=bool(helmet_cfg.get("check_pillion", True)),
        )
        self.rider_overlap_thresh = float(helmet_cfg.get("rider_overlap_thresh", 0.15))

        plate_cfg = config.get("plates", {})
        self.plate_detector = plate_detector or PlateDetector(
            weights=plate_cfg.get("weights"),
            confidence=float(plate_cfg.get("confidence", 0.30)),
            device=str(det_cfg.get("device", "auto")),
            min_crop_width=int(plate_cfg.get("min_crop_width", 40)),
            min_crop_height=int(plate_cfg.get("min_crop_height", 14)),
            min_blur_variance=float(plate_cfg.get("min_blur_variance", 45.0)),
        )
        self.plate_ocr = plate_ocr or PlateOCR(
            lang="en",
            use_gpu=str(det_cfg.get("device", "cpu")).startswith("cuda"),
        )
        self.ocr_interval_frames = max(1, int(plate_cfg.get("ocr_interval_frames", 5)))
        self.plate_min_conf = float(plate_cfg.get("min_final_confidence", 0.65))
        self.plate_country = str(plate_cfg.get("country", "IN"))
        self._plate_votes: dict[int, TrackPlateAccumulator] = {}

        ing = config.get("ingestion", {})
        ev_cfg = config.get("evidence", {})
        self.evidence_builder = evidence_builder or EvidenceBuilder(
            output_dir=ev_cfg.get("output_dir", "evidence"),
            jpeg_quality=int(ev_cfg.get("jpeg_quality", 90)),
            save_video_clip=bool(ev_cfg.get("save_video_clip", True)),
            post_event_seconds=float(ing.get("post_event_seconds", 5.0)),
            blur_bystanders=bool(ev_cfg.get("blur_bystanders", False)),
        )

        rules_cfg = config.get("rules", {})
        enabled_rules = config.get("enabled_rules") or rules_cfg.get("enabled", {})
        thresholds = config.get("rule_thresholds") or rules_cfg.get("thresholds", {})
        self.rules = default_rule_registry().build_enabled(enabled_rules, thresholds)
        self.dedup = ViolationDeduplicator(
            cooldown_seconds=float(thresholds.get("dedup_cooldown_seconds", 120.0))
        )
        self._violating_track_ids: set[int] = set()
        self.violations: list[dict[str, Any]] = []
        self._stop_requested = False

    def request_stop(self) -> None:
        """Signal the pipeline to exit cleanly after the current frame."""
        self._stop_requested = True

    def _update_plate_for_track(self, track: Track, frame: np.ndarray, frame_idx: int) -> None:
        if track.class_name not in VEHICLE_CLASSES or track.class_name == "bicycle":
            return
        last_ocr_frame = int(track.state.get("last_ocr_frame", -999))
        if (frame_idx - last_ocr_frame) < self.ocr_interval_frames:
            return

        region = self.plate_detector.detect_in_vehicle(frame, track.bbox)
        if region is None or region.blur_score < self.plate_detector.min_blur_variance:
            return

        track.state["last_ocr_frame"] = frame_idx
        raw_txt, ocr_conf = self.plate_ocr.read_plate(region.crop)
        if not raw_txt:
            return

        acc = self._plate_votes.setdefault(
            track.track_id,
            TrackPlateAccumulator(
                min_final_confidence=self.plate_min_conf,
                country=self.plate_country,
            ),
        )
        acc.add_reading(raw_txt, ocr_conf, region.crop)
        vote = acc.vote()
        track.plate_readings.append((raw_txt, ocr_conf))
        track.best_plate = vote.plate_text
        track.best_plate_confidence = vote.confidence
        track.state["best_plate_crop"] = vote.best_crop
        track.state["plate_unreadable"] = vote.is_unreadable

    def process_frame(
        self,
        tf: TimestampedFrame,
        *,
        detections_override: list[Any] | None = None,
        ring_buffer: FrameRingBuffer | None = None,
        fps: float = 25.0,
        on_violation: Callable[[dict[str, Any], list[EvidenceArtifact]], None] | None = None,
    ) -> tuple[np.ndarray, list[Track], dict[str, Any], list[ViolationCandidate]]:
        """Process a single TimestampedFrame and return annotated image, tracks, counts, and alerts."""
        t0 = time.perf_counter()
        detections = (
            detections_override
            if detections_override is not None
            else self.detector.detect(tf.process_frame)
        )
        t1 = time.perf_counter()
        self.timer.record_stage("detection", (t1 - t0) * 1000.0)

        tracks = self.tracker.update(detections, tf.process_frame, tf.timestamp)
        t2 = time.perf_counter()
        self.timer.record_stage("tracking", (t2 - t1) * 1000.0)

        sig_state = self.signal_estimator.update(tf.process_frame, detections, tf.timestamp)
        red_duration_s = self.signal_estimator.red_duration_seconds(tf.timestamp)

        for track in tracks:
            self.speed_estimator.update(track)
            self._update_plate_for_track(track, tf.process_frame, tf.frame_index)

        t_ocr = time.perf_counter()
        self.timer.record_stage("ocr", (t_ocr - t2) * 1000.0)

        rider_groups = associate_riders(
            tracks, detections, overlap_thresh=self.rider_overlap_thresh
        )

        ctx = FrameContext(
            frame=tf.process_frame,
            original_frame=tf.original_frame,
            frame_index=tf.frame_index,
            timestamp=tf.timestamp,
            calibration=self.calibration,
            signal_state=sig_state.value,
            signal_red_duration_s=red_duration_s,
            detections=detections,
            tracks=tracks,
            rider_groups=rider_groups,
            helmet_detector=self.helmet_detector,
            config=self.config,
        )

        raw_candidates: list[ViolationCandidate] = []
        track_by_id = {t.track_id: t for t in tracks}
        for track in tracks:
            for rule in self.rules:
                cand = rule.evaluate(track, ctx)
                if cand is not None:
                    raw_candidates.append(cand)

        confirmed = self.dedup.filter(raw_candidates)
        t_rules = time.perf_counter()
        self.timer.record_stage("rules", (t_rules - t_ocr) * 1000.0)

        counts = self.counter.update(tracks)
        curr_fps = self.timer.tick_frame()

        annotated = tf.process_frame.copy()
        draw_calibration_overlays(annotated, self.calibration)
        draw_tracks(
            annotated,
            tracks,
            violating_ids=self._violating_track_ids | {c.track_id for c in confirmed},
        )
        for cand in confirmed:
            for hx1, hy1, hx2, hy2 in cand.highlight_boxes:
                cv2.rectangle(annotated, (int(hx1), int(hy1)), (int(hx2), int(hy2)), (0, 0, 255), 2)
        draw_hud(
            annotated,
            camera_name=self.camera_name,
            signal_state=sig_state.value,
            fps=curr_fps,
            counts=counts,
            timestamp_str=tf.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
        )

        self.evidence_builder.feed_post_frame(annotated)

        ring_snap = ring_buffer.snapshot() if ring_buffer is not None else []
        for cand in confirmed:
            self._violating_track_ids.add(cand.track_id)
            trk = track_by_id.get(cand.track_id)
            if trk is None:
                continue
            vid = str(uuid.uuid4())
            best_crop = trk.state.get("best_plate_crop")
            _, artifacts = self.evidence_builder.create_evidence(
                violation_id=vid,
                camera_id=self.camera_id,
                camera_name=self.camera_name,
                candidate=cand,
                track=trk,
                original_frame=tf.original_frame,
                process_frame=tf.process_frame,
                calibration=self.calibration,
                ring_frames=ring_snap,
                fps=fps,
                best_plate_crop=best_crop,
            )
            serialized = asdict(cand)
            serialized["violation_id"] = vid
            serialized["detected_at"] = cand.detected_at.isoformat()
            serialized["is_manual_review_required"] = (
                cand.plate_number is None or cand.plate_number == "UNREADABLE"
            )
            serialized["evidence_files"] = [
                {
                    "type": a.type,
                    "relative_path": a.relative_path,
                    "mime_type": a.mime_type,
                    "file_size": a.file_size,
                    "sha256": a.sha256,
                }
                for a in artifacts
            ]
            self.violations.append(serialized)
            if on_violation is not None:
                on_violation(serialized, artifacts)

        return annotated, tracks, counts, confirmed

    def run(
        self,
        source: str | int,
        *,
        source_type: str = "file",
        save_output: str | Path | None = None,
        on_frame: Callable[[np.ndarray, dict[str, Any], float], None] | None = None,
        on_violation: Callable[[dict[str, Any], list[EvidenceArtifact]], None] | None = None,
        install_signal_handlers: bool = False,
    ) -> dict[str, Any]:
        """Run pipeline across a video source and optionally write an annotated MP4."""
        if install_signal_handlers:

            def _handle_sig(_sig: int, _frame: Any) -> None:
                self.request_stop()

            signal.signal(signal.SIGTERM, _handle_sig)
            signal.signal(signal.SIGINT, _handle_sig)

        ing = self.config.get("ingestion", {})
        proc_w = int(ing.get("process_width", 1280))
        proc_h = int(ing.get("process_height", 720))

        reader = FrameReader(
            source,
            source_type=source_type,
            process_width=proc_w,
            process_height=proc_h,
            frame_skip=int(ing.get("frame_skip", 1)),
            queue_size=int(ing.get("queue_size", 32)),
            pre_event_seconds=float(ing.get("pre_event_seconds", 5.0)),
        )

        writer: cv2.VideoWriter | None = None
        if save_output is not None:
            out_path = Path(save_output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")  # type: ignore[attr-defined]
            writer = cv2.VideoWriter(str(out_path), fourcc, 25.0, (proc_w, proc_h))

        frames_processed = 0
        errors = 0
        batch_size = max(1, int(self.config.get("detection", {}).get("batch_size", 1)))
        pending_batch: list[TimestampedFrame] = []

        def _consume_batch(batch: list[TimestampedFrame]) -> None:
            nonlocal frames_processed, errors
            if not batch:
                return
            t_b0 = time.perf_counter()
            det_lists = (
                self.detector.detect_batch([item.process_frame for item in batch])
                if len(batch) > 1
                else [self.detector.detect(batch[0].process_frame)]
            )
            per_frame_det_ms = ((time.perf_counter() - t_b0) * 1000.0) / len(batch)
            for item, dets in zip(batch, det_lists, strict=False):
                try:
                    self.timer.record_stage("detection_batch_amortized", per_frame_det_ms)
                    annotated, _, counts, _ = self.process_frame(
                        item,
                        detections_override=dets,
                        ring_buffer=reader.ring_buffer,
                        fps=reader.fps,
                        on_violation=on_violation,
                    )
                    frames_processed += 1
                    if writer is not None:
                        writer.write(annotated)
                    if on_frame is not None:
                        progress = (
                            (item.frame_index + 1) / reader.total_frames * 100.0
                            if reader.total_frames > 0
                            else 0.0
                        )
                        on_frame(annotated, counts, min(100.0, progress))
                except Exception:
                    errors += 1
                    logger.exception("Frame %d failed safely", item.frame_index)

        try:
            for tf in reader:
                if self._stop_requested:
                    break
                if batch_size > 1 and source_type == "file":
                    pending_batch.append(tf)
                    if len(pending_batch) >= batch_size:
                        _consume_batch(pending_batch)
                        pending_batch.clear()
                else:
                    _consume_batch([tf])
            if pending_batch and not self._stop_requested:
                _consume_batch(pending_batch)
        finally:
            reader.stop()
            if writer is not None:
                writer.release()
            self.evidence_builder.close()

        return {
            "camera_id": self.camera_id,
            "frames_processed": frames_processed,
            "errors": errors,
            "dropped_frames": reader.dropped_frames,
            "avg_fps": round(self.timer.fps, 2),
            "stage_latency_ms": self.timer.summary_ms(),
            "counts": self.counter.snapshot(),
            "violations": self.violations,
        }
