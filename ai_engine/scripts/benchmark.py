"""Benchmark per-stage latency and throughput (FPS) of the TrafficEye AI pipeline."""

import argparse
import json
import tempfile
from pathlib import Path

import cv2
import numpy as np

from trafficeye.pipeline.pipeline import TrafficPipeline, load_pipeline_config
from trafficeye.scripts.download_weights import download_yolo_weights


def _make_synthetic_benchmark_video(path: Path, frames: int = 60) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 25.0, (1280, 720))  # type: ignore[attr-defined]
    for i in range(frames):
        frame = np.full((720, 1280, 3), 35, dtype=np.uint8)
        x = 120 + (i * 12) % 900
        cv2.rectangle(frame, (x, 380), (x + 110, 470), (220, 180, 60), -1)
        writer.write(frame)
    writer.release()


def main() -> None:
    """Run benchmark and print per-stage latency table + overall FPS."""
    parser = argparse.ArgumentParser(description="Benchmark TrafficEye AI pipeline stages.")
    parser.add_argument("--source", default=None, help="Optional video file path")
    parser.add_argument("--frames", type=int, default=60, help="Frames for synthetic benchmark")
    parser.add_argument("--device", default="auto", help="auto, cpu, or cuda:0")
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--half", action="store_true", help="Enable FP16 on CUDA")
    args = parser.parse_args()

    cfg = load_pipeline_config()
    cfg["detection"]["device"] = args.device
    cfg["detection"]["batch_size"] = args.batch_size
    cfg["detection"]["half"] = args.half
    cfg["evidence"]["save_video_clip"] = False

    w_path = Path(cfg["detection"]["weights"])
    if not w_path.exists() and w_path.name in {"yolo11n.pt", "yolo11s.pt", "yolo11m.pt"}:
        cfg["detection"]["weights"] = str(download_yolo_weights(w_path.name))

    with tempfile.TemporaryDirectory() as tmpdir:
        src = Path(args.source) if args.source else (Path(tmpdir) / "bench.mp4")
        if not args.source:
            _make_synthetic_benchmark_video(src, frames=args.frames)

        cfg["evidence"]["output_dir"] = str(Path(tmpdir) / "evidence")
        pipeline = TrafficPipeline(cfg)
        summary = pipeline.run(str(src), source_type="file")

    print(
        json.dumps(
            {
                "device": (
                    pipeline.detector.device
                    if hasattr(pipeline.detector, "device")
                    else args.device
                ),
                "batch_size": args.batch_size,
                "frames_processed": summary["frames_processed"],
                "avg_fps": summary["avg_fps"],
                "stage_latency_ms": summary["stage_latency_ms"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
