# 핑키 시연 가이드 (지도 · 자율주행 · 낙상 감지 · 관제 앱)

이 레포 하나에 시연에 필요한 것이 모두 들어 있습니다.
터미널·명령어만 빠르게 보려면 [`TERMINALS.md`](TERMINALS.md).

| 폴더 | 내용 |
|---|---|
| `fall_core/`, `ros/` | 낙상 감지 (YOLO-pose → 자세 판정 → `/fall_status`, `/fall_report`, `/guardian_alert`) |
| `ros/act1_pose_bridge.py` | 앱의 자세 판정 요청 `/act1/pose_request` → 카메라 판정 → `/act1/pose_result` |
| `ros/act1_goto_bridge.py` | 앱의 이동 지시 `/act1/goto` → Nav2 자율주행 → `/act1/arrived` |
| `app/pinky-lite/` | 관제·시나리오 웹 앱 (팀원 레포 [ha3l1m/pinky-lite](https://github.com/ha3l1m/pinky-lite) 복사본 + 아래 수정) |
| `demo/maps/arena_map.*` | 폼보드 시험장 지도 (2026-11-26 SLAM, 시험장 좌표에 맞춤) |
| `demo/params/` | 작은 시험장(1.8 m)에 맞춘 SLAM·Nav2 설정 |
| `demo/run.sh` | 모든 실행을 한 줄로 |
| `robot/pinky_stream.py` | 핑키 카메라를 PC로 보내는 프로그램 (핑키에서 실행) |
| `docs/images/` | 이 설명서의 사진·움직이는 그림 |

## 사진으로 먼저 보기

### 1) 실제 핑키 카메라로 낙상 감지 (2026-11-26 실험)
핑키 카메라(바닥 6.5 cm) 영상을 PC의 YOLO-pose가 받아 자세를 판정합니다. 초록 = 정상, 주황 = 낙상, 노랑 = 회복 중.

![실제 핑키 낙상 감지 3단계](images/real_fall_steps.jpg)

<details><summary>▶ 움직이는 그림 보기 (약 25초, 3.7 MB)</summary>

![실제 핑키 낙상 감지](images/real_fall_yolo.gif)
</details>

이때 PC 터미널에는 `/fall_report`(관제 보고)와 `/guardian_alert`(보호자 알림)가 함께 찍히고, 앱 로그에도 나옵니다.

### 2) RViz로 만든 시험장 지도 (`demo/maps/arena_map`)
라이다로 폼보드 시험장을 직진·후진만 하며 그린 지도(SLAM)입니다. 파란 점은 웹 앱의 장소 10곳이고, 빨간 점·화살표는 시작 자리(corridor, mid 방향)입니다. 파란 테두리는 앱 평면도(1.805 × 1.82 m)입니다.

![SLAM 지도 + 웹 장소](images/rviz_map.png)

실제 시험장 사진과 겹쳐 본 그림: [`arena_map_compare.jpg`](arena_map_compare.jpg)

### 3) 관제 앱 (pinky-lite) — 가짜 핑키(시뮬)로 실행한 화면
`bash demo/run.sh mock`으로 켠 화면입니다. 핑키 없이도 시나리오가 그대로 돌아갑니다. 아래는 **'1-1 가스불 켜고 안방으로'**를 누른 모습입니다. 핑키(보라 ①)가 주방으로 이동해 안내 방송을 하고, 확인 항목 3개가 ✓로 바뀝니다.

![앱 시뮬: 가스불 시나리오](images/app_sim_gas.gif)

**수동 입력** 탭: 핑키 이동 6곳(`/act1/goto` → Nav2)과 **자세 판정 요청(카메라)**(`/act1/pose_request` → YOLO) 버튼입니다. 실제 핑키에서는 이 버튼으로 움직입니다.

![앱 수동 입력 탭](images/app_manual.png)

## 전체 연결 그림

```
[핑키]  bringup(바퀴·라이다)  ─ROS(채널 1)─┐
        pinky_stream.py(카메라) ─HTTP 8000─┤
                                           ▼
[PC]    Nav2 + act1_goto_bridge  ◀── /act1/goto ───┐
        YOLO fall_core_node ─/fall_status→ act1_pose_bridge ── /act1/pose_result ─┤
                            ─/fall_report(관제), /guardian_alert(보호자)───────────┤
                                                                                   ▼
        rosbridge (ws 9090)  ◀──────────────────────────────────▶  웹 앱 (http 8080)
                                                               평면도 · 시나리오 버튼 · 관제 로그
```
모든 연결은 **rosbridge 하나**로 앱에 모입니다. 앱은 같은 화면으로 가짜 핑키 / 시뮬 / 실제 핑키에 붙습니다.

## 처음 한 번 (설치)

준비물: Ubuntu 24.04 + ROS 2 Jazzy 가 설치된 PC, Pinky Pro (SD카드 이미지 v1.10, 라이다 있는 버전).

```bash
# 1) 이 레포
cd ~/ros2_ws/src && git clone https://github.com/harold123422-sketch/Pinky_pro_homecare.git fall_detection   # 비공개: 초대받은 계정만
cd fall_detection && pip install -r requirements.txt
sudo apt install -y ros-jazzy-rosbridge-server ros-jazzy-slam-toolbox ros-jazzy-nav2-bringup ros-jazzy-teleop-twist-keyboard
cd ~/ros2_ws && source /opt/ros/jazzy/setup.bash && colcon build --packages-select fall_detection --symlink-install

# 2) PinkLab 핑키 패키지 (지도 만들기·자율주행 실행 파일 pinky_navigation). 같은 버전으로 맞춤
cd ~ && git clone https://github.com/pinklab-art/pinky_pro.git && cd pinky_pro && git checkout 014a09f
source /opt/ros/jazzy/setup.bash && colcon build --packages-select pinky_navigation pinky_description

# 3) YOLO 모델 (용량 때문에 레포에 없음. 인터넷 되는 곳에서 한 번)
mkdir -p ~/ros2_ws/src/fall_detection/models && cd ~/ros2_ws/src/fall_detection/models
python3 -c "from ultralytics import YOLO; YOLO('yolo11n-pose.pt')"      # 지금 폴더에 yolo11n-pose.pt 가 받아짐
```
- `~/pinky_pro` 가 다른 위치면 `PINKY_SETUP=/경로/install/setup.bash bash demo/run.sh nav`.
- 핑키 쪽은 SD카드 이미지에 바퀴·라이다(`pinky_bringup`), 카메라(`pinkylib`)가 이미 들어 있어 설치할 것이 없습니다. 카메라 송출 파일만 복사합니다 (아래 ③).
- 핑키 ROS 채널(ROS_DOMAIN_ID)은 기본 **1** 입니다. 바꿨다면 `ROS_DOMAIN=<번호> bash demo/run.sh ...`.
- **한 핑키에는 한 PC만** bringup·자율주행을 켜세요. 다른 팀원은 같은 와이파이에서 앱 주소(`http://<그 PC IP>:8080/?ws=ws://<그 PC IP>:9090`)로 화면만 봅니다.

## 핑키 없이 보기

```bash
bash demo/run.sh mock            # 가짜 핑키로 앱만 (브라우저: 화면에 나온 주소)
bash demo/run.sh fall webcam     # 노트북 웹캠으로 낙상 감지 + 앱 (관제 보고가 앱 로그에 나옴)
```

## 실제 핑키로

**네트워크:** 핑키와 PC가 같은 와이파이(예: 아이폰 핫스팟). 핑키 IP 는 LCD 화면. 비밀번호 `1`.

### 핑키 쪽 터미널 (PC에서 ssh 로)
| 창 | 명령 | 언제 |
|---|---|---|
| ① 바퀴·라이다 | `ssh pinky@<핑키IP>` → `ros2 launch pinky_bringup bringup_robot.launch.xml` | 항상 |
| ② 키보드 운전 | `ssh pinky@<핑키IP>` → `ros2 run teleop_twist_keyboard teleop_twist_keyboard` | 지도 만들 때 |
| ③ 카메라 | `scp robot/pinky_stream.py pinky@<핑키IP>:~/` → `ssh pinky@<핑키IP>` → `python3 ~/pinky_stream.py` | 낙상 감지 할 때 |

① 을 켤 때 핑키를 **corridor (0.64, 0.89)에 두고 mid 를 바라보게** 둡니다. 이 자리가 지도의 기준점입니다.

### PC 쪽 (레포 폴더에서)
```bash
bash demo/run.sh map            # 1) 지도 만들기: 10초 가만히 -> i(전진) , (후진)만. 회전 금지
bash demo/run.sh save           # 2) 저장 (이전 지도는 .bak 으로 남음)
bash demo/run.sh nav            # 3) 자율주행 + 앱 -> 수동 입력 탭 '핑키 이동: 주방'
bash demo/run.sh fall <핑키IP>  # 4) 낙상 감지 + 앱 (nav 와 같이 켜도 됨)
bash demo/run.sh stop           # 끄기
```
지도는 이미 `demo/maps/arena_map.yaml` 에 있으니 시험장 배치가 같으면 1)·2) 는 건너뛰어도 됩니다.

