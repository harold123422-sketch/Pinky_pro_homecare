# pinky-lite — 핑키 단순화 앱 2개 (시뮬 조작 + 병원 관제)

기존 `pinky_sim` 은 그대로 두고, **팀원이 실제 로봇/시뮬과 맞는지 확인**하기 위한 가벼운 앱 두 개와 시험용 가짜 핑키만 모은 레포입니다.
두 앱은 의존성 없는 정적 HTML 이고, **rosbridge 토픽만** 씁니다. 그래서 같은 화면이 가짜 핑키 / 기존 시뮬 / 실제 로봇에 그대로 붙습니다.

**앱은 한 화면(`/`)입니다.** 위쪽에 연결 상태·CCTV 수신·병원 상태 칩, 왼쪽에 평면도와 현재 상태, 오른쪽에 탭 3개, 아래에 로그가 있어요.
- **집 (1막) 시나리오**: 가스불·쓰러짐·욕실·밤 현관·말 걸기 버튼. 각 버튼에 "이렇게 되어야 한다" 확인 항목(✓/✗)이 붙어 있어요.
- **병원 (3막) 관제**: 연기·확산·경로 차단·쓰러짐 버튼과, 바로 아래 관제 현황(기준 인원·구조 KPI, 환자/안전구역 표, 긴급 알림, "직원 도착"·"구조대 인계" 버튼).
- **수동 입력**: 어르신 응답, 보호자 확인, 중단, 자세 판정 강제.

## 1분 시작 (로봇 없이)
```bash
git clone <이 레포> && cd pinky-lite
python3 serve.py --mock            # 가짜 핑키(rosbridge 9090) + 앱 서버(8080). Python 3.8+ 표준 라이브러리만 사용
```
화면에 나온 주소를 브라우저로 엽니다 (같은 와이파이의 다른 PC/폰도 가능).
- `http://<PC>:8080/?ws=ws://<PC>:9090`

해 볼 것: **1-1 가스불** 실행 → 확인 항목이 하나씩 ✓ / **병원 탭 → 🔥 연기** 실행 → 같은 탭 아래 현황에서 대피 진행·알림 확인 → "구조대 인계 확인" 으로 마무리. 처음 상태로 돌리려면 위쪽 **처음부터(시뮬)**.
가짜 핑키 시간 배율은 `--speed 6` 처럼 바꿉니다(기본 3).

## 실제로 붙이기 (팀원 확인용)
앱 서버만 켜고, 화면 위쪽 입력칸이나 주소로 **rosbridge 주소**를 지정합니다.
```bash
python3 serve.py                   # 앱만 (8080)
# http://<앱PC>:8080/?ws=ws://<로봇or시뮬PC>:9090&robot=pinky2
```
- **실제 로봇/노트북**: `ros2 launch rosbridge_server rosbridge_websocket_launch.xml` (포트 9090) 을 켜 두면 됩니다.
- **기존 시뮬(pinky_sim)**: [docs/EXISTING_SIM.md](docs/EXISTING_SIM.md)
- 토픽 이름·형식: [docs/TOPICS.md](docs/TOPICS.md) (여기가 계약서)

### 팀원이 확인할 체크리스트
| 확인 | 누르는 곳 | 기대 결과 | 담당(추정) |
|---|---|---|---|
| 가스불 | 집 탭 1-1 (실제: 가스 입력만 `on`) | `/act1/goto kitchen` → 안내방송 → `/act1/alert` kind=gas 1단계 → 확인 없으면 `MOCK_RESCUE` | 1막 로직 |
| 쓰러짐 판정 | 수동 입력 "자세 판정 강제 누움" 또는 실제로 누워 보기 | `/act1/pose_request` → `/act1/pose_result lying` → 알림 | C(YOLO)/1막 |
| 연기 → 대피 | 병원 탭 🔥 연기 | `/<robot>/care/evac` state=ACTIVE, 기준 인원 = 카메라가 본 거동 불편자 수 | 3막 로직/B |
| 카메라 끊김 | 카메라 노드를 끄기 | 화면 위 칩이 3초 뒤 "CCTV 수신 끊김"(빨강) | B(허브) |
| 쓰러짐/직원/인계 | 병원 탭 쓰러짐 → 아래 현황의 "직원 도착", "구조대 인계 확인" | 긴급 알림 → 직원 대응 → 구조 완료 → 전원 완료 알림 | 3막 로직 |
| 길 막힘/확산 | 병원 탭 경로 차단, 연기 확산 | 핑키가 다른 길/다른 안전구역으로 바꾸고 알림 | 3막 로직 |
| 로그 | 두 앱 아래 로그 | 한글로 "핑키 이동 지시 → …" 가 시간순으로 남음. 복사/.txt 저장 버튼으로 공유 | — |

