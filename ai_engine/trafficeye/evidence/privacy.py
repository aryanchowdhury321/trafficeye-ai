"""Optional bystander face blurring for privacy compliance on evidence snapshots."""

from typing import Any

import cv2
import numpy as np


class BystanderFaceBlurrer:
    """Blurs detected faces outside the violating vehicle/rider region."""

    def __init__(self) -> None:
        cascade_cls: Any = getattr(cv2, "CascadeClassifier", None)
        data_mod: Any = getattr(cv2, "data", None)
        if cascade_cls is not None and data_mod is not None:
            cascade_path = str(data_mod.haarcascades) + "haarcascade_frontalface_default.xml"
            self._cascade: Any = cascade_cls(cascade_path)
        else:
            self._cascade = None

    def blur_bystanders(
        self,
        frame: np.ndarray,
        exempt_bbox: tuple[float, float, float, float],
    ) -> np.ndarray:
        """Return a copy of frame with non-exempt faces Gaussian-blurred."""
        if self._cascade is None or self._cascade.empty():
            return frame

        out = frame.copy()
        gray = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
        faces = self._cascade.detectMultiScale(
            gray, scaleFactor=1.15, minNeighbors=5, minSize=(20, 20)
        )
        ex1, ey1, ex2, ey2 = exempt_bbox

        for fx, fy, fw, fh in faces:
            fcx = fx + fw * 0.5
            fcy = fy + fh * 0.5
            if ex1 <= fcx <= ex2 and ey1 <= fcy <= ey2:
                continue
            roi = out[fy : fy + fh, fx : fx + fw]
            if roi.size > 0:
                out[fy : fy + fh, fx : fx + fw] = cv2.GaussianBlur(roi, (31, 31), 15)
        return out
