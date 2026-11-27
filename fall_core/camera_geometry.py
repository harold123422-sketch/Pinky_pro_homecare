"""핑키 카메라 위치(바닥 근처, 정면)에서 생기는 화면 구도 계산.

핑키 카메라: 바닥에서 약 6.5 cm, 정면(기울임 0도). thresholds.yaml 의 camera 섹션.
  - 정면 카메라라 같은 거리의 관절끼리는 화면 높이 비율이 실제 높이 비율과 같다.
    그래서 '몸통 길이 대비 높이' 규칙(골반 바닥 근처 등)을 그대로 쓸 수 있다.
  - 대신 카메라가 낮아 화면 위쪽 절반만 바닥 위를 보여 준다. 서 있는 사람의 어깨·머리가 보이려면
    꽤 멀리 떨어져야 한다 -> min_distance_m 로 계산해서 안내한다.
"""
import math

# COCO 17 관절 번호
_SHOULDERS = (5, 6)
_LOWER = (11, 12, 13, 14, 15, 16)          # 골반, 무릎, 발목


def min_distance_m(cam, target_height_m):
    """바닥에서 target_height_m 높이의 점이 화면 위쪽 끝 안에 들어오려면 필요한 최소 거리(m)."""
    up = math.radians(cam["vfov_deg"] / 2.0 + cam.get("pitch_deg", 0.0))   # pitch: 위로 들면 +
    if up <= 0:
        return math.inf
    return max(0.0, (target_height_m - cam["height_m"]) / math.tan(up))


def guide(cam):
    """시작할 때 보여 줄 안내 숫자: 어깨까지(서 있음 판정에 필요), 머리까지(전신)."""
    h = cam.get("person_height_m", 1.7)
    return {"standing_min_m": round(min_distance_m(cam, h * 0.82), 1),   # 어깨 높이 ~ 키의 82%
            "full_body_min_m": round(min_distance_m(cam, h), 1)}


def framing(kpts, conf_min):
    """화면 구도 판정. 하체는 보이는데 어깨가 둘 다 안 보이면 TOO_CLOSE (카메라에 너무 가까워 위가 잘림)."""
    if kpts is None or len(kpts) < 17:
        return "UNKNOWN"
    vis = [float(kp[2]) >= conf_min for kp in kpts]
    if any(vis[i] for i in _LOWER) and not any(vis[i] for i in _SHOULDERS):
        return "TOO_CLOSE"
    return "OK"
