from fall_core.pose_judge import PoseJudge, parse_status


def st(*tracks):
    return {"tracks": list(tracks)}


LYING = {"posture_family": "LYING", "mode": "NORMAL"}
STAND = {"posture_family": "STAND", "mode": "NORMAL"}
POST_FALL_SIT = {"posture_family": "SIT", "mode": "POST_FALL"}


def test_lying_after_enough_frames():
    j = PoseJudge(window_s=6, lying_frames=3)
    assert j.request(0) is None
    assert j.on_status(st(LYING)) is None
    assert j.on_status(st(LYING)) is None
    assert j.on_status(st(LYING)) == "lying"
    assert not j.active


def test_not_lying_when_person_seen():
    j = PoseJudge(window_s=6, lying_frames=3)
    j.request(0)
    j.on_status(st(STAND))
    assert j.tick(5.9) is None
    assert j.tick(6.0) == "not_lying"


def test_timeout_when_nobody():
    j = PoseJudge(window_s=6)
    j.request(0)
    j.on_status(st())
    assert j.tick(6.0) == "timeout"


def test_post_fall_non_standing_counts_as_lying():
    j = PoseJudge(lying_frames=1)
    j.request(0)
    assert j.on_status(st(POST_FALL_SIT)) == "lying"


def test_override():
    j = PoseJudge()
    j.set_override("standing")
    assert j.request(0) == "not_lying"
    j.set_override("lying")
    assert j.request(0) == "lying"
    j.set_override("none")
    assert j.request(0) is None


def test_ignores_status_without_request():
    j = PoseJudge(lying_frames=1)
    assert j.on_status(st(LYING)) is None
    assert j.tick(100) is None


def test_parse_status():
    assert parse_status('{"tracks": []}') == {"tracks": []}
    assert parse_status("oops") is None
    assert parse_status("[1]") is None
