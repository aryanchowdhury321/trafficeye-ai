"""ByteTrack two-stage IoU + velocity-predicted multi-object tracker."""

from collections import deque
from datetime import UTC, datetime

import numpy as np

from trafficeye.detection.yolo_detector import Detection
from trafficeye.tracking.base import BaseTracker, Track, compute_iou


class ByteTrackTracker(BaseTracker):
    """Two-stage (high/low confidence) ByteTrack tracker implementing BaseTracker."""

    def __init__(
        self,
        *,
        high_thresh: float = 0.50,
        low_thresh: float = 0.15,
        match_iou_thresh: float = 0.25,
        max_age: int = 30,
        history_size: int = 60,
    ) -> None:
        self.high_thresh = high_thresh
        self.low_thresh = low_thresh
        self.match_iou_thresh = match_iou_thresh
        self.max_age = max_age
        self.history_size = history_size
        self._next_id = 1
        self._tracks: dict[int, Track] = {}

    def _predict_bbox(self, track: Track) -> tuple[float, float, float, float]:
        if len(track.center_history) < 2:
            return track.bbox
        p1 = track.center_history[-2]
        p2 = track.center_history[-1]
        vx = p2[0] - p1[0]
        vy = p2[1] - p1[1]
        x1, y1, x2, y2 = track.bbox
        return (x1 + vx, y1 + vy, x2 + vx, y2 + vy)

    def _greedy_iou_match(
        self,
        track_ids: list[int],
        detections: list[Detection],
        iou_thresh: float,
    ) -> tuple[list[tuple[int, int]], list[int], list[int]]:
        if not track_ids or not detections:
            return [], list(track_ids), list(range(len(detections)))

        candidates: list[tuple[float, int, int]] = []
        for tid in track_ids:
            pred_box = self._predict_bbox(self._tracks[tid])
            for det_idx, det in enumerate(detections):
                if det.class_name != self._tracks[tid].class_name:
                    continue
                iou = compute_iou(pred_box, det.bbox)
                if iou >= iou_thresh:
                    candidates.append((iou, tid, det_idx))

        candidates.sort(key=lambda item: item[0], reverse=True)
        matched_tracks: set[int] = set()
        matched_dets: set[int] = set()
        matches: list[tuple[int, int]] = []

        for _, tid, det_idx in candidates:
            if tid in matched_tracks or det_idx in matched_dets:
                continue
            matched_tracks.add(tid)
            matched_dets.add(det_idx)
            matches.append((tid, det_idx))

        unmatched_tracks = [tid for tid in track_ids if tid not in matched_tracks]
        unmatched_dets = [i for i in range(len(detections)) if i not in matched_dets]
        return matches, unmatched_tracks, unmatched_dets

    def _apply_match(self, track: Track, det: Detection, ts: datetime) -> None:
        track.bbox = det.bbox
        track.confidence = det.confidence
        track.last_seen = ts
        track.age += 1
        track.hits += 1
        track.time_since_update = 0
        cx, cy = track.center
        track.center_history.append((cx, cy, ts))

    def update(
        self,
        detections: list[Detection],
        frame: np.ndarray | None = None,
        timestamp: datetime | None = None,
    ) -> list[Track]:
        """Update track states with two-stage ByteTrack association."""
        del frame  # ByteTrack uses motion + IoU only
        ts = timestamp or datetime.now(UTC)

        high_dets = [d for d in detections if d.confidence >= self.high_thresh]
        low_dets = [d for d in detections if self.low_thresh <= d.confidence < self.high_thresh]

        active_ids = list(self._tracks.keys())
        matches_1, unmatched_ids_1, unmatched_high_idx = self._greedy_iou_match(
            active_ids, high_dets, self.match_iou_thresh
        )
        for tid, det_idx in matches_1:
            self._apply_match(self._tracks[tid], high_dets[det_idx], ts)

        # Stage 2: recover occluded/low-score detections against remaining tracks
        matches_2, unmatched_ids_2, _ = self._greedy_iou_match(
            unmatched_ids_1, low_dets, max(0.15, self.match_iou_thresh * 0.8)
        )
        for tid, det_idx in matches_2:
            self._apply_match(self._tracks[tid], low_dets[det_idx], ts)

        # Age unmatched tracks and prune stale ones
        for tid in unmatched_ids_2:
            trk = self._tracks[tid]
            trk.age += 1
            trk.time_since_update += 1
            if trk.time_since_update > self.max_age:
                del self._tracks[tid]

        # Spawn new tracks for unmatched high-confidence detections
        for det_idx in unmatched_high_idx:
            det = high_dets[det_idx]
            tid = self._next_id
            self._next_id += 1
            trk = Track(
                track_id=tid,
                class_id=det.class_id,
                class_name=det.class_name,
                bbox=det.bbox,
                confidence=det.confidence,
                center_history=deque(maxlen=self.history_size),
                first_seen=ts,
                last_seen=ts,
            )
            cx, cy = trk.center
            trk.center_history.append((cx, cy, ts))
            self._tracks[tid] = trk

        return [t for t in self._tracks.values() if t.time_since_update == 0]
