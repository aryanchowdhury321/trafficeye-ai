"""Threaded video source reader supporting local files, RTSP streams, and webcams."""

import logging
import queue
import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from enum import StrEnum

import cv2
import numpy as np

from trafficeye.pipeline.ring_buffer import FrameRingBuffer, TimestampedFrame

logger = logging.getLogger(__name__)


class SourceStatus(StrEnum):
    """Operational state of the video capture stream."""

    ONLINE = "online"
    OFFLINE = "offline"
    ERROR = "error"
    STOPPED = "stopped"


class FrameReader:
    """Threaded reader with bounded queue, RTSP reconnect backoff, and ring buffer."""

    def __init__(
        self,
        source: str | int,
        *,
        source_type: str = "file",
        process_width: int = 1280,
        process_height: int = 720,
        frame_skip: int = 1,
        queue_size: int = 32,
        pre_event_seconds: float = 5.0,
        reconnect_initial_delay_s: float = 1.0,
        reconnect_max_delay_s: float = 30.0,
    ) -> None:
        self.source = source
        self.source_type = source_type
        self.process_width = process_width
        self.process_height = process_height
        self.frame_skip = max(1, frame_skip)
        self.is_live = source_type in {"rtsp", "webcam"}
        self.reconnect_initial_delay_s = reconnect_initial_delay_s
        self.reconnect_max_delay_s = reconnect_max_delay_s

        self._queue: queue.Queue[TimestampedFrame | None] = queue.Queue(maxsize=max(2, queue_size))
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.status: SourceStatus = SourceStatus.STOPPED
        self.last_error: str | None = None
        self.fps: float = 25.0
        self.total_frames: int = 0
        self.dropped_frames: int = 0
        self.ring_buffer = FrameRingBuffer(max_seconds=pre_event_seconds, fps=self.fps)
        self._video_start_time = datetime.now(UTC)

    def _open_capture(self) -> cv2.VideoCapture:
        src: str | int = int(self.source) if self.source_type == "webcam" else str(self.source)
        cap = cv2.VideoCapture(src)
        return cap

    def start(self) -> "FrameReader":
        """Start the background capture thread."""
        if self._thread is not None and self._thread.is_alive():
            return self
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._capture_loop, name="FrameReader", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        """Signal the capture thread to stop and wait briefly for exit."""
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self.status = SourceStatus.STOPPED

    def _enqueue_frame(self, item: TimestampedFrame) -> None:
        if self.is_live:
            if self._queue.full():
                try:
                    self._queue.get_nowait()
                    self.dropped_frames += 1
                except queue.Empty:
                    pass
            self._queue.put(item, timeout=0.5)
        else:
            while not self._stop_event.is_set():
                try:
                    self._queue.put(item, timeout=0.2)
                    break
                except queue.Full:
                    continue

    def _resize_for_processing(self, frame: np.ndarray) -> np.ndarray:
        h, w = frame.shape[:2]
        if w == self.process_width and h == self.process_height:
            return frame.copy()
        return cv2.resize(
            frame, (self.process_width, self.process_height), interpolation=cv2.INTER_LINEAR
        )

    def _capture_loop(self) -> None:
        backoff = self.reconnect_initial_delay_s
        frame_idx = 0

        while not self._stop_event.is_set():
            cap = self._open_capture()
            if not cap.isOpened():
                self.status = SourceStatus.ERROR if self.is_live else SourceStatus.OFFLINE
                self.last_error = f"Unable to open video source: {self.source}"
                logger.warning(self.last_error)
                cap.release()
                if not self.is_live:
                    break
                time.sleep(backoff)
                backoff = min(self.reconnect_max_delay_s, backoff * 2.0)
                continue

            self.status = SourceStatus.ONLINE
            self.last_error = None
            backoff = self.reconnect_initial_delay_s
            reported_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            if reported_fps > 1.0 and reported_fps <= 120.0:
                self.fps = reported_fps
            self.total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            self.ring_buffer = (
                FrameRingBuffer(
                    max_seconds=max(1.0, len(self.ring_buffer) / max(1.0, self.fps)),
                    fps=self.fps,
                )
                if self.ring_buffer is None
                else self.ring_buffer
            )

            try:
                while not self._stop_event.is_set():
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        if not self.is_live:
                            break
                        self.status = SourceStatus.OFFLINE
                        self.last_error = "Stream read failed; reconnecting"
                        logger.warning(self.last_error)
                        break

                    if frame_idx % self.frame_skip != 0:
                        frame_idx += 1
                        continue

                    ts = (
                        datetime.now(UTC)
                        if self.is_live
                        else self._video_start_time
                        + timedelta(seconds=frame_idx / max(1.0, self.fps))
                    )
                    proc = self._resize_for_processing(frame)
                    tf = TimestampedFrame(
                        frame_index=frame_idx,
                        timestamp=ts,
                        process_frame=proc,
                        original_frame=frame,
                    )
                    self.ring_buffer.push(tf)
                    self._enqueue_frame(tf)
                    frame_idx += 1
            finally:
                cap.release()

            if not self.is_live:
                break
            time.sleep(backoff)
            backoff = min(self.reconnect_max_delay_s, backoff * 2.0)

        # Push sentinel so consumer iteration terminates cleanly
        while not self._stop_event.is_set():
            try:
                self._queue.put(None, timeout=0.2)
                break
            except queue.Full:
                if self.is_live:
                    try:
                        self._queue.get_nowait()
                    except queue.Empty:
                        pass
        if self._stop_event.is_set():
            try:
                self._queue.put_nowait(None)
            except queue.Full:
                pass

    def __iter__(self) -> Iterator[TimestampedFrame]:
        self.start()
        while True:
            item = self._queue.get()
            if item is None:
                break
            yield item
