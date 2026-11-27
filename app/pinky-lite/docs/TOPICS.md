# 토픽 계약 (두 앱이 쓰는 것만)

기존 `INTERFACE.md` v1.1 에서 이 레포의 두 앱이 실제로 읽고 쓰는 부분만 옮겼다. **값이 다르면 앱이 아니라 이 표를 먼저 고친다.**
모든 토픽은 `std_msgs/String` (JSON 은 문자열 안에 넣는다). 예외: `/amcl_pose` = `geometry_msgs/PoseWithCovarianceStamped`.
좌표: 단위 m, 시험장 모서리 = (0,0), x 오른쪽 / y 위쪽(앱 화면 기준). RViz 와 축 방향이 다르게 보여도 값은 같다.

## 앱이 구독하는 토픽 (로봇/로직 -> 앱)
| 토픽 | 내용 | 앱에서 보이는 곳 |
|---|---|---|
| `/act1/alert` | 알림 JSON `{stage, kind, zone, reason, text, severity, recipients:[{id,label}], person, x, y}`. `stage`: `"notice"` \| `1` \| `2` \| `"MOCK_RESCUE"`(모의 119). `severity`: `info` \| `warning` \| `critical` | 두 앱 로그, 관제 "긴급 알림" |
| `/act1/say_text`, `/act1/play_request` | 핑키가 말한 문장 / 재생할 음성 이름 | 로그, 지도 말풍선 |
| `/act1/goto`, `/act1/arrived` | 이동 지시 `이름` / 도착 `arrived:이름` 또는 `failed:이름` | 로그 |
| `/act1/guardian_state` | `IDLE GO_ZONE GO_FALL ASK CHECK_POSE ALERT CHAT` | "지금 상태" |
| `/act1/pose_request`, `/act1/pose_result` | 자세 판정 요청 / 결과 `lying` \| `not_lying` \| `timeout` | 로그 |
| `/amcl_pose` | 핑키 위치 | 지도 |
| `/<robot_id>/care/evac` | 3막 관제 스냅샷 JSON (아래) | 병원 탭 현황 |
| `/act3/cctv_detections` | 천장 카메라 감지 목록 (아래) | 관제 "CCTV 수신" 칩, 로그 |
| `/sim/state` | (선택, 시뮬 전용) `{t, hour, gas_on, persons:[{id,label,kind,x,y,lying,mode}]}` | 집 지도의 사람 |

그 밖에 아래 "앱이 발행하는 토픽"도 같이 구독해서 로그에 "누른 조작 -> 로봇 반응" 순서를 남긴다.

## 앱이 발행하는 토픽 (앱 -> 로봇/로직)
| 토픽 | 값 | 누르는 곳 |
|---|---|---|
| `/act1/gas` | `on` \| `off` | 집 탭 가스불 |
| `/act1/user_response` | 아무 값 (예 `ok`) | "네, 괜찮아요" |
| `/act1/guardian_ack` | 아무 값 | 보호자 "확인했어요" |
| `/act1/abort` | 아무 값 | 핑키 중단 |
| `/act1/pose_override` | `lying` \| `standing` \| `none` | 자세 판정 강제 |
| `/act3/smoke` | 구역 이름 하나 = **그 구역이 더해짐(번짐)**, `a,b` 또는 JSON 목록 = 전체 교체, `clear` = 비움 | 병원 연기 |
| `/act3/rescued` | `{"zone":"safe_a"}` 또는 `{"person":"H1"}` | 구조대 인계 확인 (병원 탭 표 버튼 포함) |
| `/act3/staff_ack` | `{"person":"H1"}` | 직원 도착 (병원 탭 표 버튼 포함) |
| `/act3/person_event` | `{"type":"fall"\|"recovered","person":"H1"}` | 쓰러짐/일어남 |
| `/act3/blocked` | `{"a":"corridor","b":"mid"}` | 경로 차단 |
| `/sim/cmd` | **시뮬 전용** JSON `{cmd:"scenario",name:"gas\|fall\|bath\|night\|chat"}`, `{cmd:"add_hidden"}`, `{cmd:"reset"}` | "시뮬 전용" 배지 버튼 |

`/sim/cmd` 는 실제 로봇에는 없다. 받는 쪽이 없으면 그냥 무시되는 것이 정상이다(사람이 직접 움직이면 된다).

## `/act3/cctv_detections` (B 허브 -> 대피 로직/관제), 0.5초마다
```json
[{"id": "H1", "x": 0.34, "y": 0.34, "kind": "wheelchair", "label": "휠체어 H1"}]
```
`kind`: `wheelchair` \| `walker` \| `visitor`. **보이는 사람만** 넣고, 아무도 없어도 빈 목록 `[]` 을 계속 보낸다.
관제 앱은 마지막 수신이 3초를 넘으면 "CCTV 수신 끊김"(빨강)으로 보여 준다.

## `/<robot_id>/care/evac` 스냅샷 (JSON v1)
`{v, t, state(IDLE|ACTIVE|COMPLETE), summary{baseline,tracked,rescued,at_safe,moving,waiting,need_help,blocked,unknown_location,unrescued}, persons[{id,label,kind,status,zone,node,track(visible|blind|lost),x,y,robot}], robots[{id,role,node,person,phase,target,issue,x?,y?}], zones[{name,label,smoke,capacity,occupancy}], smoke{이름:[x0,y0,x1,y1]}, rooms{방:unchecked|empty|occupied|unknown}, rescue_summary[], events[{t,kind,text}]}`
- `persons[].status`: `waiting assigned moving lagging at_safe rescued fallen staff_assist blocked`
- `robots` 는 **목록**이고 순서가 고정이어야 한다(1번째 = 핑키 1). 1번째 위치는 `/amcl_pose`, 2번째부터는 `x,y` 를 주면 부드럽게 움직인다.
- `robots[].phase`: `idle to_person leading waiting_follow holding to_room checking stuck`

## 값이 틀리면
| 어긋남 | 결과 |
|---|---|
| 좌표 원점/축이 다름 | 사람이 엉뚱한 방에 그려짐 |
| `id` 가 프레임마다 바뀜 | 같은 사람이 새 사람 + 위치 불명으로 이중 집계 |
| `/act1/pose_result` 가 세 값 밖 | 로직이 `timeout` 처리 |
| `robots` 순서가 바뀜 | 핑키 1/2 가 뒤바뀌어 보임 |
| 빈 `[]` 을 안 보냄 | 카메라는 정상인데 "수신 끊김" 으로 보임 |
