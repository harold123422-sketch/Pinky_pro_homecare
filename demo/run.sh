#!/bin/bash
# =============================================================
#  핑키 시연 실행기 (PC 쪽). 이 레포 하나로 지도·자율주행·낙상 감지·앱(pinky-lite)을 켠다.
#
#    bash demo/run.sh map              지도 만들기 (SLAM + RViz). 키보드로 직진/후진만
#    bash demo/run.sh save             지도 저장 + 시험장 좌표에 맞추기 (demo/maps/arena_map.yaml)
#    bash demo/run.sh nav              자율주행 (Nav2 + RViz + 이동 브리지) + 앱
#    bash demo/run.sh fall <핑키IP>    낙상 감지 (YOLO 창 + 상태 모니터 + 관제 보고 + 자세 판정 브리지) + 앱
#    bash demo/run.sh fall webcam      낙상 감지를 노트북 웹캠으로 (핑키 없이)
#    bash demo/run.sh mock             핑키 없이 앱만 가짜 핑키로 보기 (ROS 불필요)
#    bash demo/run.sh stop             전부 끄기
#
#  nav 와 fall 은 같이 켜도 된다 (rosbridge·앱은 한 번만 켜짐). 앱: http://127.0.0.1:8080/?ws=ws://127.0.0.1:9090&robot=pinky2
#  ROS 채널: 핑키 기본값 1. 다르면  ROS_DOMAIN=7 bash demo/run.sh nav
#  YOLO 모델: MODEL=/경로/yolo11n-pose.pt 로 지정 (없으면 models/, ~/fall_monitor/ 순서로 찾음)
# =============================================================
REPO="$(cd "$(dirname "$0")/.." && pwd)"
APP="$REPO/app/pinky-lite"
MAP="$REPO/demo/maps/arena_map"
PARAMS="$REPO/demo/params"
START_X=0.64; START_Y=0.89          # 시작 위치 = arena.json 의 corridor, mid 를 바라봄(+x)
DOMAIN="${ROS_DOMAIN:-1}"
WS_SETUP="$(cd "$REPO/../.." 2>/dev/null && pwd)/install/setup.bash"       # ~/ros2_ws/install/setup.bash
PINKY_SETUP="${PINKY_SETUP:-$HOME/pinky_pro/install/setup.bash}"           # pinky_navigation 패키지
ENV="source /opt/ros/jazzy/setup.bash; [ -f $PINKY_SETUP ] && source $PINKY_SETUP; [ -f $WS_SETUP ] && source $WS_SETUP; export ROS_DOMAIN_ID=$DOMAIN; export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET; unset ROS_STATIC_PEERS"
URL="http://127.0.0.1:8080/?ws=ws://127.0.0.1:9090&robot=pinky2"

open_tab() {  # 제목, 명령
    gnome-terminal --title="$1" -- bash -c "$ENV; echo '== $1 =='; $2; echo; echo '(끝났습니다. 이 창은 닫아도 됩니다)'; exec bash"
}
port_used() { ss -ltn 2>/dev/null | grep -q ":$1 "; }
start_app() {   # rosbridge + 앱 서버 (이미 켜져 있으면 건너뜀)
    port_used 9090 || open_tab "rosbridge" "ros2 launch rosbridge_server rosbridge_websocket_launch.xml"
    port_used 8080 || open_tab "앱 서버" "python3 $APP/serve.py"
    sleep 4
    echo "앱: $URL"
    xdg-open "$URL" >/dev/null 2>&1 &
}
find_model() {
    for m in "$MODEL" "$REPO/models/yolo11n-pose.pt" "$HOME/fall_monitor/yolo11n-pose.pt"; do
        [ -n "$m" ] && [ -f "$m" ] && { echo "$m"; return; }
    done
    echo "yolo11n-pose.pt"     # 인터넷이 되면 ultralytics 가 자동으로 받음
}

