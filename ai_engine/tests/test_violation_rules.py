"""Unit tests for all violation rules, RuleRegistry, and ViolationDeduplicator."""

from collections import deque
from datetime import UTC, datetime, timedelta

import numpy as np

from trafficeye.geometry.zones import CameraCalibration, LaneConfig, SpeedCalibration
from trafficeye.helmet.helmet_detector import HelmetDetector
from trafficeye.helmet.rider_association import RiderGroup, RiderInfo
from trafficeye.tracking.base import Track
from trafficeye.violations.base_rule import FrameContext, ViolationCandidate
from trafficeye.violations.dedup import ViolationDeduplicator
from trafficeye.violations.no_helmet import NoHelmetRule
from trafficeye.violations.over_speed import OverSpeedRule
from trafficeye.violations.red_light import RedLightRule
from trafficeye.violations.registry import default_rule_registry
from trafficeye.violations.stop_line import StopLineRule
from trafficeye.violations.triple_riding import TripleRidingRule
from trafficeye.violations.wrong_way import WrongWayRule


def _make_ctx(
    *,
    calibration: CameraCalibration,
    signal_state: str = "RED",
    red_dur: float = 2.0,
    ts: datetime | None = None,
    rider_groups: dict[int, RiderGroup] | None = None,
    helmet_detector: HelmetDetector | None = None,
) -> FrameContext:
    return FrameContext(
        frame=np.zeros((720, 1280, 3), dtype=np.uint8),
        original_frame=np.zeros((720, 1280, 3), dtype=np.uint8),
        frame_index=0,
        timestamp=ts or datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC),
        calibration=calibration,
        signal_state=signal_state,
        signal_red_duration_s=red_dur,
        detections=[],
        tracks=[],
        rider_groups=rider_groups or {},
        helmet_detector=helmet_detector,
    )


def test_red_light_rule_scenarios() -> None:
    cal = CameraCalibration(
        stop_line=[(100.0, 300.0), (500.0, 300.0)],
        red_light_zone=[(100.0, 300.0), (500.0, 300.0), (500.0, 600.0), (100.0, 600.0)],
    )
    rule = RedLightRule(thresholds={"red_light_grace_seconds": 0.5})
    t0 = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)

    # 1) Crossing during RED after grace -> VIOLATION
    trk1 = Track(
        track_id=1, class_id=2, class_name="car", bbox=(200, 240, 260, 290), confidence=0.9
    )
    trk1.center_history.append((230.0, 265.0, t0))
    assert (
        rule.evaluate(trk1, _make_ctx(calibration=cal, signal_state="RED", red_dur=1.5, ts=t0))
        is None
    )
    trk1.bbox = (200, 310, 260, 360)
    trk1.center_history.append((230.0, 335.0, t0 + timedelta(milliseconds=100)))
    cand = rule.evaluate(trk1, _make_ctx(calibration=cal, signal_state="RED", red_dur=1.6, ts=t0))
    assert cand is not None
    assert cand.violation_code == "RED_LIGHT"

    # 2) Crossing during GREEN -> NO VIOLATION
    trk2 = Track(
        track_id=2, class_id=2, class_name="car", bbox=(200, 240, 260, 290), confidence=0.9
    )
    trk2.center_history.append((230.0, 265.0, t0))
    assert (
        rule.evaluate(trk2, _make_ctx(calibration=cal, signal_state="GREEN", red_dur=0.0)) is None
    )
    trk2.bbox = (200, 310, 260, 360)
    trk2.center_history.append((230.0, 335.0, t0))
    assert (
        rule.evaluate(trk2, _make_ctx(calibration=cal, signal_state="GREEN", red_dur=0.0)) is None
    )

    # 3) Already past stop line before RED -> NO VIOLATION
    trk3 = Track(
        track_id=3, class_id=2, class_name="car", bbox=(200, 310, 260, 360), confidence=0.9
    )
    trk3.center_history.append((230.0, 335.0, t0))
    assert (
        rule.evaluate(trk3, _make_ctx(calibration=cal, signal_state="GREEN", red_dur=0.0)) is None
    )
    trk3.bbox = (200, 340, 260, 390)
    trk3.center_history.append((230.0, 365.0, t0))
    assert rule.evaluate(trk3, _make_ctx(calibration=cal, signal_state="RED", red_dur=2.0)) is None


def test_wrong_way_rule_scenarios() -> None:
    cal = CameraCalibration(
        lanes=[
            LaneConfig(
                name="Northbound",
                polygon=[(100.0, 100.0), (400.0, 100.0), (400.0, 600.0), (100.0, 600.0)],
                allowed_direction=(0.0, 1.0),  # downward (+y)
            )
        ]
    )
    rule = WrongWayRule(
        thresholds={
            "wrong_way_window_k": 10,
            "wrong_way_min_displacement_px": 15.0,
            "wrong_way_angle_deg": 120.0,
            "wrong_way_consecutive_frames": 5,
        }
    )
    t0 = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)

    # Wrong-way (moving upward -y)
    trk_wrong = Track(
        track_id=10, class_id=2, class_name="car", bbox=(200, 450, 260, 510), confidence=0.9
    )
    fired = None
    for i in range(12):
        y = 500.0 - i * 8.0
        trk_wrong.bbox = (200.0, y - 40.0, 260.0, y)
        trk_wrong.center_history.append((230.0, y - 20.0, t0 + timedelta(milliseconds=i * 40)))
        res = rule.evaluate(trk_wrong, _make_ctx(calibration=cal, signal_state="GREEN"))
        if res is not None:
            fired = res
    assert fired is not None
    assert fired.violation_code == "WRONG_WAY"

    # Stationary jittering vehicle -> NO VIOLATION
    trk_jitter = Track(
        track_id=11, class_id=2, class_name="car", bbox=(200, 250, 260, 310), confidence=0.9
    )
    for i in range(15):
        dy = 2.0 if i % 2 == 0 else -2.0
        trk_jitter.center_history.append((230.0, 280.0 + dy, t0))
        assert rule.evaluate(trk_jitter, _make_ctx(calibration=cal, signal_state="GREEN")) is None


