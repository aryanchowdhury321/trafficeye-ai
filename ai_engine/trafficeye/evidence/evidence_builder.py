"""Tamper-evident violation evidence builder (snapshots, crops, clips, SHA-256, metadata)."""

import hashlib
import json
import logging
import shutil
import subprocess
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from trafficeye.evidence.privacy import BystanderFaceBlurrer
from trafficeye.geometry.zones import CameraCalibration
from trafficeye.pipeline.ring_buffer import TimestampedFrame
from trafficeye.tracking.base import Track
from trafficeye.utils.drawing import draw_calibration_overlays, draw_tracks
from trafficeye.violations.base_rule import ViolationCandidate

logger = logging.getLogger(__name__)


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass(slots=True)
class EvidenceArtifact:
    """Single generated evidence file record."""

    type: str
    path: Path
    relative_path: str
    mime_type: str
    file_size: int
    sha256: str


@dataclass
class PendingClipJob:
    """Tracks post-event frame collection for an active violation clip."""

    violation_id: str
    violation_dir: Path
    relative_dir: str
    pre_frames: list[np.ndarray]
    post_frames: list[np.ndarray] = field(default_factory=list)
    target_post_frames: int = 125
    fps: float = 25.0
    metadata_path: Path | None = None


class EvidenceBuilder:
    """Builds and hashes snapshots, vehicle/plate crops, and async MP4 clips."""

    def __init__(
        self,
        output_dir: str | Path = "evidence",
        *,
        jpeg_quality: int = 90,
        save_video_clip: bool = True,
        post_event_seconds: float = 5.0,
        blur_bystanders: bool = False,
        max_workers: int = 2,
    ) -> None:
        self.output_dir = Path(output_dir)
        self.jpeg_quality = jpeg_quality
        self.save_video_clip = save_video_clip
        self.post_event_seconds = post_event_seconds
        self.blur_bystanders = blur_bystanders
        self._blurrer = BystanderFaceBlurrer() if blur_bystanders else None
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="evidence")
        self._pending_clips: list[PendingClipJob] = []
        self._futures: list[Future[EvidenceArtifact | None]] = []

    def _encode_jpg(self, path: Path, image: np.ndarray) -> EvidenceArtifact:
        path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(path), image, [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality])
        rel = str(path.relative_to(self.output_dir)).replace("\\", "/")
        return EvidenceArtifact(
            type="",
            path=path,
            relative_path=rel,
            mime_type="image/jpeg",
            file_size=path.stat().st_size,
            sha256=sha256_file(path),
        )

    @staticmethod
    def _write_clip_sync(job: PendingClipJob, output_root: Path) -> EvidenceArtifact | None:
        frames = [*job.pre_frames, *job.post_frames]
        if not frames:
            return None
        clip_path = job.violation_dir / "video_clip.mp4"
        h, w = frames[0].shape[:2]
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")  # type: ignore[attr-defined]
        writer = cv2.VideoWriter(str(clip_path), fourcc, max(1.0, job.fps), (w, h))
        for frame in frames:
            if frame.shape[0] != h or frame.shape[1] != w:
                frame = cv2.resize(frame, (w, h))
            writer.write(frame)
        writer.release()

        # Transcode to H.264 if ffmpeg is on PATH so browsers play it natively
        ffmpeg_bin = shutil.which("ffmpeg")
        if ffmpeg_bin:
            tmp_h264 = job.violation_dir / "video_clip_h264.mp4"
            try:
                subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-i",
                        str(clip_path),
                        "-c:v",
                        "libx264",
                        "-preset",
                        "veryfast",
                        "-movflags",
                        "+faststart",
                        str(tmp_h264),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                tmp_h264.replace(clip_path)
            except subprocess.SubprocessError:
                if tmp_h264.exists():
                    tmp_h264.unlink(missing_ok=True)

        digest = sha256_file(clip_path)
        size = clip_path.stat().st_size
        rel = str(clip_path.relative_to(output_root)).replace("\\", "/")

        if job.metadata_path and job.metadata_path.exists():
            try:
                meta = json.loads(job.metadata_path.read_text(encoding="utf-8"))
                meta.setdefault("files", []).append(
                    {
                        "type": "video_clip",
                        "relative_path": rel,
                        "mime_type": "video/mp4",
                        "file_size": size,
                        "sha256": digest,
                    }
                )
                job.metadata_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
            except OSError:
                logger.warning("Could not update metadata.json with clip hash")

        return EvidenceArtifact(
            type="video_clip",
            path=clip_path,
            relative_path=rel,
            mime_type="video/mp4",
            file_size=size,
            sha256=digest,
        )

    def create_evidence(
        self,
        *,
        violation_id: str | None = None,
        camera_id: str,
        camera_name: str,
        candidate: ViolationCandidate,
        track: Track,
        original_frame: np.ndarray,
        process_frame: np.ndarray,
        calibration: CameraCalibration,
        ring_frames: list[TimestampedFrame],
        fps: float = 25.0,
        best_plate_crop: np.ndarray | None = None,
    ) -> tuple[str, list[EvidenceArtifact]]:
        """Write snapshots, crops, metadata JSON, and schedule async clip generation."""
        vid = violation_id or str(uuid.uuid4())
        dt: datetime = candidate.detected_at
        rel_dir = f"{camera_id}/{dt.strftime('%Y')}/{dt.strftime('%m')}/{dt.strftime('%d')}/{vid}"
        vdir = self.output_dir / rel_dir
        vdir.mkdir(parents=True, exist_ok=True)

        # 1. Clean original frame (with optional bystander face blur)
        clean_img = original_frame
        if self._blurrer is not None:
            oh, ow = original_frame.shape[:2]
            ph, pw = process_frame.shape[:2]
            sx, sy = ow / max(1, pw), oh / max(1, ph)
            bx1, by1, bx2, by2 = track.bbox
            clean_img = self._blurrer.blur_bystanders(
                original_frame, (bx1 * sx, by1 * sy, bx2 * sx, by2 * sy)
            )
        orig_art = self._encode_jpg(vdir / "original_frame.jpg", clean_img)
        orig_art.type = "original_frame"

        # 2. Annotated snapshot
        ann_img = process_frame.copy()
        draw_calibration_overlays(ann_img, calibration)
        draw_tracks(ann_img, [track], violating_ids={track.track_id})
        for hx1, hy1, hx2, hy2 in candidate.highlight_boxes:
            cv2.rectangle(ann_img, (int(hx1), int(hy1)), (int(hx2), int(hy2)), (0, 0, 255), 2)
        banner = (
            f"{candidate.violation_code} | {camera_name} | "
            f"Plate: {candidate.plate_number or 'UNREADABLE'} | "
            f"Sig: {candidate.signal_state} | {dt.strftime('%Y-%m-%d %H:%M:%S')}"
        )
        cv2.rectangle(ann_img, (0, 0), (ann_img.shape[1], 36), (127, 29, 29), -1)
        cv2.putText(
            ann_img,
            banner,
            (12, 24),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
        ann_art = self._encode_jpg(vdir / "annotated_snapshot.jpg", ann_img)
        ann_art.type = "annotated_snapshot"

        artifacts: list[EvidenceArtifact] = [ann_art, orig_art]

        # 3. Vehicle crop
        ph, pw = process_frame.shape[:2]
        vx1 = max(0, min(pw - 1, int(track.bbox[0]) - 10))
        vy1 = max(0, min(ph - 1, int(track.bbox[1]) - 10))
        vx2 = max(0, min(pw, int(track.bbox[2]) + 10))
        vy2 = max(0, min(ph, int(track.bbox[3]) + 10))
        if vx2 > vx1 + 4 and vy2 > vy1 + 4:
            veh_art = self._encode_jpg(vdir / "vehicle_crop.jpg", process_frame[vy1:vy2, vx1:vx2])
            veh_art.type = "vehicle_crop"
            artifacts.append(veh_art)

        # 4. Plate crop
        if best_plate_crop is not None and best_plate_crop.size > 0:
            plate_art = self._encode_jpg(vdir / "plate_crop.jpg", best_plate_crop)
            plate_art.type = "plate_crop"
            artifacts.append(plate_art)

        meta_path = vdir / "metadata.json"
        metadata: dict[str, Any] = {
            "violation_id": vid,
            "camera_id": camera_id,
            "camera_name": camera_name,
            "violation_code": candidate.violation_code,
            "vehicle_type": candidate.vehicle_type,
            "track_id": candidate.track_id,
            "plate_number": candidate.plate_number,
            "plate_confidence": candidate.plate_confidence,
            "signal_state": candidate.signal_state,
            "confidence": candidate.confidence,
            "reason": candidate.reason,
            "detected_at": dt.isoformat(),
            "details": candidate.details,
            "files": [
                {
                    "type": a.type,
                    "relative_path": a.relative_path,
                    "mime_type": a.mime_type,
                    "file_size": a.file_size,
                    "sha256": a.sha256,
                }
                for a in artifacts
            ],
        }
        meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

        if self.save_video_clip:
            pre_imgs = [rf.process_frame.copy() for rf in ring_frames]
            if not pre_imgs:
                pre_imgs = [ann_img]
            target_post = max(5, round(self.post_event_seconds * max(1.0, fps)))
            self._pending_clips.append(
                PendingClipJob(
                    violation_id=vid,
                    violation_dir=vdir,
                    relative_dir=rel_dir,
                    pre_frames=pre_imgs,
                    target_post_frames=target_post,
                    fps=fps,
                    metadata_path=meta_path,
                )
            )

        return vid, artifacts

    def feed_post_frame(self, annotated_frame: np.ndarray) -> None:
        """Append subsequent frames to pending violation clips and flush ready jobs."""
        still_pending: list[PendingClipJob] = []
        for job in self._pending_clips:
            job.post_frames.append(annotated_frame.copy())
            if len(job.post_frames) >= job.target_post_frames:
                self._futures.append(
                    self._executor.submit(self._write_clip_sync, job, self.output_dir)
                )
            else:
                still_pending.append(job)
        self._pending_clips = still_pending

    def flush(self) -> list[EvidenceArtifact]:
        """Flush all pending clip jobs (e.g. at end of video) and await completion."""
        for job in self._pending_clips:
            self._futures.append(self._executor.submit(self._write_clip_sync, job, self.output_dir))
        self._pending_clips.clear()

        completed: list[EvidenceArtifact] = []
        for fut in self._futures:
            try:
                res = fut.result(timeout=30.0)
                if res is not None:
                    completed.append(res)
            except Exception:
                logger.exception("Async evidence clip write failed")
        self._futures.clear()
        return completed

    def close(self) -> list[EvidenceArtifact]:
        """Flush all pending clips and shut down executor."""
        clips = self.flush()
        self._executor.shutdown(wait=True)
        return clips
