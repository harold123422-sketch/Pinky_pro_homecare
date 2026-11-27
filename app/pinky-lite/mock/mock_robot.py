"""가짜 핑키: 로봇 없이 두 앱(시뮬 조작 / 병원 관제)을 시험하기 위한 아주 단순한 흉내.

진짜 로직(act1/act3)을 다시 만든 것이 아니라, docs/TOPICS.md 의 토픽 계약대로 '그럴듯하게' 반응한다.
  - 집: 가스불 -> 주방 이동 -> 물어봄 -> 응답 없으면 보호자 알림 -> 확인 없으면 모의 119 / 쓰러짐 / 오래 머묾 / 말 걸기
  - 병원: 연기 -> 기준 인원 -> 한 명씩 안내 -> 안전구역 도착 -> 구조대 인계 확인 -> 전원 구조 완료 (쓰러짐/직원/차단/숨은 환자 포함)
시간은 step(dt) 로 흘리며 speed 배율을 곱한다. 순수 파이썬(표준 라이브러리)이라 테스트에서 직접 돌릴 수 있다.
"""
import heapq
import json
import math

SPEED_M_S = 0.25


def _rect_has(r, x, y):
    return r[0] <= x <= r[2] and r[1] <= y <= r[3]


class Graph:
    def __init__(self, nodes, edges):
        self.nodes = {k: tuple(v) for k, v in nodes.items()}
        self.adj = {k: {} for k in self.nodes}
        for a, b in edges:
            d = math.dist(self.nodes[a], self.nodes[b])
            self.adj[a][b] = d
            self.adj[b][a] = d

    def nearest(self, x, y):
        return min(self.nodes, key=lambda n: math.dist(self.nodes[n], (x, y)))

    def route(self, src, dst, blocked_nodes=(), blocked_edges=()):
        """Dijkstra. 출발 노드가 막혀 있어도 거기서 나가는 것은 허용한다."""
        if src == dst:
            return [src]
        bn = set(blocked_nodes) - {src}
        be = {tuple(sorted(e)) for e in blocked_edges}
        pq, dist, prev = [(0.0, src)], {src: 0.0}, {}
        while pq:
            d, u = heapq.heappop(pq)
            if u == dst:
                break
            if d > dist.get(u, 1e9):
                continue
            for v, w in self.adj[u].items():
                if v in bn or tuple(sorted((u, v))) in be:
                    continue
                nd = d + w
                if nd < dist.get(v, 1e9):
                    dist[v], prev[v] = nd, u
                    heapq.heappush(pq, (nd, v))
        if dst not in prev:
            return None
        out, n = [dst], dst
        while n != src:
            n = prev[n]
            out.append(n)
        return out[::-1]


SEV = {'info': 'info', 'warning': 'warning', 'critical': 'critical'}


