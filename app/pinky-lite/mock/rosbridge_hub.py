"""rosbridge 프로토콜(WebSocket + JSON)을 말하는 아주 작은 서버. 표준 라이브러리만 사용.
진짜 rosbridge_server 대신 쓰는 시험용이다. 앱은 둘을 같은 코드로 쓴다.
지원 op: subscribe / unsubscribe / publish / advertise(무시) / call_service(미지원 응답).
클라이언트가 publish 한 메시지는 진짜 ROS 처럼 구독 중인 모든 화면(보낸 화면 포함)에 되돌려 준다."""
import base64
import hashlib
import json
import socketserver
import struct
import threading

GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'


def _send_frame(sock, payload: bytes, opcode=0x1):
    n = len(payload)
    hdr = bytes([0x80 | opcode])
    if n < 126:
        hdr += bytes([n])
    elif n < 65536:
        hdr += bytes([126]) + struct.pack('>H', n)
    else:
        hdr += bytes([127]) + struct.pack('>Q', n)
    sock.sendall(hdr + payload)


def _read_exact(sock, n):
    buf = b''
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError('closed')
        buf += chunk
    return buf


def _read_frame(sock):
    data, op0 = b'', None
    while True:
        b1, b2 = _read_exact(sock, 2)
        fin, op = b1 & 0x80, b1 & 0x0F
        n = b2 & 0x7F
        if n == 126:
            n = struct.unpack('>H', _read_exact(sock, 2))[0]
        elif n == 127:
            n = struct.unpack('>Q', _read_exact(sock, 8))[0]
        mask = _read_exact(sock, 4) if b2 & 0x80 else None
        p = _read_exact(sock, n)
        if mask:
            p = bytes(c ^ mask[i % 4] for i, c in enumerate(p))
        if op in (0x8, 0x9, 0xA):
            return op, p
        if op0 is None:
            op0 = op
        data += p
        if fin:
            return op0, data


class Hub:
    def __init__(self, on_publish=None):
        self.on_publish = on_publish          # (topic, data_str) -> None  (화면이 발행한 것)
        self.clients = {}                     # sock -> set(topic)
        self.lock = threading.Lock()
        self.last = {}                        # topic -> msg (서버가 낸 상태 토픽만. 늦게 붙은 화면이 바로 현재 값을 본다)
        self.retain = set()

    def publish(self, topic, data, retain=False):
        """서버 -> 구독 중인 모든 화면. data 는 문자열 또는 dict(그대로 msg)."""
        msg = data if isinstance(data, dict) else {'data': data}
        if retain:
            self.retain.add(topic)
        if topic in self.retain:
            self.last[topic] = msg
        self._fanout(topic, msg)

    def _fanout(self, topic, msg):
        out = json.dumps({'op': 'publish', 'topic': topic, 'msg': msg}, ensure_ascii=False).encode('utf-8')
        with self.lock:
            socks = [s for s, subs in self.clients.items() if topic in subs]
        for s in socks:
            try:
                _send_frame(s, out)
            except OSError:
                self.drop(s)

    def drop(self, s):
        with self.lock:
            self.clients.pop(s, None)

    def handle(self, sock):
        with self.lock:
            self.clients[sock] = set()
        try:
            while True:
                op, p = _read_frame(sock)
                if op == 0x8:
                    break
                if op == 0x9:
                    _send_frame(sock, p, 0xA)
                    continue
                if op != 0x1:
                    continue
                try:
                    m = json.loads(p.decode('utf-8'))
                except Exception:
                    continue
                self._on_msg(sock, m)
        except (ConnectionError, OSError):
            pass
        finally:
            self.drop(sock)

    def _on_msg(self, sock, m):
        o = m.get('op')
        if o == 'subscribe':
            t = m.get('topic')
            with self.lock:
                self.clients[sock].add(t)
            if t in self.last:
                _send_frame(sock, json.dumps({'op': 'publish', 'topic': t, 'msg': self.last[t]}, ensure_ascii=False).encode('utf-8'))
        elif o == 'unsubscribe':
            with self.lock:
                self.clients[sock].discard(m.get('topic'))
        elif o == 'publish':
            topic, msg = m.get('topic'), m.get('msg') or {}
            self._fanout(topic, msg)                  # 진짜 ROS 처럼 되돌려 준다
            if self.on_publish:
                try:
                    d = msg.get('data') if isinstance(msg, dict) and 'data' in msg else msg
                    self.on_publish(topic, d)
                except Exception as e:                 # 잘못된 입력이 서버를 죽이지 않게
                    _send_frame(sock, json.dumps({'op': 'status', 'level': 'error', 'msg': str(e)}).encode('utf-8'))
        elif o == 'call_service':
            _send_frame(sock, json.dumps({'op': 'service_response', 'service': m.get('service'), 'result': False,
                                          'values': 'service not supported by mock'}).encode('utf-8'))


class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        sock = self.request
        sock.settimeout(None)
        try:
            req = b''
            while b'\r\n\r\n' not in req:
                c = sock.recv(4096)
                if not c:
                    return
                req += c
            key = None
            for line in req.decode('latin-1').split('\r\n'):
                if line.lower().startswith('sec-websocket-key:'):
                    key = line.split(':', 1)[1].strip()
            if not key:
                sock.sendall(b'HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n')
                return
            acc = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
            sock.sendall(('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                          f'Sec-WebSocket-Accept: {acc}\r\n\r\n').encode())
            self.server.hub.handle(sock)
        except OSError:
            pass


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start(hub: Hub, host='127.0.0.1', port=9090):
    srv = _Server((host, port), _Handler)
    srv.hub = hub
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
