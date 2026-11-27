"""pinky-lite 앱의 자세 판정 요청(/act1/pose_request)에 /fall_status 로 답하는 판정기. ROS 없이 시험 가능.

토픽 계약 (pinky-lite docs/TOPICS.md):
  요청  /act1/pose_request  (아무 값)
  결과  /act1/pose_result   "lying" | "not_lying" | "timeout"
  강제  /act1/pose_override "lying" | "standing" | "none"

판정 규칙
  - 요청 후 window_s 초 동안 /fall_status 프레임을 모은다.
  - 누운 프레임이 lying_frames 개 쌓이면 바로 "lying".
      누운 프레임 = 사람 중 하나라도 posture_family 가 LYING,
                    또는 낙상 후(mode=POST_FALL)이고 기립 계열이 아님
  - 시간이 끝났을 때 사람이 한 번이라도 보였으면 "not_lying", 한 번도 안 보였으면 "timeout".
  - override 가 lying/standing 이면 카메라를 보지 않고 바로 답한다.
"""
import json

OVERRIDE = {"lying": "lying", "standing": "not_lying"}


def frame_is_lying(status):
    for t in status.get("tracks") or []:
        fam = t.get("posture_family") or "UNKNOWN"
        if fam == "LYING":
            return True
        if t.get("mode") == "POST_FALL" and fam not in ("STAND", "UNKNOWN"):
            return True
    return False


def frame_has_person(status):
    return bool(status.get("tracks"))


class PoseJudge:
    def __init__(self, window_s=6.0, lying_frames=3):
        self.window_s, self.lying_frames = window_s, lying_frames
        self.override = "none"
        self.req_t = None
        self.seen = 0
        self.lying = 0

    def set_override(self, value):
        v = str(value).strip().lower()
        self.override = v if v in ("lying", "standing") else "none"

    @property
    def active(self):
        return self.req_t is not None

    def request(self, now):
        """요청 시작. override 면 바로 결과를 돌려주고, 아니면 None."""
        if self.override in OVERRIDE:
            self.req_t = None
            return OVERRIDE[self.override]
        self.req_t, self.seen, self.lying = now, 0, 0
        return None

    def on_status(self, status):
        """/fall_status 한 프레임. 결과가 정해지면 문자열, 아니면 None."""
        if not self.active:
            return None
        if frame_has_person(status):
            self.seen += 1
        if frame_is_lying(status):
            self.lying += 1
            if self.lying >= self.lying_frames:
                return self._done("lying")
        return None

    def tick(self, now):
        """시간 초과 확인. 결과가 정해지면 문자열, 아니면 None."""
        if self.active and now - self.req_t >= self.window_s:
            return self._done("not_lying" if self.seen else "timeout")
        return None

    def _done(self, result):
        self.req_t = None
        return result


def parse_status(text):
    try:
        d = json.loads(text)
        return d if isinstance(d, dict) else None
    except (TypeError, ValueError):
        return None
