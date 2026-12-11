"""Helmet vs no-helmet classifier with YOLO model support and sliding-window smoothing."""

import logging
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from trafficeye.helmet.rider_association import RiderGroup, RiderInfo
from trafficeye.utils.device import resolve_device

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class HelmetObservation:
    """Single-frame helmet prediction for one rider."""

    role: str
    bbox: tuple[float, float, float, float]
    label: str  # "helmet", "no_helmet", or "unknown"
    confidence: float


@dataclass(slots=True)
class HelmetDecision:
    """Confirmed sliding-window helmet assessment for a motorcycle track."""

    confirmed_no_helmet: bool
    offending_role: str | None
    confidence: float
    rider_count: int
    head_boxes: list[tuple[float, float, float, float]]


def head_region_crop_box(
    rider_bbox: tuple[float, float, float, float],
    frame_shape: tuple[int, ...],
) -> tuple[int, int, int, int]:
    """Extract upper 40% of a rider bounding box corresponding to head/helmet area."""
    fh, fw = frame_shape[:2]
    x1, y1, x2, y2 = rider_bbox
    head_h = max(12.0, (y2 - y1) * 0.40)
    cx1 = max(0, min(fw - 1, int(x1 - 4)))
    cy1 = max(0, min(fh - 1, int(y1 - 4)))
    cx2 = max(0, min(fw, int(x2 + 4)))
    cy2 = max(0, min(fh, int(y1 + head_h)))
    return cx1, cy1, cx2, cy2


class HelmetDetector:
    """Detects helmet vs no_helmet on motorcycle riders with sliding-window smoothing."""

    def __init__(
        self,
        weights: str | Path | None = None,
        *,
        confidence: float = 0.40,
        device: str = "auto",
        window_frames: int = 10,
        min_hits: int = 6,
        check_pillion: bool = True,
    ) -> None:
        self.confidence = confidence
        self.device = resolve_device(device)
        self.window_frames = max(1, window_frames)
        self.min_hits = max(1, min_hits)
        self.check_pillion = check_pillion
        self._model = None

        if weights and Path(weights).exists():
            try:
                from ultralytics import YOLO  # type: ignore[attr-defined]

                self._model = YOLO(str(weights))
                logger.info("Loaded custom helmet weights from %s", weights)
            except (ImportError, OSError, RuntimeError, ValueError) as exc:
                logger.warning("Failed loading helmet weights %s: %s", weights, exc)

    def _predict_head_crop(
        self,
        frame: np.ndarray,
        rider: RiderInfo,
    ) -> HelmetObservation:
        x1, y1, x2, y2 = head_region_crop_box(rider.bbox, frame.shape)
        if x2 <= x1 + 6 or y2 <= y1 + 6:
            return HelmetObservation(rider.role, rider.bbox, "unknown", 0.0)

        if self._model is None:
            # No custom helmet weights present: return unknown so no false positives occur.
            return HelmetObservation(
                rider.role, (float(x1), float(y1), float(x2), float(y2)), "unknown", 0.0
            )

        crop = frame[y1:y2, x1:x2]
        results = list(
            self._model.predict(
                source=crop,
                conf=self.confidence,
                device=self.device,
                verbose=False,
            )
        )
        boxes = getattr(results[0], "boxes", None) if results else None
        if boxes is None or len(boxes) == 0:
            return HelmetObservation(
                rider.role, (float(x1), float(y1), float(x2), float(y2)), "unknown", 0.0
            )

        names: dict[int, str] = getattr(results[0], "names", {})
        confs = boxes.conf.cpu().numpy()
        clss = boxes.cls.cpu().numpy()
        best_idx = int(confs.argmax(axis=0))
        cls_id = int(clss[best_idx])
        conf = float(confs[best_idx])
        raw_name = str(names.get(cls_id, "")).lower().replace("-", "_").replace(" ", "_")
        label = "no_helmet" if "no" in raw_name or "without" in raw_name else "helmet"
        return HelmetObservation(
            role=rider.role,
            bbox=(float(x1), float(y1), float(x2), float(y2)),
            label=label,
            confidence=conf,
        )

    def evaluate_group(
        self,
        frame: np.ndarray,
        group: RiderGroup,
        *,
        observations_override: list[HelmetObservation] | None = None,
    ) -> HelmetDecision:
        """Evaluate all checked riders in a motorcycle group and update sliding-window history."""
        track = group.motorcycle_track
        history_map: dict[str, deque[tuple[str, float]]] = track.state.setdefault(
            "helmet_history", {}
        )

        if observations_override is not None:
            observations = observations_override
        else:
            checked = [r for r in group.riders if self.check_pillion or r.role == "driver"]
            observations = [self._predict_head_crop(frame, r) for r in checked]

        head_boxes: list[tuple[float, float, float, float]] = []
        offending_role: str | None = None
        best_conf = 0.0

        for idx, obs in enumerate(observations):
            if not self.check_pillion and obs.role != "driver":
                continue
            slot_key = f"{obs.role}_{idx}"
            buf = history_map.setdefault(slot_key, deque(maxlen=self.window_frames))
            buf.append((obs.label, obs.confidence))

            no_helmet_confs = [c for lbl, c in buf if lbl == "no_helmet" and c >= self.confidence]
            if len(no_helmet_confs) >= self.min_hits:
                head_boxes.append(obs.bbox)
                avg_conf = sum(no_helmet_confs) / len(no_helmet_confs)
                if avg_conf > best_conf:
                    best_conf = avg_conf
                    offending_role = obs.role

        return HelmetDecision(
            confirmed_no_helmet=offending_role is not None,
            offending_role=offending_role,
            confidence=round(best_conf, 4),
            rider_count=group.rider_count,
            head_boxes=head_boxes,
        )
