"""Plate image preprocessing (CLAHE, deskew, 2-line split) and PaddleOCR wrapper."""

import logging
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger(__name__)


def _order_quad_points(pts: np.ndarray) -> np.ndarray:
    rect = np.zeros((4, 2), dtype=np.float32)
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def deskew_plate(crop: np.ndarray) -> np.ndarray:
    """Attempt 4-corner perspective correction if a clear rectangular plate contour is found."""
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    edges = cv2.Canny(gray, 50, 150)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    h, w = crop.shape[:2]
    min_area = h * w * 0.35

    for cnt in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
        if cv2.contourArea(cnt) < min_area:
            break
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.03 * peri, True)
        if len(approx) == 4:
            src = _order_quad_points(approx.reshape(4, 2).astype(np.float32))
            dst = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], dtype=np.float32)
            mat = cv2.getPerspectiveTransform(src, dst)
            return cv2.warpPerspective(crop, mat, (w, h))
    return crop


def preprocess_plate_crop(crop: np.ndarray) -> np.ndarray:
    """Upscale small plate crops, deskew, apply CLAHE contrast enhancement, and denoise."""
    if crop is None or crop.size == 0:
        return crop

    h, w = crop.shape[:2]
    if w < 180 or h < 60:
        scale = max(180.0 / max(1, w), 60.0 / max(1, h))
        crop = cv2.resize(crop, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)

    crop = deskew_plate(crop)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    denoised = cv2.bilateralFilter(enhanced, 7, 50, 50)
    return cv2.cvtColor(denoised, cv2.COLOR_GRAY2BGR)


def split_two_line_plate(crop: np.ndarray) -> list[np.ndarray]:
    """Detect two-line Indian two-wheeler plates via horizontal projection valley."""
    h, w = crop.shape[:2]
    if h == 0 or w == 0 or (w / max(1, h)) > 2.6 or h < 48:
        return [crop]

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    row_density = np.mean(thresh, axis=1) / 255.0

    mid_start = int(h * 0.30)
    mid_end = int(h * 0.70)
    if mid_end <= mid_start + 2:
        return [crop]

    mid_slice = row_density[mid_start:mid_end]
    valley_rel = int(np.argmin(mid_slice))
    valley_y = mid_start + valley_rel
    peak_val = float(np.max(row_density))
    if peak_val > 0.05 and float(row_density[valley_y]) < peak_val * 0.45:
        top = crop[: valley_y + 2, :]
        bot = crop[max(0, valley_y - 2) :, :]
        if top.shape[0] >= 12 and bot.shape[0] >= 12:
            return [top, bot]
    return [crop]


class PlateOCR:
    """PaddleOCR wrapper initialized once per worker with graceful degradation."""

    def __init__(self, *, lang: str = "en", use_gpu: bool = False) -> None:
        self.lang = lang
        self.use_gpu = use_gpu
        self._ocr: Any = None
        self._init_failed = False

    def _ensure_initialized(self) -> bool:
        if self._ocr is not None:
            return True
        if self._init_failed:
            return False
        try:
            from paddleocr import PaddleOCR

            try:
                # PaddleOCR 3.x signature
                self._ocr = PaddleOCR(
                    lang=self.lang,
                    use_textline_orientation=True,
                )
            except TypeError:
                # PaddleOCR 2.x signature fallback
                self._ocr = PaddleOCR(
                    use_angle_cls=True,
                    lang=self.lang,
                    use_gpu=self.use_gpu,
                    show_log=False,
                )
            return True
        except (ImportError, OSError, RuntimeError, ValueError, TypeError) as exc:
            logger.warning("PaddleOCR initialization unavailable; degrading gracefully: %s", exc)
            self._init_failed = True
            return False

    def _run_ocr_single(self, img: np.ndarray) -> tuple[str, float]:
        if not self._ensure_initialized() or self._ocr is None:
            return "", 0.0

        try:
            if hasattr(self._ocr, "predict"):
                res = self._ocr.predict(img)
                texts: list[str] = []
                scores: list[float] = []
                for item in res or []:
                    if isinstance(item, dict):
                        rec_texts = item.get("rec_texts") or []
                        rec_scores = item.get("rec_scores") or []
                        texts.extend(str(t) for t in rec_texts)
                        scores.extend(float(s) for s in rec_scores)
                if texts:
                    return "".join(texts), sum(scores) / max(1, len(scores))

            # Classic PaddleOCR .ocr() return format
            raw = self._ocr.ocr(img, cls=True)
            texts = []
            scores = []
            for block in raw or []:
                if not block:
                    continue
                for line in block:
                    if len(line) >= 2 and isinstance(line[1], (list, tuple)):
                        texts.append(str(line[1][0]))
                        scores.append(float(line[1][1]))
            if texts:
                return "".join(texts), sum(scores) / max(1, len(scores))
        except (RuntimeError, ValueError, TypeError, AttributeError, IndexError) as exc:
            logger.debug("OCR inference skipped on crop: %s", exc)
        return "", 0.0

    def read_plate(self, crop: np.ndarray) -> tuple[str, float]:
        """Preprocess crop, handle 2-line plates, and return (text, confidence)."""
        if crop is None or crop.size == 0:
            return "", 0.0

        prepped = preprocess_plate_crop(crop)
        lines = split_two_line_plate(prepped)
        if len(lines) == 1:
            return self._run_ocr_single(prepped)

        parts: list[str] = []
        confs: list[float] = []
        for segment in lines:
            txt, conf = self._run_ocr_single(segment)
            if txt:
                parts.append(txt)
                confs.append(conf)
        if not parts:
            return "", 0.0
        return "".join(parts), sum(confs) / len(confs)
