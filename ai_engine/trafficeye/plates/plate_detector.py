"""Licence plate localization within vehicle bounding boxes + blur gating."""

import logging
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from trafficeye.utils.device import resolve_device

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class PlateRegion:
    """Detected plate bounding box in full-frame coordinates and cropped BGR image."""

    bbox: tuple[int, int, int, int]
    confidence: float
    crop: np.ndarray
    blur_score: float


def compute_blur_variance(image: np.ndarray) -> float:
    """Return Laplacian variance sharpness score (higher = sharper)."""
    if image is None or image.size == 0:
        return 0.0
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


class PlateDetector:
    """Finds licence plates inside vehicle boxes using custom YOLO weights or contour fallback."""

    def __init__(
        self,
        weights: str | Path | None = None,
        *,
        confidence: float = 0.30,
        device: str = "auto",
        min_crop_width: int = 40,
        min_crop_height: int = 14,
        min_blur_variance: float = 45.0,
    ) -> None:
        self.confidence = confidence
        self.device = resolve_device(device)
        self.min_crop_width = min_crop_width
        self.min_crop_height = min_crop_height
        self.min_blur_variance = min_blur_variance
        self._model = None

        if weights and Path(weights).exists():
            try:
                from ultralytics import YOLO  # type: ignore[attr-defined]

                self._model = YOLO(str(weights))
                logger.info("Loaded custom plate weights from %s", weights)
            except (ImportError, OSError, RuntimeError, ValueError) as exc:
                logger.warning("Failed loading plate weights %s: %s", weights, exc)

    def _fallback_locate(
        self, vehicle_crop: np.ndarray, offset_x: int, offset_y: int
    ) -> PlateRegion | None:
        vh, vw = vehicle_crop.shape[:2]
        if vh < 24 or vw < 30:
            return None

        # Search lower 55% of vehicle box where front/rear plates typically appear
        y_start = int(vh * 0.45)
        roi = vehicle_crop[y_start:vh, :]
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        filtered = cv2.bilateralFilter(gray, 9, 75, 75)
        edges = cv2.Canny(filtered, 60, 180)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (11, 3))
        closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)

        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        best_box: tuple[int, int, int, int] | None = None
        best_score = 0.0

        for cnt in contours:
            rx, ry, rw, rh = cv2.boundingRect(cnt)
            if rw < self.min_crop_width or rh < self.min_crop_height:
                continue
            aspect = rw / max(1, rh)
            # Indian 1-line (~4.5:1) and 2-line (~1.8:1) plate aspect ratios
            if 1.4 <= aspect <= 6.2:
                area_ratio = (rw * rh) / max(1, roi.shape[0] * roi.shape[1])
                if 0.01 <= area_ratio <= 0.45:
                    score = area_ratio * (1.0 if 2.0 <= aspect <= 5.0 else 0.7)
                    if score > best_score:
                        best_score = score
                        best_box = (rx, ry + y_start, rx + rw, ry + y_start + rh)

        if best_box is None:
            return None

        px1, py1, px2, py2 = best_box
        pad_x = max(2, int((px2 - px1) * 0.06))
        pad_y = max(2, int((py2 - py1) * 0.08))
        cx1 = max(0, px1 - pad_x)
        cy1 = max(0, py1 - pad_y)
        cx2 = min(vw, px2 + pad_x)
        cy2 = min(vh, py2 + pad_y)
        crop = vehicle_crop[cy1:cy2, cx1:cx2]
        blur = compute_blur_variance(crop)
        return PlateRegion(
            bbox=(offset_x + cx1, offset_y + cy1, offset_x + cx2, offset_y + cy2),
            confidence=0.55,
            crop=crop,
            blur_score=blur,
        )

    def detect_in_vehicle(
        self,
        frame: np.ndarray,
        vehicle_bbox: tuple[float, float, float, float],
    ) -> PlateRegion | None:
        """Locate the most likely licence plate inside a vehicle bounding box."""
        fh, fw = frame.shape[:2]
        vx1 = max(0, min(fw - 1, int(vehicle_bbox[0])))
        vy1 = max(0, min(fh - 1, int(vehicle_bbox[1])))
        vx2 = max(0, min(fw, int(vehicle_bbox[2])))
        vy2 = max(0, min(fh, int(vehicle_bbox[3])))
        if vx2 <= vx1 + 20 or vy2 <= vy1 + 20:
            return None

        vehicle_crop = frame[vy1:vy2, vx1:vx2]

        if self._model is not None:
            results = list(
                self._model.predict(
                    source=vehicle_crop,
                    conf=self.confidence,
                    device=self.device,
                    verbose=False,
                )
            )
            boxes = getattr(results[0], "boxes", None) if results else None
            if boxes is not None and len(boxes) > 0:
                confs = boxes.conf.cpu().numpy()
                xyxys = boxes.xyxy.cpu().numpy()
                best_idx = int(confs.argmax(axis=0))
                bx1, by1, bx2, by2 = [int(v) for v in xyxys[best_idx]]
                pad_x = max(2, int((bx2 - bx1) * 0.08))
                pad_y = max(2, int((by2 - by1) * 0.12))
                cx1 = max(0, bx1 - pad_x)
                cy1 = max(0, by1 - pad_y)
                cx2 = min(vehicle_crop.shape[1], bx2 + pad_x)
                cy2 = min(vehicle_crop.shape[0], by2 + pad_y)
                crop = vehicle_crop[cy1:cy2, cx1:cx2]
                if crop.shape[1] >= self.min_crop_width and crop.shape[0] >= self.min_crop_height:
                    return PlateRegion(
                        bbox=(vx1 + cx1, vy1 + cy1, vx1 + cx2, vy1 + cy2),
                        confidence=float(confs[best_idx]),
                        crop=crop,
                        blur_score=compute_blur_variance(crop),
                    )
            return None

        return self._fallback_locate(vehicle_crop, vx1, vy1)
