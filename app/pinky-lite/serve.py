#!/usr/bin/env python3
"""핑키 라이트 서버. 표준 라이브러리만 쓴다.

  python3 serve.py                 앱(web/)만 8080 포트로 연다. 로봇/시뮬의 rosbridge(9090)에 앱이 직접 붙는다.
  python3 serve.py --mock          + 가짜 핑키(rosbridge 9090)를 같이 켠다. 로봇 없이 앱을 시험할 때.
  python3 serve.py --mock --speed 6   가짜 핑키를 6배 빠르게

브라우저: http://<이 PC>:8080/?ws=ws://<rosbridge 주소>:9090  (같은 와이파이의 다른 PC/폰에서도 열린다)
"""
import argparse
import http.server
import os
import socket
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'mock'))


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('10.255.255.255', 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return '127.0.0.1'


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=os.path.join(HERE, 'web'), **kw)

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, *a):
        pass


def start_mock(host, port, speed, robot_id):
    import json
    import rosbridge_hub
    from mock_robot import MockRobot
    with open(os.path.join(HERE, 'web', 'config', 'arena.json'), encoding='utf-8') as f:
        cfg = json.load(f)
    lock = threading.RLock()
    hub = rosbridge_hub.Hub()
    robot = MockRobot(cfg, lambda t, d, retain=False: hub.publish(t, d, retain), robot_id=robot_id or cfg['robot_id'], speed=speed)

    def on_pub(topic, d):
        with lock:
            robot.on_topic(topic, d)
    hub.on_publish = on_pub

    def loop():
        last = time.time()
        while True:
            now = time.time()
            with lock:
                robot.step(now - last)
            last = now
            time.sleep(0.1)
    rosbridge_hub.start(hub, host, port)
    threading.Thread(target=loop, daemon=True).start()
    return robot


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--port', type=int, default=8080, help='앱 웹 포트 (기본 8080)')
    ap.add_argument('--host', default='0.0.0.0', help='열 주소 (기본 0.0.0.0 = 같은 네트워크에서 접속 가능)')
    ap.add_argument('--mock', action='store_true', help='가짜 핑키(rosbridge)를 같이 켠다')
    ap.add_argument('--ws-port', type=int, default=9090, help='가짜 핑키 rosbridge 포트 (기본 9090)')
    ap.add_argument('--speed', type=float, default=3.0, help='가짜 핑키 시간 배율 (기본 3)')
    ap.add_argument('--robot', default=None, help='로봇 id (기본 config/arena.json 의 robot_id)')
    a = ap.parse_args()
    ip = lan_ip()
    if a.mock:
        start_mock(a.host, a.ws_port, a.speed, a.robot)
        print(f'가짜 핑키 rosbridge: ws://{ip}:{a.ws_port}  (시간 x{a.speed:g})')
    srv = http.server.ThreadingHTTPServer((a.host, a.port), Handler)
    base = f'http://{ip}:{a.port}'
    ws = f'ws://{ip}:{a.ws_port}'
    print(f'\n핑키 앱 (시뮬 조작 + 병원 관제 한 화면): {base}/?ws={ws}')
    if not a.mock:
        print('(ws 주소는 실제 로봇/시뮬의 rosbridge 주소로 바꾸세요. 화면 위쪽 입력칸에서 바꿔도 됩니다)')
    print('끄기: Ctrl+C')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