## 알아 둘 것
- **지도 만들 때 회전하지 마세요.** 핑키 바퀴 회전 계산이 부정확해 지도가 겹쳐 그려집니다. 시험장이 작아 가운데에서 직진·후진만 해도 전체가 보입니다.
- 앱 평면도 좌표 = 지도 좌표. 원점은 시험장 안쪽 왼쪽 모서리(사진 기준), x = 안쪽 벽 → 앞쪽, y = 왼쪽 → 오른쪽. `docs/arena_map_compare.jpg` 참고.
- 웹 장소 10곳 모두 실제 지도의 빈 공간에 있습니다. east·door_A 는 벽에서 10 cm 라 이동이 실패할 수 있습니다.
- 카메라(바닥 6.5 cm, 정면): 서 있음 판정은 사람이 약 3.6 m, 전신은 약 4.4 m 이상 떨어져야 합니다 (`config/thresholds.yaml` 의 `camera`).
- 가스불 등 시나리오 버튼은 1막/3막 로직이 있어야 자동으로 움직입니다. 로직 없이도 '핑키 이동', '자세 판정 요청' 버튼은 동작합니다.

## app/pinky-lite 에서 바꾼 것 (팀원 레포와 다른 점)
- `web/lib/scenarios.js`: 수동 입력 탭에 **핑키 이동 6개**(`/act1/goto`), **자세 판정 요청(카메라)**(`/act1/pose_request`) 버튼 추가
- `web/lib/pinky.js`: 낙상 감지의 `/fall_report`(관제), `/guardian_alert`(보호자), `/pinky_voice` 를 구독해 앱 로그에 표시