class MockRobot:
    def __init__(self, cfg, emit, robot_id='pinky2', speed=3.0):
        self.cfg, self.emit, self.robot_id, self.speed = cfg, emit, robot_id, float(speed)
        self.g = Graph(cfg['nodes'], cfg['edges'])
        self.t = 0.0
        self.timers = []
        self.hour = 14
        self.pose_override = 'none'
        self._acc = {'pose': 0, 'sim': 0, 'cctv': 0, 'snap': 0}
        self._seq = 0
        self.reset()

    # ------------------------------------------------------------ 기본 도구
    def reset(self):
        h = self.cfg['home']
        n = self.cfg['hospital']['guide_start']
        self.node = n
        self.x, self.y = self.g.nodes[n]
        self.legs, self.goal, self.on_arrive = [], None, None
        self.speech = None
        # 집
        s = h['senior']
        self.senior = {'id': s['id'], 'label': s['label'], 'kind': 'senior', 'x': s['x'], 'y': s['y'], 'lying': False}
        self.gas_on = False
        self.gstate, self.flow = 'IDLE', None
        self._last_gstate = None
        # 병원
        H = self.cfg['hospital']
        self.hp = {p['id']: dict(p, status=None, zone=None, home_room=None, seen=None, lost_alerted=False, hidden=False) for p in H['persons']}
        self.ext_ts = -1e9                    # 밖(앱/카메라)이 /act3/cctv_detections 를 마지막으로 준 시각
        self.seen_ever = set()
        self.state = 'IDLE'
        self.smoke, self.extra_edges, self.baseline, self.queue = {}, set(), [], []
        self.guide = {'phase': 'idle', 'cur': None, 'target': None, 'issue': '', 'hold_until': 0.0, 'room': None}
        self.rooms = {k: 'unchecked' for k, v in H['rooms'].items() if v.get('blind')}
        self.events = []
        self.last_report = 0.0
        self.timers = []

    def ev(self, kind, text):
        self.events.append({'t': round(self.t, 1), 'kind': kind, 'text': text})
        self.events = self.events[-60:]

    def after(self, sec, fn):
        self.timers.append((self.t + sec, fn))

    def say(self, line_key, text=None):
        text = text or self.cfg['home']['lines'].get(line_key) or {
            'follow': '저를 따라오세요. 안전한 곳으로 안내할게요.', 'wait': '천천히 오세요. 여기서 기다릴게요.',
            'reroute': '길을 바꿨어요. 이쪽으로 가요.', 'arrived': '안전한 곳에 도착했어요. 구조대가 곧 옵니다.',
            'fallen': '움직이지 마세요. 직원이 곧 도와드려요.'}.get(line_key, line_key)
        self.speech = text
        self.emit('/act1/play_request', line_key)
        self.emit('/act1/say_text', text)

    def alert(self, stage, kind, text, severity='warning', recipients=None, zone=None, reason=None, person=None):
        self._seq += 1
        a = {'v': 1, 'id': f'mock-{self._seq}', 'robot_id': self.robot_id, 'stage': stage, 'kind': kind, 'zone': zone, 'reason': reason or kind,
             'text': text, 'note': text, 'severity': severity, 'person': person,
             'recipients': recipients or [{'id': 'guardian', 'label': '보호자'}], 'profile': 'hospital' if kind.startswith('evac') else 'home'}
        self.emit('/act1/alert', json.dumps(a, ensure_ascii=False))
        return a

    # ------------------------------------------------------------ 로봇 이동
    def goto(self, node, on_arrive=None):
        node = self.cfg['home']['aliases'].get(node, node)
        if node not in self.g.nodes:
            self.emit('/act1/arrived', 'failed:' + node)
            return False
        src = self.g.nearest(self.x, self.y)
        r = self.g.route(src, node, self._blocked_nodes(), self.extra_edges)
        if r is None:
            self.emit('/act1/arrived', 'failed:' + node)
            return False
        self.legs, self.goal, self.on_arrive = [self.g.nodes[n] for n in r], node, on_arrive
        self.emit('/act1/goto', node)
        return True

    def cancel(self):
        self.legs, self.goal, self.on_arrive = [], None, None

    def _move(self, dt):
        if self.goal is None:
            return
        left = SPEED_M_S * dt
        while left > 1e-9 and self.legs:
            tx, ty = self.legs[0]
            d = math.hypot(tx - self.x, ty - self.y)
            if d <= left:
                self.x, self.y, left = tx, ty, left - d
                self.legs.pop(0)
            else:
                self.x += (tx - self.x) * left / d
                self.y += (ty - self.y) * left / d
                left = 0
        if not self.legs:
            g, cb = self.goal, self.on_arrive
            self.node = g
            self.goal, self.on_arrive = None, None
            self.emit('/act1/arrived', 'arrived:' + g)
            if cb:
                cb()

    # ------------------------------------------------------------ 입력 토픽
    def on_topic(self, topic, d):
        def js():
            try:
                return json.loads(d) if isinstance(d, str) else (d or {})
            except Exception:
                return {}
        if topic == '/act1/gas':
            on = str(d).strip().lower() in ('on', '1', 'true')
            self.gas_on = on
            if on:
                self._start_gas()
            elif self.flow and self.flow['kind'] == 'gas':
                self._end_flow()
        elif topic == '/act1/user_response':
            if self.gstate == 'ASK':
                if self.flow and self.flow['kind'] == 'gas':
                    self.say('gas_off', '네, 확인했어요. 가스불을 끌게요.')
                    self.gas_on = False
                else:
                    self.say('thanks', '네, 알겠어요. 다행이에요.')
                self._end_flow()
        elif topic == '/act1/guardian_ack':
            if self.gstate == 'ALERT':
                self._end_flow()
        elif topic == '/act1/abort':
            self.cancel()
            self._end_flow()
        elif topic == '/act1/pose_override':
            self.pose_override = str(d).strip()
        elif topic == '/sim/cmd':
            self._sim_cmd(js())
        elif topic == '/act3/smoke':
            self._smoke_in(str(d).strip(), d)
        elif topic == '/act3/rescued':
            v = js()
            self._rescued(v.get('person'), v.get('zone'))
        elif topic == '/act3/staff_ack':
            self._staff_ack(js().get('person'))
        elif topic == '/act3/person_event':
            v = js()
            (self._fall if v.get('type') == 'fall' else self._recover)(v.get('person'))
        elif topic == '/act3/blocked':
            v = js()
            self.extra_edges.add(tuple(sorted((v['a'], v['b']))))
            self.ev('blocked', f"경로 차단: {v['a']}-{v['b']}")
            self._replan()
        elif topic == '/act3/cctv_detections':
            self._ingest_cctv(d)

    # ------------------------------------------------------------ 시뮬 전용 명령 (/sim/cmd)
    def _sim_cmd(self, c):
        cmd, S, h = c.get('cmd'), self.senior, self.cfg['home']
        if cmd == 'scenario':
            nm = c.get('name')
            if nm == 'gas':
                self.hour = 14
                S['x'], S['y'] = self.g.nodes['ward_A']
                self.gas_on = True
                self._start_gas()
            elif nm == 'fall':
                S['x'], S['y'] = self.g.nodes['corridor']
                S['lying'] = False
                self.after(8, lambda: self._senior_falls())
            elif nm == 'bath':
                S['x'], S['y'] = h['scenario']['bath']
                self.after(5, lambda: self._start_flow('dwell', 'bathroom', 'bathroom', 'ask_why', '오래 계시네요. 괜찮으세요?', '욕실에 오래 계세요'))
            elif nm == 'night':
                self.hour = 23
                S['x'], S['y'] = h['scenario']['night']
                self.after(5, lambda: self._start_flow('dwell', 'entrance', 'entrance', 'ask_why', '오래 계시네요. 괜찮으세요?', '밤에 현관에 오래 서 계세요'))
            elif nm == 'chat':
                S['x'], S['y'] = h['scenario']['chat']
                self.after(6, self._chat)
        elif cmd == 'fall' and c.get('id') == 'senior':
            self._senior_falls()
        elif cmd == 'recover' and c.get('id') == 'senior':
            S['lying'] = False
        elif cmd == 'hour':
            self.hour = int(c.get('value', 14))
        elif cmd == 'add_hidden':
            hp = self.cfg['hospital']['hidden_person']
            if hp['id'] not in self.hp:
                self.hp[hp['id']] = dict(hp, status=None, zone=None, home_room=None, seen=None, lost_alerted=False, hidden=True)
        elif cmd == 'reset':
            self.reset()

    # ------------------------------------------------------------ 1막 (집)
    def _in_zone(self, name):
        z = next(z for z in self.cfg['home']['zones'] if z['name'] == name)
        return _rect_has(z['rect'], self.senior['x'], self.senior['y'])

    def _start_gas(self):
        if self.flow or self.state == 'ACTIVE':
            return
        if self._in_zone('kitchen'):
            return                                    # 주방에 사람이 있으면 감시만
        self._start_flow('gas', 'kitchen', 'kitchen', 'ask_gas', None, '가스불이 켜진 채 주방이 비어 있어요')

    def _start_flow(self, kind, zone, goto_name, line, text, alert_text):
        if self.flow:
            return
        self.flow = {'kind': kind, 'zone': zone, 'alert': alert_text, 't': self.t, 'phase': 'go'}
        self.gstate = 'GO_ZONE'

        def arrived():
            if not self.flow:
                return
            self.say(line, text)
            self.gstate, self.flow['phase'], self.flow['t'] = 'ASK', 'ask', self.t
        self.goto(goto_name, arrived)

    def _senior_falls(self):
        self.senior['lying'] = True
        if self.flow or self.state == 'ACTIVE':
            return
        self.flow = {'kind': 'fall', 'zone': None, 'alert': '쓰러지신 것 같아요 (카메라 확인됨)', 't': self.t, 'phase': 'go'}
        self.gstate = 'GO_FALL'

        def arrived():
            if not self.flow:
                return
            self.say('camera_notice')
            self.gstate = 'CHECK_POSE'
            self.emit('/act1/pose_request', 'request')

            def result():
                ov = self.pose_override
                res = {'lying': 'lying', 'standing': 'not_lying'}.get(ov) or ('lying' if self.senior['lying'] else 'not_lying')
                self.emit('/act1/pose_result', res)
                if not self.flow:
                    return
                if res == 'lying':
                    self._raise_alert()
                else:
                    self._end_flow()
            self.after(2, result)
        self.goto('living', arrived)

    def _chat(self):
        if self.flow:
            return
        self.gstate = 'CHAT'
        self.say('chat_living')
        self.after(5, lambda: (setattr(self, 'gstate', 'IDLE') if self.gstate == 'CHAT' else None))

    def _raise_alert(self):
        f = self.flow
        f['phase'], f['t'], self.gstate = 'alert', self.t, 'ALERT'
        zone = f.get('zone')
        self.alert(1, 'fall' if f['kind'] == 'fall' else f['kind'], f['alert'], 'warning', zone=zone,
                   reason='fall_confirmed' if f['kind'] == 'fall' else 'no_response')

    def _end_flow(self):
        self.flow, self.gstate = None, 'IDLE'

    def _home_tick(self):
        f = self.flow
        if not f:
            return
        if f['phase'] == 'ask' and self.t - f['t'] > 12:
            self._raise_alert()
        elif f['phase'] == 'alert' and self.t - f['t'] > 25:
            if f['kind'] in ('gas', 'fall'):
                self.alert('MOCK_RESCUE', f['kind'], '보호자 확인이 없어 모의 119 구조 요청을 보냈습니다 (실제 119 아님)', 'critical',
                           [{'id': 'rescue', 'label': '모의 119'}], zone=f.get('zone'))
            else:
                self.alert(2, f['kind'], '응답이 없습니다. 긴급 확인이 필요해요', 'critical', zone=f.get('zone'))
            self._end_flow()

    # ------------------------------------------------------------ 3막 (병원)
    def _smoke_nodes(self):
        return {n for n, p in self.g.nodes.items() if any(_rect_has(r, *p) for r in self.smoke.values())}

    def _blocked_nodes(self):
        return self._smoke_nodes() if self.state == 'ACTIVE' else set()

    def _ingest_cctv(self, d):
        try:
            dets = json.loads(d) if isinstance(d, str) else d
        except Exception:
            return
        dets = dets if isinstance(dets, list) else (dets or {}).get('detections', [])
        self.ext_ts = self.t
        for x in dets:
            pid = str(x['id'])
            p = self.hp.setdefault(pid, dict(id=pid, label=x.get('label', pid), kind=x.get('kind', 'visitor'), x=x['x'], y=x['y'],
                                             status=None, zone=None, home_room=None, seen=None, lost_alerted=False, hidden=False))
            p['x'], p['y'] = float(x['x']), float(x['y'])
            p['seen'] = self.t
            if self.state == 'ACTIVE' and pid not in self.baseline and p['kind'] in ('wheelchair', 'walker'):
                self._join_late(pid)

    def _external(self):
        return self.t - self.ext_ts < 3.0

    def _visible(self, pid):
        p = self.hp[pid]
        if self._external():
            return p['seen'] is not None and self.t - p['seen'] <= 2.0
        if p['hidden']:
            return False
        blind = any(r.get('blind') and _rect_has(r['rect'], p['x'], p['y']) for r in self.cfg['hospital']['rooms'].values())
        if blind and pid in self.seen_ever:
            return False
        self.seen_ever.add(pid)
        return True

    def _room_of(self, x, y):
        for k, r in self.cfg['hospital']['rooms'].items():
            if _rect_has(r['rect'], x, y):
                return k
        return None

    def _smoke_in(self, s, raw):
        defs = self.cfg['hospital']['smoke_zones']
        if s == 'clear':
            zones = []
        elif s.startswith('['):
            zones = json.loads(s)
        elif ',' in s:
            zones = [z.strip() for z in s.split(',') if z.strip()]
        else:
            cur = list(self.smoke)
            zones = cur if s in cur else cur + [s]
        bad = [z for z in zones if z not in defs]
        if bad:
            self.ev('system', f'알 수 없는 연기 구역: {bad}')
            return
        new = {z: defs[z] for z in zones}
        if self.state in ('IDLE', 'COMPLETE'):
            if not new:
                return
            self.reset_evac()
            self.smoke, self.state = new, 'ACTIVE'
            # 기준 인원 = CCTV가 한 번이라도 확인한 거동 불편자 (지금 사각지대 병실 안에 있어도 포함, 한 번도 못 본 숨은 환자는 제외)
            self.baseline = [pid for pid in self.hp if (self._visible(pid) or pid in self.seen_ever or self.hp[pid]['seen'] is not None)
                             and self.hp[pid]['kind'] in ('wheelchair', 'walker')]
            for pid in self.baseline:
                p = self.hp[pid]
                p['status'], p['home_room'] = 'waiting', self._room_of(p['x'], p['y'])
            self.ev('smoke', f"연기 감지: {', '.join(new)}. 기준 인원 {len(self.baseline)}명")
            self.alert('notice', 'evac', f"연기 감지({', '.join(new)}). 거동 불편자 {len(self.baseline)}명 확인", 'warning',
                       [{'id': 'staff', 'label': '병원 직원'}, {'id': 'rescue', 'label': '구조대'}], reason='smoke')
            if not self.baseline:
                self.alert(1, 'evac', 'CCTV가 확인한 거동 불편자가 없습니다. 직원 확인이 필요합니다', 'warning', [{'id': 'staff', 'label': '병원 직원'}], reason='no_baseline')
            self.queue = sorted(self.baseline, key=lambda pid: self._smoke_dist(self.hp[pid]))
            self.last_report = self.t
            self._next()
        else:
            old = sorted(self.smoke)
            self.smoke = new
            if not new:
                self.ev('smoke_clear', '연기 구역을 비웠습니다')
            else:
                self.ev('smoke_change', f'연기 구역 변경: {old} -> {sorted(new)}')
            self._replan()

    def reset_evac(self):
        for p in self.hp.values():
            p['status'] = p['zone'] = p['home_room'] = None
            p['lost_alerted'] = False
        self.queue, self.baseline, self.extra_edges = [], [], set()
        self.guide = {'phase': 'idle', 'cur': None, 'target': None, 'issue': '', 'hold_until': 0.0, 'room': None}
        self.rooms = {k: 'unchecked' for k, v in self.cfg['hospital']['rooms'].items() if v.get('blind')}
        self.cancel()

    def _smoke_dist(self, p):
        if not self.smoke:
            return 0.0
        return min(math.hypot(max(r[0] - p['x'], 0, p['x'] - r[2]), max(r[1] - p['y'], 0, p['y'] - r[3])) for r in self.smoke.values())

    def _zone_smoke(self, zk):
        return self.cfg['hospital']['safe_zones'][zk]['node'] in self._smoke_nodes()

    def _pick_zone(self, p, from_node):
        H, best = self.cfg['hospital'], None
        for zk, z in H['safe_zones'].items():
            if self._zone_smoke(zk):
                continue
            used = sum(1 for q in self.hp.values() if q['id'] != p['id'] and q['zone'] == zk and q['status'] in ('assigned', 'moving', 'lagging', 'at_safe', 'fallen', 'staff_assist'))
            if used >= z.get('capacity', 1):
                continue
            r = self.g.route(from_node, z['node'], self._blocked_nodes(), self.extra_edges)
            if r is None:
                continue
            cost = sum(math.dist(self.g.nodes[a], self.g.nodes[b]) for a, b in zip(r, r[1:]))
            if p.get('home_room') and H.get('pair', {}).get(p['home_room']) == zk:
                cost -= 5.0
            if best is None or cost < best[0]:
                best = (cost, zk)
        return best[1] if best else None

    def _next(self):
        g = self.guide
        while self.queue:
            pid = self.queue.pop(0)
            p = self.hp[pid]
            if p['status'] in ('at_safe', 'rescued', 'fallen', 'staff_assist'):
                continue
            pn = self.g.nearest(p['x'], p['y'])
            zk = self._pick_zone(p, pn)
            if zk is None:
                p['status'] = 'blocked'
                self.ev('no_zone', f"{p['label']}: 갈 수 있는 안전구역 없음")
                self.alert(1, 'evac', f"{p['label']}: 갈 수 있는 안전구역이 없습니다. 직원이 직접 구조해야 합니다", 'critical',
                           [{'id': 'staff', 'label': '병원 직원'}, {'id': 'rescue', 'label': '구조대'}], reason='no_safe_zone', person=pid)
                continue
            p['zone'], p['status'] = zk, 'assigned'
            g.update(cur=pid, phase='to_person', issue='')
            self.ev('assign', f"{p['label']}: {self.cfg['hospital']['safe_zones'][zk]['label']} 로 배정")
            if not self.goto(pn, lambda pid=pid: self._reached_person(pid)):
                p['status'] = 'blocked'
                g.update(cur=None, phase='idle')
                self.alert(1, 'evac', f"{p['label']}에게 안내 로봇이 갈 수 없습니다. 직원 확인 필요", 'critical',
                           [{'id': 'staff', 'label': '병원 직원'}], reason='person_unreachable', person=pid)
                continue
            g['target'] = pn
            return
        g.update(cur=None, phase='idle', target=None)
        self._after_queue()

    def _reached_person(self, pid):
        p, g = self.hp[pid], self.guide
        if g['cur'] != pid or p['status'] != 'assigned':
            return
        z = self.cfg['hospital']['safe_zones']
        if p['zone'] is None or self._zone_smoke(p['zone']):
            p['zone'] = self._pick_zone(p, self.node)
            if p['zone'] is None:
                p['status'] = 'blocked'
                g.update(cur=None, phase='idle')
                self._next()
                return
        p['status'], g['phase'] = 'moving', 'leading'
        self.say('follow')
        self.ev('announce', f"{p['label']}: 안내 시작 -> {z[p['zone']]['label']}")
        g['target'] = z[p['zone']]['node']
        self.goto(g['target'], lambda: self._arrive_zone(pid))

    def _arrive_zone(self, pid):
        p, g = self.hp[pid], self.guide
        if g['cur'] != pid:
            return
        p['status'] = 'at_safe'
        p['x'], p['y'] = self.x + 0.06, self.y + 0.06
        self.say('arrived')
        self.ev('arrived', f"{p['label']}: {self.cfg['hospital']['safe_zones'][p['zone']]['label']} 도착(구조대 인계 대기)")
        g.update(cur=None, phase='idle', target=None)
        self._report()
        self._next()

    def _after_queue(self):
        if self.queue or self.state != 'ACTIVE':
            return
        for room, st in self.rooms.items():
            if st != 'unchecked':
                continue
            node = self.cfg['hospital']['rooms'][room]['node']
            self.guide.update(phase='to_room', room=room, target=node)
            if not self.goto(node, lambda room=room: self._room_arrived(room)):
                self.rooms[room] = 'unknown'
                self.guide.update(phase='idle', room=None)
                continue
            return

    def _room_arrived(self, room):
        self.guide['phase'] = 'checking'
        self.ev('room_check', f'{room} 확인 요청')

        def done():
            rect = self.cfg['hospital']['rooms'][room]['rect']
            occ = any(_rect_has(rect, p['x'], p['y']) and p['status'] not in ('at_safe', 'rescued') for p in self.hp.values())
            res = 'occupied' if occ else 'empty'
            self.rooms[room] = res
            self.emit('/act3/room_check', json.dumps({'room': room, 'result': res}, ensure_ascii=False))
            self.ev('room_result', f'{room}: {res}')
            listed = any(self._room_of(p['x'], p['y']) == room and p['id'] in self.baseline and p['status'] not in ('at_safe', 'rescued') for p in self.hp.values())
            if occ and not listed:
                self.alert(1, 'evac', f'{room} 안에 사람이 있습니다(집계에 없음). 직원 확인 필요', 'critical',
                           [{'id': 'staff', 'label': '병원 직원'}, {'id': 'rescue', 'label': '구조대'}], reason='room_occupied')
            self.guide.update(phase='idle', room=None, target=None)
            self._after_queue()
        self.after(3, done)

    def _join_late(self, pid):
        p = self.hp[pid]
        p['status'], p['home_room'] = 'waiting', self._room_of(p['x'], p['y'])
        self.baseline.append(pid)
        self.ev('new_person', f"{p['label']} 새로 확인됨")
        self.alert(1, 'evac', f"기준 인원에 없던 거동 불편자 {p['label']} 이(가) 확인되었습니다", 'warning', [{'id': 'staff', 'label': '병원 직원'}], reason='new_person', person=pid)
        self.queue.append(pid)
        if self.guide['phase'] == 'idle':
            self._next()

    def _replan(self):
        if self.state != 'ACTIVE':
            return
        g = self.guide
        for p in self.hp.values():
            if p['status'] == 'at_safe' and p['zone'] and self._zone_smoke(p['zone']):
                lbl = self.cfg['hospital']['safe_zones'][p['zone']]['label']
                p['status'], p['zone'] = 'waiting', None
                self.ev('zone_smoke', f"{p['label']}: {lbl} 에 연기 -> 다시 대피")
                self.alert(1, 'evac', f"{lbl} 에 연기가 번졌습니다. {p['label']} 을(를) 다시 안내합니다", 'critical',
                           [{'id': 'staff', 'label': '병원 직원'}, {'id': 'rescue', 'label': '구조대'}], reason='zone_smoke', person=p['id'])
                self.queue.insert(0, p['id'])
        cur = self.hp.get(g['cur']) if g['cur'] else None
        if cur and g['phase'] == 'leading' and (cur['zone'] is None or self._zone_smoke(cur['zone'])):
            old = cur['zone']
            cur['zone'] = self._pick_zone(cur, self.g.nearest(self.x, self.y))
            if cur['zone'] is None:
                cur['status'] = 'blocked'
                self.cancel()
                g.update(cur=None, phase='idle')
                self.alert(1, 'evac', f"{cur['label']}: 갈 수 있는 길이 없습니다. 직원이 직접 구조해야 합니다", 'critical',
                           [{'id': 'staff', 'label': '병원 직원'}, {'id': 'rescue', 'label': '구조대'}], reason='no_safe_zone', person=cur['id'])
            else:
                self.say('reroute')
                self.ev('zone_change', f"{cur['label']}: 안전구역을 {old} 에서 {cur['zone']} 로 바꿈")
                self.goto(self.cfg['hospital']['safe_zones'][cur['zone']]['node'], lambda pid=cur['id']: self._arrive_zone(pid))
        if g['phase'] == 'idle' and self.queue:
            self._next()

    def _fall(self, pid):
        p, g = self.hp.get(str(pid)), self.guide
        if self.state != 'ACTIVE' or not p or p['status'] in ('fallen', 'rescued'):
            return
        p['status'] = 'fallen'
        self.ev('fall', f"{p['label']}: 쓰러짐 의심")
        self.alert(1, 'evac', f"{p['label']} 쓰러짐 의심. 직원이 먼저 와야 합니다", 'critical',
                   [{'id': 'staff', 'label': '병원 직원'}, {'id': 'rescue', 'label': '구조대'}], reason='fall_during_evac', person=p['id'])
        if g['cur'] == p['id']:
            self.cancel()
            self.say('fallen')
            g.update(phase='holding', target=None, hold_until=self.t + 30)
        elif p['id'] in self.queue:
            self.queue.remove(p['id'])

    def _recover(self, pid):
        p, g = self.hp.get(str(pid)), self.guide
        if self.state != 'ACTIVE' or not p or p['status'] not in ('fallen', 'staff_assist'):
            return
        p['status'] = 'waiting'
        self.ev('recovered', f"{p['label']}: 다시 움직임")
        if g['cur'] == p['id'] and g['phase'] == 'holding':
            g.update(cur=None, phase='idle')
        self.queue.insert(0, p['id'])
        if g['phase'] == 'idle':
            self._next()

    def _staff_ack(self, pid):
        g = self.guide
        for p in self.hp.values():
            if (pid is None or p['id'] == pid) and p['status'] == 'fallen':
                p['status'] = 'staff_assist'
                self.ev('staff_ack', f"{p['label']}: 직원 대응 중")
                if g['cur'] == p['id']:
                    g.update(cur=None, phase='idle', target=None)
        if g['phase'] == 'idle' and self.state == 'ACTIVE':
            self._next()

    def _rescued(self, pid, zone):
        for p in self.hp.values():
            if p['status'] in ('at_safe', 'staff_assist', 'fallen') and ((pid and p['id'] == pid) or (zone and p['zone'] == zone)):
                if p['status'] != 'at_safe' and not pid:
                    continue
                p['status'] = 'rescued'
                self.ev('rescued', f"{p['label']}: 구조 완료")
        self._report()
        ps = [self.hp[i] for i in self.baseline]
        if self.state == 'ACTIVE' and ps and all(p['status'] == 'rescued' for p in ps):
            self.state = 'COMPLETE'
            self.ev('complete', '전원 구조 완료')
            self.alert('notice', 'evac', '거동 불편자 전원 구조 완료', 'info', [{'id': 'staff', 'label': '병원 직원'}, {'id': 'rescue', 'label': '구조대'}], reason='all_rescued')

    def _report(self):
        self.last_report = self.t
        rows = self._rescue_summary()
        text = ' / '.join(r['text'] for r in rows) or '배정된 인원 없음'
        a = self.alert('notice', 'evac_report', text, 'info', [{'id': 'rescue', 'label': '구조대'}, {'id': 'staff', 'label': '병원 직원'}], reason='report')
        return a

    def _rescue_summary(self):
        out = []
        for zk, z in self.cfg['hospital']['safe_zones'].items():
            ps = [p for p in self.hp.values() if p['zone'] == zk and p['status'] not in (None, 'blocked')]
            if not ps:
                continue
            arr = sum(1 for p in ps if p['status'] in ('at_safe', 'rescued'))
            mov = sum(1 for p in ps if p['status'] in ('assigned', 'moving', 'lagging'))
            out.append({'zone': zk, 'total': len(ps), 'arrived': arr, 'moving': mov,
                        'text': f"{z['label']}: 거동 불편 {len(ps)}명, 도착 {arr}, 이동 중 {mov}"})
        return out

    def _hosp_tick(self):
        if self.state != 'ACTIVE':
            return
        g = self.guide
        # 따라오는 사람은 핑키와 함께 움직인다
        cur = self.hp.get(g['cur']) if g['cur'] else None
        if cur and g['phase'] == 'leading' and cur['status'] == 'moving':
            cur['x'], cur['y'] = self.x - 0.08, self.y - 0.05
        if g['phase'] == 'holding' and self.t >= g['hold_until'] and cur:
            self.ev('hold_timeout', f"{cur['label']}: 직원 응답 없음, 다음 사람으로")
            self.alert(1, 'evac', f"{cur['label']} 쓰러짐에 직원 응답이 없습니다. 로봇은 다음 사람을 안내합니다", 'critical',
                       [{'id': 'staff', 'label': '병원 직원'}, {'id': 'rescue', 'label': '구조대'}], reason='staff_not_responding', person=cur['id'])
            g.update(cur=None, phase='idle')
            self._next()
        for pid in self.baseline:                      # 누락 방지: 보이지 않는 사람은 위치 불명
            p = self.hp[pid]
            if p['status'] in ('rescued', 'at_safe'):
                continue
            lost = (not self._visible(pid)) and not any(r.get('blind') and _rect_has(r['rect'], p['x'], p['y']) for r in self.cfg['hospital']['rooms'].values()) and self._external()
            if lost and not p['lost_alerted']:
                p['lost_alerted'] = True
                self.ev('lost', f"{p['label']}: 위치 불명")
                self.alert(1, 'evac', f"{p['label']} 위치 불명. 최우선 확인 필요", 'critical', [{'id': 'staff', 'label': '병원 직원'}, {'id': 'rescue', 'label': '구조대'}], reason='location_unknown', person=pid)
            elif not lost and p['lost_alerted']:
                p['lost_alerted'] = False
                self.ev('relocated', f"{p['label']}: 다시 확인됨")
        if self.t - self.last_report >= 30:
            self._report()

    # ------------------------------------------------------------ 상태 내보내기
    def snapshot(self):
        P, g = self.hp, self.guide
        persons = []
        for pid, p in P.items():
            if p['status'] is None:
                continue
            vis = self._visible(pid) if not p['hidden'] or self._external() else False
            blind = any(r.get('blind') and _rect_has(r['rect'], p['x'], p['y']) for r in self.cfg['hospital']['rooms'].values())
            track = 'visible' if vis else ('blind' if blind else 'lost')
            persons.append({'id': pid, 'label': p['label'], 'kind': p['kind'], 'status': p['status'], 'zone': p['zone'],
                            'node': self.g.nearest(p['x'], p['y']), 'track': track,
                            'x': round(p['x'], 2) if vis or p['status'] in ('at_safe', 'rescued') else None,
                            'y': round(p['y'], 2) if vis or p['status'] in ('at_safe', 'rescued') else None,
                            'robot': 'guide' if g['cur'] == pid else None})
        cnt = lambda *st: sum(1 for p in P.values() if p['status'] in st)
        sn = self._smoke_nodes() if self.state == 'ACTIVE' else set()
        H = self.cfg['hospital']
        return {
            'v': 1, 't': round(self.t, 1), 'state': self.state,
            'summary': {'baseline': len(self.baseline), 'tracked': len(persons), 'rescued': cnt('rescued'), 'at_safe': cnt('at_safe'),
                        'moving': cnt('assigned', 'moving', 'lagging'), 'waiting': cnt('waiting'), 'need_help': cnt('fallen', 'staff_assist'),
                        'blocked': cnt('blocked'), 'unknown_location': sum(1 for p in P.values() if p['lost_alerted']),
                        'unrescued': sum(1 for p in P.values() if p['status'] not in (None, 'rescued'))},
            'persons': persons,
            'robots': [{'id': 'guide', 'role': 'guide', 'node': self.g.nearest(self.x, self.y), 'person': g['cur'], 'phase': g['phase'],
                        'target': g['target'], 'issue': g['issue'], 'x': round(self.x, 2), 'y': round(self.y, 2)}],
            'zones': [{'name': zk, 'label': z['label'], 'smoke': z['node'] in sn, 'capacity': z.get('capacity', 1),
                       'occupancy': sum(1 for p in P.values() if p['zone'] == zk and p['status'] in ('at_safe', 'rescued'))} for zk, z in H['safe_zones'].items()],
            'smoke': {k: list(v) for k, v in self.smoke.items()},
            'rooms': dict(self.rooms),
            'rescue_summary': self._rescue_summary(),
            'events': self.events[-50:],
        }

    def sim_state(self):
        ps = [dict(self.senior, mode='home')]
        ps += [{'id': p['id'], 'label': p['label'], 'kind': p['kind'], 'x': p['x'], 'y': p['y'], 'lying': p['status'] == 'fallen', 'mode': 'hospital'} for p in self.hp.values()]
        return {'t': round(self.t, 1), 'hour': self.hour, 'gas_on': self.gas_on, 'persons': ps, 'speed': self.speed}

    def cctv_list(self):
        return [{'id': pid, 'x': round(p['x'], 2), 'y': round(p['y'], 2), 'kind': p['kind'], 'label': p['label']} for pid, p in self.hp.items() if self._visible(pid)]

    # ------------------------------------------------------------ 시간
    def step(self, real_dt):
        dt = min(real_dt, 0.5) * self.speed
        n = max(1, int(round(dt / 0.1)))
        for _ in range(n):
            self._sub(dt / n)
        self._acc['pose'] += real_dt
        self._acc['sim'] += real_dt
        self._acc['cctv'] += real_dt
        self._acc['snap'] += real_dt
        if self._acc['pose'] >= 0.5:
            self._acc['pose'] = 0
            self.emit('/amcl_pose', {'header': {'frame_id': 'map'}, 'pose': {'pose': {'position': {'x': self.x, 'y': self.y, 'z': 0.0}, 'orientation': {'x': 0.0, 'y': 0.0, 'z': 0.0, 'w': 1.0}}}})
        if self._acc['sim'] >= 0.5:
            self._acc['sim'] = 0
            self.emit('/sim/state', json.dumps(self.sim_state(), ensure_ascii=False), True)
        if self._acc['cctv'] >= 0.5:
            self._acc['cctv'] = 0
            if not self._external():                      # 앱이 카메라 대신 값을 주고 있으면 겹치지 않게 내보내지 않는다
                self.emit('/act3/cctv_detections', json.dumps(self.cctv_list(), ensure_ascii=False))
        if self._acc['snap'] >= 1.0:
            self._acc['snap'] = 0
            self.emit(f'/{self.robot_id}/care/evac', json.dumps(self.snapshot(), ensure_ascii=False), True)
        if self.gstate != self._last_gstate:
            self._last_gstate = self.gstate
            self.emit('/act1/guardian_state', self.gstate)

    def _sub(self, dt):
        self.t += dt
        self._move(dt)
        for due in [x for x in self.timers if x[0] <= self.t]:
            self.timers.remove(due)
            due[1]()
        self._home_tick()
        self._hosp_tick()
