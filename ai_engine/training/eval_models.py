"""Evaluate YOLO detectors (mAP) and plate OCR (exact-match & character accuracy)."""

import argparse
import csv
import json
from pathlib import Path

import cv2

from trafficeye.plates.ocr import PlateOCR
from trafficeye.plates.postprocess import postprocess_plate


def levenshtein_distance(a: str, b: str) -> int:
    """Compute character edit distance between two strings."""
    if len(a) < len(b):
        return levenshtein_distance(b, a)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        curr = [i + 1]
        for j, cb in enumerate(b):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j] + 1, prev[j + 1] + 1, prev[j] + cost))
        prev = curr
    return prev[-1]


def evaluate_ocr_dataset(manifest_csv: Path, *, country: str = "IN") -> dict[str, float]:
    """Evaluate exact-match and character-level accuracy on a CSV(image_path, ground_truth)."""
    ocr = PlateOCR(lang="en")
    total = 0
    exact = 0
    total_chars = 0
    edit_errors = 0

    with open(manifest_csv, encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            img_path = Path(row["image_path"])
            gt = row["ground_truth"].strip().upper()
            img = cv2.imread(str(img_path))
            if img is None:
                continue
            raw_pred, _ = ocr.read_plate(img)
            pred = postprocess_plate(raw_pred, country=country).normalized
            total += 1
            if pred == gt:
                exact += 1
            total_chars += max(1, len(gt))
            edit_errors += levenshtein_distance(pred, gt)

    exact_acc = (exact / total) if total > 0 else 0.0
    char_acc = max(0.0, 1.0 - (edit_errors / max(1, total_chars)))
    return {
        "samples": float(total),
        "exact_match_accuracy": round(exact_acc, 4),
        "character_accuracy": round(char_acc, 4),
    }


def main() -> None:
    """CLI for running detector mAP or OCR accuracy evaluation."""
    parser = argparse.ArgumentParser(description="Evaluate TrafficEye AI detectors and OCR.")
    sub = parser.add_subparsers(dest="mode", required=True)

    p_det = sub.add_parser("detector", help="Evaluate YOLO detector mAP50/mAP50-95")
    p_det.add_argument("--weights", required=True)
    p_det.add_argument("--data", required=True)
    p_det.add_argument("--imgsz", type=int, default=640)

    p_ocr = sub.add_parser("ocr", help="Evaluate OCR exact-match & character accuracy")
    p_ocr.add_argument("--manifest", required=True, type=Path)
    p_ocr.add_argument("--country", default="IN")

    args = parser.parse_args()
    if args.mode == "detector":
        from ultralytics import YOLO  # type: ignore[attr-defined]

        metrics = YOLO(args.weights).val(data=args.data, imgsz=args.imgsz)
        print(
            json.dumps(
                {
                    "mAP50": round(float(metrics.box.map50), 4),
                    "mAP50_95": round(float(metrics.box.map), 4),
                },
                indent=2,
            )
        )
    elif args.mode == "ocr":
        print(json.dumps(evaluate_ocr_dataset(args.manifest, country=args.country), indent=2))


if __name__ == "__main__":
    main()
