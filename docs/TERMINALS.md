# 핑키 홈케어 시연 – 터미널 & 명령어 정리

**공통:** 모든 PC 명령은 레포 폴더에서 실행합니다.
```bash
cd ~/ros2_ws/src/fall_detection
```
`demo/run.sh`가 필요한 창(rosbridge·앱 서버 포함)을 **자동으로** 띄워 줍니다. 직접 치는 명령은 몇 줄뿐입니다.
설치·지도 만들기 등 자세한 설명은 [`DEMO_GUIDE.md`](DEMO_GUIDE.md)를 보세요.

---

## 1. 무엇을 찍을지 고르기
| 촬영 | 명령 | 창 개수 |
|---|---|---|
| **A. 시뮬레이터** (핑키 없이) | `bash demo/run.sh mock` | 1개 |
| **B. YOLO 낙상 감지** (노트북 웹캠) | `bash demo/run.sh fall webcam` | 6개 자동 |
| **C. 실제 핑키 전체 시연** | 핑키 쪽 ssh 2개 + PC 명령 2줄 | 핑키 2 + PC 9 |

---

## 2. A. 시뮬레이터 (가짜 핑키, ROS 필요 없음)
```bash
bash demo/run.sh mock
```
1. 브라우저에서 **http://127.0.0.1:8080**을 엽니다.
2. 시나리오 버튼을 누릅니다. 예: '1-1 가스불 켜고 안방으로', 병원 탭의 화재 대피.
3. 끄려면 그 터미널에서 `Ctrl+C`를 누릅니다.

---

## 3. B. YOLO 낙상 감지 + 관제 앱 (웹캠)
```bash
bash demo/run.sh fall webcam
```
자동으로 뜨는 창 6개:
1. **YOLO 낙상 감지**: 카메라 화면과 뼈대가 보입니다. 초록 = 정상, 주황 = 낙상, 노랑 = 회복 중.
2. **상태 모니터**: 지금 자세를 글자로 보여 줍니다.
3. **관제 보고**: 낙상이 나면 `/fall_report`가 여기에 찍힙니다.
4. **자세 판정 브리지**: 앱의 '자세 판정 요청' 버튼과 YOLO를 이어 줍니다.
5. **rosbridge**: 웹 앱과 ROS를 이어 주는 통신 창입니다 (ws 9090).
6. **앱 서버**: 관제 웹 앱입니다 (http 8080). 브라우저가 자동으로 열립니다.

- 사람은 카메라에서 **3.5~4.5 m** 떨어져서 전신이 보이게 섭니다.
- 끄기: `bash demo/run.sh stop`

---

## 4. C. 실제 핑키로 시연

### ① 네트워크
- 핑키와 PC를 **같은 와이파이**(아이폰 핫스팟 등)에 연결합니다.
- 핑키 IP는 **핑키 LCD 화면**에 나옵니다.
- 핑키 ROS 채널(ROS_DOMAIN_ID)은 **1**입니다.
- ⚠️ 핑키 한 대에는 **PC 한 대만** bringup·자율주행을 켭니다.

### ② 핑키 쪽 (PC에서 새 터미널을 열고 ssh로 접속, 비밀번호 `1`)
```bash
# [핑키 창1] 바퀴·라이다 – 항상 켜기
# 켜기 전에 핑키를 corridor 자리에 두고 mid 쪽을 보게 놓기
ssh pinky@<핑키IP>
ros2 launch pinky_bringup bringup_robot.launch.xml
```
```bash
# [핑키 창2] 카메라 송출 – 낙상 감지할 때
scp robot/pinky_stream.py pinky@<핑키IP>:~/     # 처음 한 번만 (레포 폴더에서)
ssh pinky@<핑키IP>
python3 ~/pinky_stream.py
```
```bash
# [핑키 창3] 키보드 운전 – 지도를 새로 만들 때만 (i 전진 / , 후진. 회전 금지)
ssh pinky@<핑키IP>
ros2 run teleop_twist_keyboard teleop_twist_keyboard
```
카메라 확인: 브라우저에서 `http://<핑키IP>:8000/snapshot`을 열어 사진이 나오면 OK입니다.

### ③ PC 쪽 (명령 2줄, 창은 자동으로 뜸)
```bash
bash demo/run.sh nav              # 자율주행 (Nav2 + RViz + 이동 브리지 + 앱)
bash demo/run.sh fall <핑키IP>    # 낙상 감지 (YOLO + 관제 보고 + 자세 브리지)
```
- 앱의 **수동 입력** 탭에서 '핑키 이동: 주방' 같은 버튼이나 '자세 판정 요청(카메라)'을 누릅니다.
- RViz에서 핑키 위치가 지도와 어긋나면 **'2D Pose Estimate'**로 위치를 다시 찍습니다.
- 끄기: PC에서 `bash demo/run.sh stop`, 핑키 창은 `Ctrl+C`.
- 지도는 이미 `demo/maps/arena_map.yaml`에 있습니다. 시험장 배치가 바뀌었을 때만 `bash demo/run.sh map` → 키보드로 직진·후진 → `bash demo/run.sh save`.

---

## 5. Q. 관제 통신 터미널과 YOLO 터미널을 다 띄워야 하나요?
**네, 둘 다 필요합니다.** 그래도 직접 여는 게 아니라 `nav`, `fall` 두 줄이 다 띄워 줍니다.

| 창 | 하는 일 | 띄우는 명령 |
|---|---|---|
| 자율주행(Nav2) | 길 찾기와 주행 | nav |
| 주행 보기(RViz) | 지도와 핑키 위치 화면 | nav |
| 이동 브리지 | 앱 `/act1/goto` → Nav2 → `/act1/arrived` | nav |
| YOLO 낙상 감지 | 카메라 자세 판정 | fall |
| 상태 모니터 | 자세·상태 텍스트 | fall |
| 관제 보고 | `/fall_report` 출력 | fall |
| 자세 판정 브리지 | `/act1/pose_request` → `/act1/pose_result` | fall |
| rosbridge | 앱 ↔ ROS 통신 (9090, 한 번만 켜짐) | 자동 |
| 앱 서버 | 관제 웹 앱 (8080, 한 번만 켜짐) | 자동 |

---

## 6. 팀원 노트북에서 화면만 보기 (같은 와이파이)
- 시연 PC에서 `hostname -I`로 IP를 확인합니다.
- 팀원 브라우저에서 `http://<시연PC IP>:8080/?ws=ws://<시연PC IP>:9090`을 엽니다.

## 7. 촬영 팁
- 화면 녹화: Ubuntu에서 **`Ctrl+Shift+Alt+R`**로 시작하고 같은 키로 멈춥니다. 파일은 `~/Videos`에 저장됩니다.
- 시뮬레이터 영상은 **A만으로 충분합니다.** 창이 적어서 영상이 깔끔하게 나옵니다.
- 실제 핑키 주행은 아직 끝까지 검증하지 않았습니다. 녹화 전에 '핑키 이동'을 한 번 시험해 보세요.

## 8. 문제가 생길 때
- **앱에 '연결 안 됨'이 뜸:** `bash demo/run.sh stop`으로 끄고 다시 실행합니다.
- **"핑키 카메라가 안 보입니다"가 뜸:** 핑키 창2의 `pinky_stream.py`가 켜져 있는지 확인합니다.
- **토픽이 안 보임:** 핑키와 PC가 같은 와이파이인지, 채널이 1인지 확인합니다 (PC에서 `export ROS_DOMAIN_ID=1` 후 `ros2 topic list`).
