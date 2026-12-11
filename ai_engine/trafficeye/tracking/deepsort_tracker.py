"""DeepSORT-style tracker combining IoU and HSV appearance histogram embeddings."""

from collections import deque
from datetime import UTC, datetime

import cv2
import numpy as np

from trafficeye.detection.yolo_detector import Detection
from trafficeye.tracking.base import BaseTracker, Track, compute_iou


def _extract_appearance_feature(
    frame: np.ndarray | None,
    bbox: tuple[float, float, float, float],
) -> np.ndarray | None:
    if frame is None or frame.size == 0:
        return None
    h, w = frame.shape[:2]
    x1 = max(0, min(w - 1, int(bbox[0])))
    y1 = max(0, min(h - 1, int(bbox[1])))
    x2 = max(0, min(w, int(bbox[2])))
    y2 = max(0, min(h, int(bbox[3])))
    if x2 <= x1 + 2 or y2 <= y1 + 2:
        return None
    crop = frame[y1:y2, x1:x2]
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [16, 8], [0, 180, 0, 256]).flatten()
    norm = float(np.linalg.norm(hist))
    return (hist / norm) if norm > 1e-6 else None


def _cosine_similarity(a: np.ndarray | None, b: np.ndarray | None) -> float:
    if a is None or b is None:
        return 0.5
    return float(np.clip(np.dot(a, b), 0.0, 1.0))


class DeepSortTracker(BaseTracker):
    """Switchable DeepSORT-style tracker using IoU + appearance cosine similarity."""

    def __init__(
        self,
        *,
        match_iou_thresh: float = 0.20,
        appearance_weight: float = 0.45,
        max_age: int = 35,
        min_hits: int = 2,
        history_size: int = 60,
    ) -> None:
        self.match_iou_thresh = match_iou_thresh
        self.appearance_weight = appearance_weight
        self.max_age = max_age
        self.min_hits = min_hits
        self.history_size = history_size
        self._next_id = 1
        self._tracks: dict[int, Track] = {}
        self._features: dict[int, np.ndarray | None] = {}

    def update(
        self,
        detections: list[Detection],
        frame: np.ndarray | None = None,
        timestamp: datetime | None = None,
    ) -> list[Track]:
        """Associate detections using combined IoU and appearance descriptor score."""
        ts = timestamp or datetime.now(UTC)
        det_features = [_extract_appearance_feature(frame, d.bbox) for d in detections]

        candidates: list[tuple[float, int, int]] = []
        for tid, trk in self._tracks.items():
            trk_feat = self._features.get(tid)
            for det_idx, det in enumerate(detections):
                if det.class_name != trk.class_name:
                    continue
                iou = compute_iou(trk.bbox, det.bbox)
                if iou < self.match_iou_thresh * 0.5:
                    continue
                app_sim = _cosine_similarity(trk_feat, det_features[det_idx])
                score = (1.0 - self.appearance_weight) * iou + self.appearance_weight * app_sim
                if score >= 0.30:
                    candidates.append((score, tid, det_idx))

        candidates.sort(key=lambda item: item[0], reverse=True)
        matched_tracks: set[int] = set()
        matched_dets: set[int] = set()

        for _, tid, det_idx in candidates:
            if tid in matched_tracks or det_idx in matched_dets:
                continue
            matched_tracks.add(tid)
            matched_dets.add(det_idx)
            trk = self._tracks[tid]
            det = detections[det_idx]
            trk.bbox = det.bbox
            trk.confidence = det.confidence
            trk.last_seen = ts
            trk.age += 1
            trk.hits += 1
            trk.time_since_update = 0
            cx, cy = trk.center
            trk.center_history.append((cx, cy, ts))
            feat = det_features[det_idx]
            if feat is not None:
                prev = self._features.get(tid)
                if prev is not None:
                    blended = 0.7 * prev + 0.3 * feat
                    norm = float(np.linalg.norm(blended))
                    self._features[tid] = blended / norm if norm > 1e-6 else feat
                else:
                    self._features[tid] = feat

        for tid in list(self._tracks.keys()):
            if tid not in matched_tracks:
                self._tracks[tid].age += 1
                self._tracks[tid].time_since_update += 1
                if self._tracks[tid].time_since_update > self.max_age:
                    del self._tracks[tid]
                    self._features.pop(tid, None)

        for det_idx, det in enumerate(detections):
            if det_idx in matched_dets:
                continue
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
            self._features[tid] = det_features[det_idx]

        return [
            t
            for t in self._tracks.values()
            if t.time_since_update == 0 and (t.hits >= self.min_hits or t.age <= 2)
        ]
