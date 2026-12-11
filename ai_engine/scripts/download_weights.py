"""Download pretrained Ultralytics YOLO11 COCO weights into ai_engine/weights/."""

import argparse
import shutil
from pathlib import Path

WEIGHTS_DIR = Path(__file__).resolve().parents[1] / "weights"


def download_yolo_weights(model_name: str = "yolo11n.pt") -> Path:
    """Download an official Ultralytics COCO model and store it in ai_engine/weights/."""
    from ultralytics import YOLO  # type: ignore[attr-defined]

    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    target = WEIGHTS_DIR / model_name
    if target.exists():
        print(f"Weights already present: {target}")
        return target

    model = YOLO(model_name)
    ckpt_path = Path(str(getattr(model, "ckpt_path", model_name)))
    if ckpt_path.exists() and ckpt_path.resolve() != target.resolve():
        shutil.copy2(ckpt_path, target)
    elif Path(model_name).exists() and Path(model_name).resolve() != target.resolve():
        shutil.move(model_name, target)
    print(f"Downloaded weights to: {target}")
    return target


def main() -> None:
    """CLI entrypoint to download YOLO weights."""
    parser = argparse.ArgumentParser(description="Download YOLO11 COCO weights.")
    parser.add_argument(
        "--model",
        default="yolo11n.pt",
        choices=["yolo11n.pt", "yolo11s.pt", "yolo11m.pt"],
        help="Ultralytics COCO model variant",
    )
    args = parser.parse_args()
    download_yolo_weights(args.model)


if __name__ == "__main__":
    main()
