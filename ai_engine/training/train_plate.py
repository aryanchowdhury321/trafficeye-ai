"""Train a custom YOLO11 licence plate detector with traffic augmentations and ONNX export."""

import argparse
from pathlib import Path


def main() -> None:
    """Run Ultralytics YOLO training for license_plate detection."""
    from ultralytics import YOLO  # type: ignore[attr-defined]

    parser = argparse.ArgumentParser(description="Train YOLO11 licence plate detector.")
    parser.add_argument("--data", default="ai_engine/training/data_plate.yaml")
    parser.add_argument("--model", default="yolo11n.pt", help="Base YOLO weights")
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--device", default="0")
    parser.add_argument("--project", default="runs/plate")
    parser.add_argument("--export-onnx", action="store_true", help="Export best.pt to ONNX")
    args = parser.parse_args()

    model = YOLO(args.model)
    model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        project=args.project,
        name="plate_yolo11",
        # Traffic-appropriate photometric & geometric augmentations
        hsv_h=0.015,
        hsv_s=0.6,
        hsv_v=0.45,
        degrees=6.0,
        perspective=0.0005,
        mosaic=0.8,
        fliplr=0.0,  # Keep plate text orientation intact
    )

    if args.export_onnx:
        best_pt = Path(args.project) / "plate_yolo11" / "weights" / "best.pt"
        if best_pt.exists():
            YOLO(str(best_pt)).export(format="onnx", imgsz=args.imgsz, half=False)


if __name__ == "__main__":
    main()
