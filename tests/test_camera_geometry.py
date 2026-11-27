import math

import pytest

from fall_core.camera_geometry import framing, guide, min_distance_m

CAM = {"height_m": 0.065, "pitch_deg": 0.0, "vfov_deg": 41.0, "person_height_m": 1.7}


def test_min_distance_front_camera():
    # 어깨(1.394 m)가 화면 위 끝(위로 20.5도) 안에 들어오는 거리
    assert min_distance_m(CAM, 1.394) == pytest.approx((1.394 - 0.065) / math.tan(math.radians(20.5)))


def test_tilt_up_shortens_distance_and_down_lengthens():
    up = dict(CAM, pitch_deg=10.0)
    down = dict(CAM, pitch_deg=-10.0)
    assert min_distance_m(up, 1.7) < min_distance_m(CAM, 1.7) < min_distance_m(down, 1.7)


def test_guide_numbers():
    g = guide(CAM)
    assert 3.0 < g["standing_min_m"] < g["full_body_min_m"] < 5.0


def _k(visible):
    return [[0.0, 0.0, 0.9 if i in visible else 0.1] for i in range(17)]


def test_framing_too_close_when_only_legs_visible():
    assert framing(_k({11, 12, 13, 14, 15, 16}), 0.5) == "TOO_CLOSE"


def test_framing_ok_with_shoulders():
    assert framing(_k({5, 6, 11, 12, 13, 14, 15, 16}), 0.5) == "OK"
    assert framing(_k({0, 5, 6}), 0.5) == "OK"            # 상반신만 보여도 위가 잘린 것은 아님
    assert framing([], 0.5) == "UNKNOWN"
