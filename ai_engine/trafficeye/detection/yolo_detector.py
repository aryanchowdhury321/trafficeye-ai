"""Typed Detection dataclass, BaseDetector interface, and Ultralytics YOLODetector."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from trafficeye.detection.class_map import ClassMap
from trafficeye.utils.device import resolve_device, supports_fp16


@dataclass(slots=True)
class Detection:
    """Single object detection result in xyxy pixel coordinates."""

    bbox: tuple[float, float, float, float]
    class_id: int
    class_name: str
    confidence: float


class BaseDetector(ABC):
    """Abstract detector interface allowing YOLO or custom detectors to be swapped."""

    @abstractmethod
    def detect(self, frame: np.ndarray) -> list[Detection]:
        """Run object detection on a single BGR frame."""

    def detect_batch(self, frames: list[np.ndarray]) -> list[list[Detection]]:
        """Run object detection on a batch of BGR frames."""
        return [self.detect(f) for f in frames]


class YOLODetector(BaseDetector):
    """Ultralytics YOLO11 detector supporting PyTorch (.pt), ONNX (.onnx), and TensorRT."""

    def __init__(
        self,
        weights: str | Path,
        *,
        class_map: ClassMap | None = None,
        confidence: float = 0.35,
        iou: float = 0.50,
        imgsz: int = 640,
        device: str = "auto",
        half: bool = True,
    ) -> None:
        from ultralytics import YOLO  # type: ignore[attr-defined]

        self.weights = str(weights)
        self.class_map = class_map or ClassMap()
        self.confidence = confidence
        self.iou = iou
        self.imgsz = imgsz
        self.device = resolve_device(device)
        self.half = supports_fp16(self.device, half) and self.weights.endswith(".pt")

        self.model = YOLO(self.weights)

    def _parse_results(self, result: object) -> list[Detection]:
        detections: list[Detection] = []
        boxes = getattr(result, "boxes", None)
        if boxes is None or len(boxes) == 0:
            return detections

        xyxy_arr = boxes.xyxy.cpu().numpy()
        conf_arr = boxes.conf.cpu().numpy()
        cls_arr = boxes.cls.cpu().numpy().astype(int)

        for xyxy, conf, cls_id in zip(xyxy_arr, conf_arr, cls_arr, strict=False):
            class_name = self.class_map.resolve(int(cls_id))
            if class_name is None:
                continue
            detections.append(
                Detection(
                    bbox=(float(xyxy[0]), float(xyxy[1]), float(xyxy[2]), float(xyxy[3])),
                    class_id=int(cls_id),
                    class_name=class_name,
                    confidence=float(conf),
                )
            )
        return detections

    def detect(self, frame: np.ndarray) -> list[Detection]:
        """Run YOLO inference on a single frame."""
        return self.detect_batch([frame])[0]

    def detect_batch(self, frames: list[np.ndarray]) -> list[list[Detection]]:
        """Run batched YOLO inference across one or more frames."""
        if not frames:
            return []
        if self.half:
            results = self.model.predict(
                source=frames,
                conf=self.confidence,
                iou=self.iou,
                imgsz=self.imgsz,
                device=self.device,
                half=True,
                classes=self.class_map.target_class_ids,
                verbose=False,
            )
        else:
            results = self.model.predict(
                source=frames,
                conf=self.confidence,
                iou=self.iou,
                imgsz=self.imgsz,
                device=self.device,
                classes=self.class_map.target_class_ids,
                verbose=False,
            )
        return [self._parse_results(res) for res in results]
