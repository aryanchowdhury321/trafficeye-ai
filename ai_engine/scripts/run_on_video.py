"""Offline CLI to run TrafficEye AI pipeline on a video file without the backend."""

import argparse
import json
import logging
from pathlib import Path

from trafficeye.pipeline.pipeline import TrafficPipeline, load_pipeline_config
from trafficeye.scripts.download_weights import download_yolo_weights


def main() -> None:
    """Run TrafficEye AI pipeline on a local video or stream and write outputs."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s [%(name)s] %(message)s")

    parser = argparse.ArgumentParser(description="Run TrafficEye AI pipeline offline on a video.")
    parser.add_argument(
        "--source", required=True, help="Path to video file, RTSP URL, or webcam index"
    )
    parser.add_argument("--camera-config", default=None, help="Path to camera YAML config")
    parser.add_argument("--save-output", default="out.mp4", help="Output annotated MP4 file path")
    parser.add_argument("--output-json", default=None, help="Output summary & violations JSON path")
    parser.add_argument("--tracker", choices=["bytetrack", "deepsort"], default=None)
    parser.add_argument("--device", default=None, help="auto, cpu, or cuda:0")
    parser.add_argument(
        "--no-db", action="store_true", help="Run standalone without database writes"
    )
    args = parser.parse_args()

    cfg = load_pipeline_config(args.camera_config)
    if args.tracker:
        cfg.setdefault("tracking", {})["backend"] = args.tracker
    if args.device:
        cfg.setdefault("detection", {})["device"] = args.device

    weights_path = Path(cfg["detection"]["weights"])
    if not weights_path.exists() and weights_path.name in {
        "yolo11n.pt",
        "yolo11s.pt",
        "yolo11m.pt",
    }:
        downloaded = download_yolo_weights(weights_path.name)
        cfg["detection"]["weights"] = str(downloaded)

    pipeline = TrafficPipeline(cfg)
    summary = pipeline.run(
        args.source,
        source_type="file",
        save_output=args.save_output,
        install_signal_handlers=True,
    )

    json_path = (
        Path(args.output_json) if args.output_json else Path(args.save_output).with_suffix(".json")
    )
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Processed {summary['frames_processed']} frames at {summary['avg_fps']} FPS")
    print(f"Counts: {summary['counts']}")
    print(f"Annotated video: {args.save_output}")
    print(f"Summary JSON: {json_path}")


if __name__ == "__main__":
    main()
