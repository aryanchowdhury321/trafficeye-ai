"""Vehicle counting by class and directional count-line crossing."""

from collections import Counter
from typing import Any

from trafficeye.detection.class_map import VEHICLE_CLASSES
from trafficeye.geometry.zones import Point2D, polyline_crossing_sign
from trafficeye.tracking.base import Track


class VehicleCounter:
    """Tracks unique vehicles seen per class and bidirectional count-line crossings."""

    def __init__(self, count_line: list[Point2D] | None = None) -> None:
        self.count_line = count_line or []
        self._seen_tracks: dict[int, str] = {}
        self._line_crossed_tracks: set[int] = set()
        self.class_counts: Counter[str] = Counter()
        self.line_in: int = 0
        self.line_out: int = 0

    def update(self, tracks: list[Track]) -> dict[str, Any]:
        """Update cumulative class and line-crossing counts from active tracks."""
        for track in tracks:
            if track.class_name not in VEHICLE_CLASSES:
                continue
            if track.track_id not in self._seen_tracks:
                self._seen_tracks[track.track_id] = track.class_name
                self.class_counts[track.class_name] += 1

            if (
                len(self.count_line) >= 2
                and track.track_id not in self._line_crossed_tracks
                and len(track.center_history) >= 2
            ):
                prev_pt = (track.center_history[-2][0], track.center_history[-2][1])
                curr_pt = (track.center_history[-1][0], track.center_history[-1][1])
                sign = polyline_crossing_sign(prev_pt, curr_pt, self.count_line)
                if sign > 0:
                    self.line_in += 1
                    self._line_crossed_tracks.add(track.track_id)
                elif sign < 0:
                    self.line_out += 1
                    self._line_crossed_tracks.add(track.track_id)

        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        """Return JSON-serializable summary of vehicle and line counts."""
        return {
            "total": sum(self.class_counts.values()),
            "by_class": dict(self.class_counts),
            "line_in": self.line_in,
            "line_out": self.line_out,
        }
