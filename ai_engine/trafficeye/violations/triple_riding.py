"""Extensible Rule 5 (disabled by default): Triple riding on a motorcycle."""

from collections import deque

from trafficeye.tracking.base import Track
from trafficeye.violations.base_rule import BaseViolationRule, FrameContext, ViolationCandidate


class TripleRidingRule(BaseViolationRule):
    """Detects motorcycles carrying 3 or more riders over a confirmation window."""

    code = "TRIPLE_RIDING"
    name = "Triple Riding"
    default_enabled = False

    def evaluate(self, track: Track, ctx: FrameContext) -> ViolationCandidate | None:
        """Check sliding window of associated rider counts >= 3."""
        if track.class_name != "motorcycle":
            return None
        group = ctx.rider_groups.get(track.track_id)
        if group is None:
            return None

        window_len = int(self.thresholds.get("triple_riding_window", 8))
        min_hits = int(self.thresholds.get("triple_riding_min_hits", 5))
        buf: deque[int] = track.state.setdefault("tr_counts", deque(maxlen=window_len))
        buf.append(group.rider_count)

        hits = sum(1 for c in buf if c >= 3)
        if hits >= min_hits and not track.state.get("tr_fired"):
            track.state["tr_fired"] = True
            return ViolationCandidate(
                violation_code=self.code,
                track_id=track.track_id,
                vehicle_type=track.class_name,
                confidence=round(min(0.95, max(0.6, track.confidence)), 4),
                reason=f"Detected {group.rider_count} riders on motorcycle (>= 3)",
                detected_at=ctx.timestamp,
                signal_state=ctx.signal_state,
                plate_number=track.best_plate,
                plate_confidence=track.best_plate_confidence or None,
                details={"rider_count": group.rider_count},
            )
        return None