case "$1" in
map)
    open_tab "지도 만들기(SLAM)" "ros2 launch pinky_navigation map_building.launch.xml slam_params_file:=$PARAMS/mapper_params_arena.yaml"
    sleep 2
    open_tab "지도 보기(RViz)" "ros2 launch pinky_navigation map_view.launch.xml"
    echo "10초 가만히 둔 뒤, 키보드 창에서 i(전진) , (후진)만 써서 천천히 왕복하세요. 회전(j/l)은 쓰지 마세요."
    echo "다 되면:  bash demo/run.sh save"
    ;;
save)
    [ -f "$MAP.yaml" ] && cp "$MAP.yaml" "$MAP.yaml.bak" && cp "$MAP.pgm" "$MAP.pgm.bak"
    bash -c "$ENV; ros2 run nav2_map_server map_saver_cli -f $MAP" && \
        python3 "$REPO/demo/scripts/align_map.py" "$MAP.yaml" $START_X $START_Y && \
        echo "저장 완료: $MAP.yaml (이전 지도는 .bak). 지도 만들기 창 2개를 Ctrl+C 로 닫고  bash demo/run.sh nav"
    ;;
nav)
    [ -f "$MAP.yaml" ] || { echo "지도가 없습니다. 먼저 map / save"; exit 1; }
    open_tab "자율주행(Nav2)" "ros2 launch pinky_navigation bringup_launch.xml map:=$MAP.yaml params_file:=$PARAMS/nav2_params_arena.yaml"
    sleep 6
    open_tab "주행 보기(RViz)" "ros2 launch pinky_navigation nav2_view.launch.xml"
    open_tab "이동 브리지" "ros2 run fall_detection act1_goto_bridge --ros-args -p arena:=$APP/web/config/arena.json"
    start_app
    echo "시작 위치를 알려 줍니다 ($START_X, $START_Y, mid 방향)"
    bash -c "$ENV; ros2 topic pub --once /initialpose geometry_msgs/msg/PoseWithCovarianceStamped \
      '{header: {frame_id: map}, pose: {pose: {position: {x: $START_X, y: $START_Y}, orientation: {w: 1.0}}, covariance: [0.05,0,0,0,0,0, 0,0.05,0,0,0,0, 0,0,0,0,0,0, 0,0,0,0,0,0, 0,0,0,0,0,0, 0,0,0,0,0,0.05]}}'" >/dev/null
    echo "앱 수동 입력 탭 -> '핑키 이동: 주방' 등"
    ;;
fall)
    [ -n "$2" ] || { echo "핑키 IP 또는 webcam 을 적어 주세요.  예) bash demo/run.sh fall 172.20.10.3"; exit 1; }
    if [ "$2" = "webcam" ]; then SRC=0; else
        SRC="http://$2:8000/video"
        curl -s -m 3 -o /dev/null -w "%{http_code}" "http://$2:8000/snapshot" | grep -q 200 \
            && echo "핑키 카메라 OK" || echo "[!] 핑키 카메라가 안 보입니다. 핑키에서 python3 ~/pinky_stream.py 를 켜세요."
    fi
    THR="$REPO/config/thresholds_demo.yaml"
    open_tab "YOLO 낙상 감지" "ros2 run fall_detection fall_core_node --ros-args -p source:=$SRC -p model:=$(find_model) -p thresholds:=$THR"
    sleep 1
    open_tab "상태 모니터" "ros2 run fall_detection fall_monitor"
    open_tab "관제 보고" "ros2 topic echo /fall_report"
    open_tab "자세 판정 브리지" "ros2 run fall_detection act1_pose_bridge"
    start_app
    echo "앱 수동 입력 탭 -> '자세 판정 요청(카메라)'. 관제 보고·보호자 알림은 앱 로그에도 나옵니다."
    ;;
mock)
    python3 "$APP/serve.py" --mock
    ;;
stop)
    for p in slam_toolbox rviz2 component_container_isolated act1_goto_bridge act1_pose_bridge fall_core_node \
             "fall_detection/fall_monitor" "topic echo /fall_report" rosbridge_websocket rosapi_node "pinky-lite/serve.py"; do
        pkill -f "$p"
    done
    echo "시연 프로그램을 모두 껐습니다."
    ;;
*)
    sed -n 2,18p "$0"
    ;;
esac
