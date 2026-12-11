"""Stage latency profiling and rolling FPS measurement."""

import time
from collections import defaultdict, deque


class StageTimer:
    """Tracks per-stage execution times and overall pipeline FPS."""

    def __init__(self, window_size: int = 30) -> None:
        self._stage_samples: dict[str, deque[float]] = defaultdict(
            lambda: deque(maxlen=window_size)
        )
        self._frame_times: deque[float] = deque(maxlen=window_size)
        self._last_tick: float | None = None

    def record_stage(self, name: str, elapsed_ms: float) -> None:
        """Record elapsed milliseconds for a named pipeline stage."""
        self._stage_samples[name].append(elapsed_ms)

    def tick_frame(self) -> float:
        """Mark frame completion and return instantaneous FPS."""
        now = time.perf_counter()
        if self._last_tick is not None:
            dt = max(now - self._last_tick, 1e-6)
            self._frame_times.append(dt)
        self._last_tick = now
        return self.fps

    @property
    def fps(self) -> float:
        """Average frames per second over the sliding window."""
        if not self._frame_times:
            return 0.0
        avg_dt = sum(self._frame_times) / len(self._frame_times)
        return 1.0 / max(avg_dt, 1e-6)

    def avg_stage_ms(self, name: str) -> float:
        """Return average latency in milliseconds for a stage."""
        samples = self._stage_samples.get(name)
        if not samples:
            return 0.0
        return sum(samples) / len(samples)

    def summary_ms(self) -> dict[str, float]:
        """Return dictionary of average latencies for all recorded stages."""
        return {name: round(self.avg_stage_ms(name), 2) for name in self._stage_samples}
