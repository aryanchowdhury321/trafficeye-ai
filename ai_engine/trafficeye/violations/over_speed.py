"""Extensible Rule 4 (disabled by default): Over-speeding via two-line calibration."""

from trafficeye.detection.class_map import VEHICLE_CLASSES
from trafficeye.tracking.base import Track
from trafficeye.violations.base_rule import BaseViolationRule, FrameContext, ViolationCandidate


class OverSpeedRule(BaseViolationRule):
    """Detects vehicles exceeding configured speed_limit_kmh between calibrated lines."""

    code = "OVER_SPEED"
    name = "Over-Speeding"
    default_enabled = False

    def evaluate(self, track: Track, ctx: FrameContext) -> ViolationCandidate | None:
        """Check estimated speed stored on track state by SpeedEstimator."""
        if track.class_name not in VEHICLE_CLASSES:
            return None
        speed_kmh = track.state.get("estimated_speed_kmh")
        if speed_kmh is None or track.state.get("os_fired"):
            return None

        limit = float(self.thresholds.get("speed_limit_kmh", 60.0))
        if float(speed_kmh) > limit:
            track.state["os_fired"] = True
            return ViolationCandidate(
                violation_code=self.code,
                track_id=track.track_id,
                vehicle_type=track.class_name,
                confidence=round(min(0.95, max(0.6, track.confidence)), 4),
                reason=f"Estimated speed {float(speed_kmh):.1f} km/h exceeded limit {limit:.1f} km/h",
                detected_at=ctx.timestamp,
                signal_state=ctx.signal_state,
                plate_number=track.best_plate,
                plate_confidence=track.best_plate_confidence or None,
                details={"speed_kmh": float(speed_kmh), "speed_limit_kmh": limit},
            )
        return None
