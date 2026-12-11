"""Rule 1: Red-light jumping detection."""

from trafficeye.detection.class_map import VEHICLE_CLASSES
from trafficeye.geometry.zones import point_in_polygon, polyline_crossing_sign
from trafficeye.tracking.base import Track
from trafficeye.violations.base_rule import BaseViolationRule, FrameContext, ViolationCandidate


class RedLightRule(BaseViolationRule):
    """Detects vehicles crossing the stop line and entering the junction while signal is RED."""

    code = "RED_LIGHT"
    name = "Red-Light Jumping"
    default_enabled = True

    def evaluate(self, track: Track, ctx: FrameContext) -> ViolationCandidate | None:
        """Trigger when a vehicle crosses stop_line during RED and enters red_light_zone."""
        if track.class_name not in VEHICLE_CLASSES:
            return None

        excluded = set(self.thresholds.get("excluded_classes", []))
        if track.class_name in excluded:
            return None

        cal = ctx.calibration
        if len(cal.stop_line) < 2:
            return None

        pt = track.bottom_center
        in_red_zone = (
            point_in_polygon(pt, cal.red_light_zone) if len(cal.red_light_zone) >= 3 else True
        )

        # Track whether vehicle was already past the stop line before signal became RED
        if ctx.signal_state != "RED":
            if in_red_zone and track.state.get("rl_crossed_on_green") is None:
                track.state["rl_already_past_on_non_red"] = True
            return None

        # Signal is RED
        if track.state.get("rl_already_past_on_non_red"):
            return None

        grace_s = float(self.thresholds.get("red_light_grace_seconds", 0.5))
        if ctx.signal_red_duration_s < grace_s:
            # During grace window: if already inside zone when red began, exempt it
            if in_red_zone:
                track.state["rl_already_past_on_non_red"] = True
            return None

        if len(track.center_history) >= 2:
            prev_pt = (track.center_history[-2][0], track.center_history[-2][1])
            curr_pt = (track.center_history[-1][0], track.center_history[-1][1])
            sign = polyline_crossing_sign(prev_pt, curr_pt, cal.stop_line)
            if sign > 0:
                track.state["rl_crossed_on_red"] = True
                track.state["rl_cross_ts"] = ctx.timestamp

        if track.state.get("rl_crossed_on_red") and in_red_zone and not track.state.get("rl_fired"):
            track.state["rl_fired"] = True
            cross_ts = track.state.get("rl_cross_ts", ctx.timestamp)
            return ViolationCandidate(
                violation_code=self.code,
                track_id=track.track_id,
                vehicle_type=track.class_name,
                confidence=round(min(0.99, max(0.5, track.confidence)), 4),
                reason=(
                    f"Crossed stop line at {cross_ts.strftime('%H:%M:%S.%f')[:-4]} "
                    f"while signal RED for {ctx.signal_red_duration_s:.1f}s"
                ),
                detected_at=ctx.timestamp,
                signal_state=ctx.signal_state,
                plate_number=track.best_plate,
                plate_confidence=track.best_plate_confidence or None,
                details={
                    "red_duration_s": round(ctx.signal_red_duration_s, 2),
                    "grace_seconds": grace_s,
                    "cross_time": cross_ts.isoformat(),
                },
            )
        return None
