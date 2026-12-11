"""Thread-safe frame ring buffer for pre- and post-violation evidence video clips."""

from collections import deque
from dataclasses import dataclass
from datetime import datetime
from threading import Lock

import numpy as np


@dataclass(slots=True)
class TimestampedFrame:
    """Single video frame paired with its original resolution image and capture timestamp."""

    frame_index: int
    timestamp: datetime
    process_frame: np.ndarray
    original_frame: np.ndarray


class FrameRingBuffer:
    """Fixed-duration ring buffer retaining the most recent frames for clip export."""

    def __init__(self, max_seconds: float = 5.0, fps: float = 25.0) -> None:
        capacity = max(10, round(max_seconds * max(1.0, fps)))
        self._buffer: deque[TimestampedFrame] = deque(maxlen=capacity)
        self._lock = Lock()

    def push(self, frame: TimestampedFrame) -> None:
        """Append a frame to the ring buffer."""
        with self._lock:
            self._buffer.append(frame)

    def snapshot(self) -> list[TimestampedFrame]:
        """Return a shallow copy of buffered frames in chronological order."""
        with self._lock:
            return list(self._buffer)

    def __len__(self) -> int:
        with self._lock:
            return len(self._buffer)