✓ 는 "기대한 토픽이 제한 시간 안에 왔다", ✗ 는 "안 왔다" 입니다. ✗ 면 버그라고 단정하지 말고 로그를 같이 보세요(시간 설정이 다를 수 있음).

## 이 레포가 *아닌* 것 / 알려진 한계
- 가짜 핑키(`mock/`)는 **진짜 로직(act1/act3)이 아니라 토픽 계약대로 그럴듯하게 반응하는 흉내**입니다. 화면·계약 확인용이고, 로직의 정답이 아닙니다.
- 평면도 벽은 **바깥 테두리만** 그립니다(벽 지도 pgm 은 이 레포에 없음). 선분을 알면 `web/config/arena.json` 의 `arena.walls` 에 `[x0,y0,x1,y1]` 로 넣으면 그려집니다.
- 핑키 스테이션 S1~S3 위치는 **임시**(`arena.json` 의 `hospital.stations`)입니다. 핑키 2대는 화면이 받을 준비만 되어 있고(스냅샷 `robots` 목록 순서), 가짜 핑키는 1대만 냅니다.
- 3D/디자인 시스템(Hearth)은 적용하지 않았습니다. 1차 확인용으로 평면 2D 입니다.
- 사람 위치는 시뮬/가짜 핑키만 압니다. 실제 로봇에서는 `/act3/cctv_detections`(병원)와 `/amcl_pose`(핑키)만 보입니다. 집 지도에 어르신이 안 보이는 것은 정상입니다.
- 설정(구역 이름, 노드 좌표)은 기존 `config/arena4.yaml` 에서 옮겼습니다. 바뀌면 `web/config/arena.json` 만 고치세요.

## 폴더
```
serve.py                 앱 서버 (+ --mock 가짜 핑키)
web/index.html           앱 (한 화면)
web/lib/pinky.js         rosbridge 클라이언트, 토픽 → 한글 로그, 상태 저장소
web/lib/scenarios.js     시나리오 버튼 정의 + ✓/✗ 확인 실행기   (시나리오를 추가/수정하려면 여기)
web/lib/map.js           2D 평면도
web/config/arena.json    지도/구역/노드/연기 구역 이름
mock/                    rosbridge 서버 + 가짜 핑키
docs/TOPICS.md           토픽 계약     docs/EXISTING_SIM.md   기존 시뮬 연결
tests/                   test_mock.py(가짜 핑키), test_js.js(앱 로직), e2e.js(실제 브라우저)
```

## 시험 돌리기
```bash
bash run_tests.sh              # 파이썬 + node 단위 시험
# 브라우저 종단 시험(선택): python3 serve.py --mock --speed 6 & 후 node tests/e2e.js  (playwright + 크롬 필요)
```

## 시나리오 추가하는 법
`web/lib/scenarios.js` 의 `build()` 에 항목을 추가합니다.
```js
{ id: 'x_new', title: '제목', real: true,            // real:false 면 "시뮬 전용" 배지
  desc: '설명',
  steps:  [pub('/act3/smoke', 'safe_A_room')],        // pub(토픽, 값) / sim({cmd:..}) / wait(초)
  expect: [{ label: '기대 결과', topic: '/act1/alert', test: (d) => d.kind === 'evac', within: 20 }] }
```
