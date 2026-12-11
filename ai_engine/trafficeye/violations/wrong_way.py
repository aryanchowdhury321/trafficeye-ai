"""Rule 2: Wrong-way driving detection inside calibrated directional lanes."""

from trafficeye.detection.class_map import VEHICLE_CLASSES
from trafficeye.geometry.zones import (
    angle_between_vectors,
    point_in_polygon,
    smoothed_motion_vector,
)
from trafficeye.tracking.base import Track
from trafficeye.violations.base_rule import BaseViolationRule, FrameContext, ViolationCandidate


class WrongWayRule(BaseViolationRule):
    """Detects vehicles travelling opposite to a calibrated lane's allowed direction."""

    code = "WRONG_WAY"
    name = "Wrong-Way Driving"
    default_enabled = True

    def evaluate(self, track: Track, ctx: FrameContext) -> ViolationCandidate | None:
        """Evaluate smoothed motion vector against containing lane's allowed_direction."""
        if track.class_name not in VEHICLE_CLASSES:
            return None

        lanes = ctx.calibration.lanes
        if not lanes:
            return None

        k = int(self.thresholds.get("wrong_way_window_k", 10))
        min_disp = float(self.thresholds.get("wrong_way_min_displacement_px", 15.0))
        angle_thresh = float(self.thresholds.get("wrong_way_angle_deg", 120.0))
        min_consec = int(self.thresholds.get("wrong_way_consecutive_frames", 12))

        if len(track.center_history) < max(3, min(k, 5)):
            return None

        pt = track.bottom_center
        active_lane = None
        for lane in lanes:
            if point_in_polygon(pt, lane.polygon):
                active_lane = lane
                break

        if active_lane is None:
            track.state["ww_streak"] = 0
            return None

        pts = [(p[0], p[1]) for p in track.center_history]
        motion_vec, disp = smoothed_motion_vector(pts, k=k)
        if disp < min_disp:
            return None

        angle = angle_between_vectors(motion_vec, active_lane.allowed_direction)
        if angle > angle_thresh:
            streak = int(track.state.get("ww_streak", 0)) + 1
            track.state["ww_streak"] = streak
            if streak >= min_consec and not track.state.get("ww_fired"):
                track.state["ww_fired"] = True
                return ViolationCandidate(
                    violation_code=self.code,
                    track_id=track.track_id,
                    vehicle_type=track.class_name,
                    confidence=round(min(0.98, max(0.6, track.confidence)), 4),
                    reason=(
                        f"Wrong-way motion in '{active_lane.name}' "
                        f"(heading angle {angle:.1f} deg > {angle_thresh:.0f} deg for {streak} frames)"
                    ),
                    detected_at=ctx.timestamp,
                    signal_state=ctx.signal_state,
                    plate_number=track.best_plate,
                    plate_confidence=track.best_plate_confidence or None,
                    details={
                        "lane_name": active_lane.name,
                        "angle_deg": round(angle, 2),
                        "displacement_px": round(disp, 2),
                        "consecutive_frames": streak,
                    },
                )
        else:
            track.state["ww_streak"] = 0
        return None
