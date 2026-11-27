import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'mock'))
from mock_robot import MockRobot, Graph  # noqa: E402

with open(os.path.join(HERE, '..', 'web', 'config', 'arena.json'), encoding='utf-8') as f:
    CFG = json.load(f)


class Rec:
    def __init__(self):
        self.msgs = []

    def __call__(self, topic, data, retain=False):
        self.msgs.append((topic, data))

    def of(self, topic):
        return [d for t, d in self.msgs if t == topic]

    def alerts(self):
        return [json.loads(d) for d in self.of('/act1/alert')]


def make(speed=10.0):
    rec = Rec()
    return MockRobot(CFG, rec, speed=speed), rec


def run(r, sec, dt=0.1):
    for _ in range(int(sec / dt)):
        r.step(dt / r.speed)          # 실제 dt 를 주면 speed 배 흐른다


class Home(unittest.TestCase):
    def test_gas_flow_to_mock_rescue(self):
        r, rec = make()
        r.on_topic('/sim/cmd', json.dumps({'cmd': 'scenario', 'name': 'gas'}))
        r.on_topic('/act1/gas', 'on')
        run(r, 120)
        self.assertIn('kitchen', rec.of('/act1/goto'))
        self.assertTrue(any('가스' in s for s in rec.of('/act1/say_text')))
        stages = [a['stage'] for a in rec.alerts() if a['kind'] == 'gas']
        self.assertEqual(stages, [1, 'MOCK_RESCUE'])

    def test_gas_ack_stops_escalation(self):
        r, rec = make()
        r.on_topic('/act1/gas', 'on')
        run(r, 25)                                   # 주방 도착(~5초) + 묻고 12초 -> 1단계 알림, 모의 119 까지는 25초 더 남음
        self.assertEqual([a['stage'] for a in rec.alerts()], [1])
        r.on_topic('/act1/guardian_ack', 'ack')
        run(r, 120)
        self.assertEqual([a['stage'] for a in rec.alerts()], [1])
        self.assertEqual(r.gstate, 'IDLE')

    def test_gas_response_turns_off(self):
        r, rec = make()
        r.on_topic('/act1/gas', 'on')
        run(r, 10)
        self.assertEqual(r.gstate, 'ASK')
        r.on_topic('/act1/user_response', 'ok')
        self.assertFalse(r.gas_on)
        run(r, 100)
        self.assertEqual(rec.alerts(), [])

    def test_fall_flow(self):
        r, rec = make()
        r.on_topic('/sim/cmd', json.dumps({'cmd': 'scenario', 'name': 'fall'}))
        run(r, 60)
        self.assertEqual(rec.of('/act1/pose_request'), ['request'])
        self.assertEqual(rec.of('/act1/pose_result'), ['lying'])
        a = [x for x in rec.alerts() if x['kind'] == 'fall']
        self.assertEqual(a[0]['stage'], 1)

    def test_fall_pose_override_standing_no_alert(self):
        r, rec = make()
        r.on_topic('/act1/pose_override', 'standing')
        r.on_topic('/sim/cmd', json.dumps({'cmd': 'scenario', 'name': 'fall'}))
        run(r, 80)
        self.assertEqual(rec.of('/act1/pose_result'), ['not_lying'])
        self.assertEqual(rec.alerts(), [])

    def test_dwell_and_chat(self):
        r, rec = make()
        r.on_topic('/sim/cmd', json.dumps({'cmd': 'scenario', 'name': 'bath'}))
        run(r, 80)
        self.assertTrue(any(a['kind'] == 'dwell' for a in rec.alerts()))
        r2, rec2 = make()
        r2.on_topic('/sim/cmd', json.dumps({'cmd': 'scenario', 'name': 'chat'}))
        run(r2, 30)
        self.assertTrue(any('거실' in s for s in rec2.of('/act1/say_text')))


