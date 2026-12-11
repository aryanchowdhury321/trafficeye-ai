"""Extensible Rule 6 (disabled by default): Stopping on or over the stop line on RED."""

from trafficeye.detection.class_map import VEHICLE_CLASSES
from trafficeye.geometry.zones import smoothed_motion_vector
from trafficeye.tracking.base import Track
from trafficeye.violations.base_rule import BaseViolationRule, FrameContext, ViolationCandidate


class StopLineRule(BaseViolationRule):
    """Detects vehicles stationary on top of the stop line while signal is RED."""

    code = "STOP_LINE"
    name = "Stop-Line Crossing"
    default_enabled = False

    def evaluate(self, track: Track, ctx: FrameContext) -> ViolationCandidate | None:
        """Fire if vehicle bounding box straddles stop_line y-band and is stationary during RED."""
        if track.class_name not in VEHICLE_CLASSES or ctx.signal_state != "RED":
            return None
        if len(ctx.calibration.stop_line) < 2 or len(track.center_history) < 8:
            return None

        line_y_min = min(p[1] for p in ctx.calibration.stop_line) - 10.0
        line_y_max = max(p[1] for p in ctx.calibration.stop_line) + 10.0
        _, y1, _, y2 = track.bbox
        overlaps_line = y1 <= line_y_max and y2 >= line_y_min

        pts = [(p[0], p[1]) for p in track.center_history]
        _, disp = smoothed_motion_vector(pts, k=8)
        is_stationary = disp < 6.0

        if overlaps_line and is_stationary and not track.state.get("sl_fired"):
            track.state["sl_fired"] = True
            return ViolationCandidate(
                violation_code=self.code,
                track_id=track.track_id,
                vehicle_type=track.class_name,
                confidence=round(min(0.92, max(0.55, track.confidence)), 4),
                reason="Vehicle stopped on/over the stop line while signal RED",
                detected_at=ctx.timestamp,
                signal_state=ctx.signal_state,
                plate_number=track.best_plate,
                plate_confidence=track.best_plate_confidence or None,
                details={"displacement_px": round(disp, 2)},
            )
        return None
