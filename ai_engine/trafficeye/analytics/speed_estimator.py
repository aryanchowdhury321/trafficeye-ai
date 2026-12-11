"""Two-line calibrated speed estimator (km/h)."""

from trafficeye.geometry.zones import SpeedCalibration, polyline_crossing_sign
from trafficeye.tracking.base import Track


class SpeedEstimator:
    """Estimates vehicle speed in km/h from crossings of two calibrated reference lines."""

    def __init__(self, calibration: SpeedCalibration | None) -> None:
        self.calibration = calibration

    def update(self, track: Track) -> float | None:
        """Update crossing timestamps for track and return speed in km/h once both lines crossed."""
        if (
            self.calibration is None
            or len(self.calibration.line_a) < 2
            or len(self.calibration.line_b) < 2
            or len(track.center_history) < 2
        ):
            return None

        prev_pt = (track.center_history[-2][0], track.center_history[-2][1])
        curr_pt = (track.center_history[-1][0], track.center_history[-1][1])
        curr_ts = track.center_history[-1][2]

        if (
            "speed_t_a" not in track.state
            and polyline_crossing_sign(prev_pt, curr_pt, self.calibration.line_a) != 0
        ):
            track.state["speed_t_a"] = curr_ts

        if (
            "speed_t_b" not in track.state
            and polyline_crossing_sign(prev_pt, curr_pt, self.calibration.line_b) != 0
        ):
            track.state["speed_t_b"] = curr_ts

        if "speed_t_a" in track.state and "speed_t_b" in track.state:
            dt = abs((track.state["speed_t_b"] - track.state["speed_t_a"]).total_seconds())
            if dt >= 0.05:
                speed_mps = self.calibration.distance_meters / dt
                speed_kmh = float(round(speed_mps * 3.6, 2))
                track.state["estimated_speed_kmh"] = speed_kmh
                return speed_kmh
        return None