class Hospital(unittest.TestCase):
    def snap(self, r):
        return r.snapshot()

    def test_baseline_and_full_rescue(self):
        r, rec = make(speed=20)
        run(r, 3)                                   # CCTV가 사람들을 한 번 보게
        r.on_topic('/act3/smoke', 'safe_B_room')
        s = self.snap(r)
        self.assertEqual(s['state'], 'ACTIVE')
        self.assertEqual(s['summary']['baseline'], 3)          # H1, W1(사각지대 병실 안), H2
        run(r, 400)
        s = self.snap(r)
        self.assertEqual(s['summary']['at_safe'], 3, s['events'])
        # 안전지대 B 에 연기 -> 아무도 거기로 배정되지 않았어야 한다
        self.assertTrue(all(p['zone'] == 'safe_a' for p in s['persons']), [(p['id'], p['zone']) for p in s['persons']])
        self.assertTrue(any('따라오' in x for x in rec.of('/act1/say_text')))
        r.on_topic('/act3/rescued', json.dumps({'zone': 'safe_a'}))
        s = self.snap(r)
        self.assertEqual(s['state'], 'COMPLETE')
        self.assertEqual(s['summary']['rescued'], 3)

    def test_smoke_spread_reassigns_and_alerts(self):
        r, rec = make(speed=20)
        run(r, 3)
        r.on_topic('/act3/smoke', 'safe_B_room')
        run(r, 400)
        r.on_topic('/act3/smoke', 'safe_A_room')                 # 이름 하나 = 더해짐
        s = self.snap(r)
        self.assertEqual(set(s['smoke']), {'safe_B_room', 'safe_A_room'})
        self.assertTrue(any('다시 안내' in a['text'] for a in rec.alerts()))
        self.assertTrue(all(z['smoke'] for z in s['zones']))
        run(r, 200)
        self.assertGreaterEqual(self.snap(r)['summary']['blocked'], 1)   # 갈 곳이 없어 직원 호출

    def test_fall_staff_and_recover(self):
        r, rec = make(speed=20)
        run(r, 3)
        r.on_topic('/act3/smoke', 'safe_B_room')
        r.on_topic('/act3/person_event', json.dumps({'type': 'fall', 'person': 'H1'}))
        crit = [a for a in rec.alerts() if a['severity'] == 'critical' and '쓰러' in a['text']]
        self.assertEqual(len(crit), 1)
        self.assertEqual(self.snap(r)['summary']['need_help'], 1)
        r.on_topic('/act3/staff_ack', json.dumps({'person': 'H1'}))
        st = {p['id']: p['status'] for p in self.snap(r)['persons']}
        self.assertEqual(st['H1'], 'staff_assist')
        run(r, 400)
        st = {p['id']: p['status'] for p in self.snap(r)['persons']}
        self.assertEqual(st['W1'], 'at_safe')
        self.assertEqual(st['H2'], 'at_safe')

    def test_hidden_person_found_by_room_check(self):
        r, rec = make(speed=20)
        r.on_topic('/sim/cmd', json.dumps({'cmd': 'add_hidden'}))
        run(r, 3)
        r.on_topic('/act3/smoke', 'safe_B_room')
        self.assertEqual(self.snap(r)['summary']['baseline'], 3)   # 숨은 환자는 기준 인원에 없다
        run(r, 600)
        self.assertTrue(any('집계에 없음' in a['text'] for a in rec.alerts()), [a['text'] for a in rec.alerts()])

    def test_blocked_edge_changes_route(self):
        g = Graph(CFG['nodes'], CFG['edges'])
        self.assertIsNotNone(g.route('corridor', 'safe_B'))
        self.assertIsNone(g.route('corridor', 'safe_B', blocked_edges=[('corridor', 'mid')]))

    def test_external_cctv_and_lost(self):
        r, rec = make(speed=10)
        dets = [{'id': 'H1', 'x': 0.34, 'y': 0.34, 'kind': 'wheelchair', 'label': '휠체어 H1'},
                {'id': 'H2', 'x': 0.64, 'y': 0.89, 'kind': 'wheelchair', 'label': '휠체어 H2'}]
        for _ in range(5):
            r.on_topic('/act3/cctv_detections', json.dumps(dets))
            run(r, 0.5)
        r.on_topic('/act3/smoke', 'safe_B_room')
        self.assertEqual(self.snap(r)['summary']['baseline'], 2)
        for _ in range(12):                            # H2 가 목록에서 사라진다 (카메라가 못 봄)
            r.on_topic('/act3/cctv_detections', json.dumps(dets[:1]))
            run(r, 0.5)
        self.assertEqual(self.snap(r)['summary']['unknown_location'], 1)
        self.assertTrue(any('위치 불명' in a['text'] for a in rec.alerts()))

    def test_snapshot_contract_keys(self):
        r, _ = make()
        s = r.snapshot()
        for k in ('v', 't', 'state', 'summary', 'persons', 'robots', 'zones', 'smoke', 'rooms', 'rescue_summary', 'events'):
            self.assertIn(k, s)
        json.dumps(s, ensure_ascii=False)


if __name__ == '__main__':
    unittest.main()
