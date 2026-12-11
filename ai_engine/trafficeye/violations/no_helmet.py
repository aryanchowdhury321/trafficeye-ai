"""Rule 3: Riding without a protective helmet."""

from trafficeye.geometry.zones import point_in_polygon
from trafficeye.tracking.base import Track
from trafficeye.violations.base_rule import BaseViolationRule, FrameContext, ViolationCandidate


class NoHelmetRule(BaseViolationRule):
    """Detects motorcycle riders confirmed without a helmet over a sliding frame window."""

    code = "NO_HELMET"
    name = "Riding Without Helmet"
    default_enabled = True

    def evaluate(self, track: Track, ctx: FrameContext) -> ViolationCandidate | None:
        """Check rider association and sliding-window helmet decision for motorcycle tracks."""
        if track.class_name != "motorcycle" or ctx.helmet_detector is None:
            return None

        if len(ctx.calibration.no_helmet_zone) >= 3 and not point_in_polygon(
            track.bottom_center, ctx.calibration.no_helmet_zone
        ):
            return None

        group = ctx.rider_groups.get(track.track_id)
        if group is None or group.rider_count == 0:
            return None

        decision = ctx.helmet_detector.evaluate_group(ctx.frame, group)
        track.state["rider_count"] = decision.rider_count

        if decision.confirmed_no_helmet and not track.state.get("nh_fired"):
            track.state["nh_fired"] = True
            return ViolationCandidate(
                violation_code=self.code,
                track_id=track.track_id,
                vehicle_type=track.class_name,
                confidence=decision.confidence,
                reason=(
                    f"Rider ({decision.offending_role}) detected without helmet "
                    f"on motorcycle (total riders: {decision.rider_count})"
                ),
                detected_at=ctx.timestamp,
                signal_state=ctx.signal_state,
                plate_number=track.best_plate,
                plate_confidence=track.best_plate_confidence or None,
                details={
                    "offending_role": decision.offending_role,
                    "rider_count": decision.rider_count,
                },
                highlight_boxes=decision.head_boxes,
            )
        return None
