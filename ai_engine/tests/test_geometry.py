"""Unit tests for 2D geometry, line crossing, vector angles, and smoothed motion."""

import pytest

from trafficeye.geometry.zones import (
    angle_between_vectors,
    point_in_polygon,
    polyline_crossing_sign,
    segments_intersect,
    smoothed_motion_vector,
)


def test_point_in_polygon() -> None:
    square = [(10.0, 10.0), (100.0, 10.0), (100.0, 100.0), (10.0, 100.0)]
    assert point_in_polygon((50.0, 50.0), square) is True
    assert point_in_polygon((5.0, 50.0), square) is False
    assert point_in_polygon((150.0, 150.0), square) is False


def test_segments_intersect_and_crossing_sign() -> None:
    line = [(0.0, 100.0), (200.0, 100.0)]
    assert segments_intersect((50.0, 80.0), (50.0, 120.0), line[0], line[1]) is True
    assert segments_intersect((50.0, 20.0), (50.0, 80.0), line[0], line[1]) is False

    sign_forward = polyline_crossing_sign((50.0, 80.0), (50.0, 120.0), line)
    sign_reverse = polyline_crossing_sign((50.0, 120.0), (50.0, 80.0), line)
    assert sign_forward != 0
    assert sign_reverse == -sign_forward


def test_angle_between_vectors() -> None:
    assert angle_between_vectors((0.0, 1.0), (0.0, 1.0)) == pytest.approx(0.0, abs=1e-5)
    assert angle_between_vectors((0.0, 1.0), (1.0, 0.0)) == pytest.approx(90.0, abs=1e-5)
    assert angle_between_vectors((0.0, 1.0), (0.0, -1.0)) == pytest.approx(180.0, abs=1e-5)


def test_smoothed_motion_vector() -> None:
    pts = [(100.0, float(10 + i * 5)) for i in range(10)]
    vec, mag = smoothed_motion_vector(pts, k=10)
    assert vec[0] == pytest.approx(0.0, abs=1e-5)
    assert vec[1] > 15.0
    assert mag > 15.0