def test_no_helmet_rule_and_extensible_rules() -> None:
    cal = CameraCalibration(
        stop_line=[(100.0, 300.0), (500.0, 300.0)],
        speed_calibration=SpeedCalibration(
            line_a=[(100.0, 200.0), (500.0, 200.0)],
            line_b=[(100.0, 400.0), (500.0, 400.0)],
            distance_meters=20.0,
        ),
    )

    # NoHelmetRule with pre-populated 6/10 hits
    hd = HelmetDetector(window_frames=10, min_hits=6, confidence=0.4)
    moto = Track(
        track_id=20, class_id=3, class_name="motorcycle", bbox=(200, 200, 260, 310), confidence=0.9
    )
    group = RiderGroup(
        motorcycle_track=moto,
        riders=[RiderInfo(bbox=(210, 150, 250, 280), role="driver", confidence=0.9)],
    )
    moto.state["helmet_history"] = {"driver_0": deque([("no_helmet", 0.85)] * 6, maxlen=10)}
    # Force empty riders list in evaluate_group only via override? Instead evaluate_group appends current frame (unknown -> 6 of 7 still >= 6!)
    nh_rule = NoHelmetRule()
    ctx = _make_ctx(calibration=cal, rider_groups={20: group}, helmet_detector=hd)
    nh_cand = nh_rule.evaluate(moto, ctx)
    assert nh_cand is not None
    assert nh_cand.violation_code == "NO_HELMET"
    assert nh_cand.details["rider_count"] == 1

    # TripleRidingRule (3 riders)
    moto3 = Track(
        track_id=21, class_id=3, class_name="motorcycle", bbox=(200, 200, 260, 310), confidence=0.9
    )
    group3 = RiderGroup(
        motorcycle_track=moto3,
        riders=[
            RiderInfo((205, 150, 235, 280), "driver", 0.9),
            RiderInfo((225, 150, 250, 280), "pillion", 0.9),
            RiderInfo((240, 150, 265, 280), "pillion", 0.9),
        ],
    )
    tr_rule = TripleRidingRule(thresholds={"triple_riding_window": 5, "triple_riding_min_hits": 3})
    tr_fired = None
    for _ in range(3):
        tr_fired = tr_rule.evaluate(moto3, _make_ctx(calibration=cal, rider_groups={21: group3}))
    assert tr_fired is not None
    assert tr_fired.violation_code == "TRIPLE_RIDING"

    # OverSpeedRule
    os_rule = OverSpeedRule(thresholds={"speed_limit_kmh": 50.0})
    car = Track(
        track_id=22, class_id=2, class_name="car", bbox=(200, 200, 260, 260), confidence=0.9
    )
    car.state["estimated_speed_kmh"] = 78.4
    os_cand = os_rule.evaluate(car, _make_ctx(calibration=cal))
    assert os_cand is not None
    assert os_cand.violation_code == "OVER_SPEED"

    # StopLineRule
    sl_rule = StopLineRule()
    car_sl = Track(
        track_id=23, class_id=2, class_name="car", bbox=(200, 270, 260, 320), confidence=0.9
    )
    for _ in range(8):
        car_sl.center_history.append((230.0, 295.0, datetime.now(UTC)))
    sl_cand = sl_rule.evaluate(car_sl, _make_ctx(calibration=cal, signal_state="RED"))
    assert sl_cand is not None
    assert sl_cand.violation_code == "STOP_LINE"


def test_registry_and_deduplicator() -> None:
    registry = default_rule_registry()
    assert len(registry.available_codes()) == 6
    default_active = {r.code for r in registry.build_enabled()}
    assert default_active == {"RED_LIGHT", "WRONG_WAY", "NO_HELMET"}

    dedup = ViolationDeduplicator(cooldown_seconds=120.0)
    t0 = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)
    c1 = ViolationCandidate("RED_LIGHT", 1, "car", 0.9, "r", t0, "RED", plate_number="MH12AB1234")
    c2_same_track = ViolationCandidate(
        "RED_LIGHT", 1, "car", 0.9, "r", t0, "RED", plate_number="MH12AB1234"
    )
    c3_new_track_same_plate = ViolationCandidate(
        "RED_LIGHT",
        99,
        "car",
        0.9,
        "r",
        t0 + timedelta(seconds=30),
        "RED",
        plate_number="MH12AB1234",
    )
    c4_after_cooldown = ViolationCandidate(
        "RED_LIGHT",
        105,
        "car",
        0.9,
        "r",
        t0 + timedelta(seconds=130),
        "RED",
        plate_number="MH12AB1234",
    )

    assert dedup.should_accept(c1) is True
    assert dedup.should_accept(c2_same_track) is False
    assert dedup.should_accept(c3_new_track_same_plate) is False
    assert dedup.should_accept(c4_after_cooldown) is True
