// node tests/test_js.js  (의존성 없음)
const assert = require('assert');
const fs = require('fs'), path = require('path');
const P = require('../web/lib/pinky.js');
globalThis.Pinky = P;
const SC = require('../web/lib/scenarios.js');
const cfg = JSON.parse(fs.readFileSync(path.join(__dirname, '../web/config/arena.json'), 'utf-8'));
let n = 0; const t = (name, fn) => { fn(); n++; console.log('ok', name); };

class FakeWS { constructor(u) { FakeWS.last = this; this.sent = []; this.readyState = 1; setTimeout(() => this.onopen && this.onopen(), 0); }
  send(s) { this.sent.push(JSON.parse(s)); } close() { this.onclose && this.onclose(); } }

t('describe: 알림/방송/이동/입력을 한글로', () => {
  assert.match(P.describe('/act1/goto', 'safe_A').text, /핑키 이동 지시 → safe_A/);
  assert.match(P.describe('/act1/say_text', '안녕').text, /핑키 안내방송: 안녕/);
  const a = P.describe('/act1/alert', JSON.stringify({ stage: 'MOCK_RESCUE', kind: 'gas', text: 'x', recipients: [{ label: '모의 119' }] }));
  assert.strictEqual(a.sev, 'crit'); assert.match(a.text, /\[모의 119\] x → 모의 119/);
  assert.strictEqual(P.describe('/act1/alert', JSON.stringify({ stage: 'notice', text: 'y' })).sev, 'info');
  assert.match(P.describe('/act1/gas', 'on').text, /가스불 켜짐/);
  assert.match(P.describe('/act1/arrived', 'failed:ward_A').text, /이동 실패: ward_A/);
  assert.strictEqual(P.describe('/act3/cctv_detections', '[]').quiet, true);
});

t('Bus: 연결하면 모든 토픽을 구독하고, 발행은 @tx 로 알린다', () => {
  const bus = new P.Bus({ url: 'ws://x', robot: 'pinkyX', WebSocket: FakeWS }); const seen = [];
  bus.on((tp, d) => seen.push([tp, d])); bus.connect();
  const ws = FakeWS.last; ws.onopen();
  const topics = ws.sent.filter(m => m.op === 'subscribe').map(m => m.topic);
  assert.ok(topics.includes('/pinkyX/care/evac') && topics.includes('/act3/smoke') && topics.includes('/amcl_pose'));
  assert.ok(bus.publish('/act1/gas', 'on'));
  const pub = ws.sent.find(m => m.op === 'publish'); assert.deepStrictEqual(pub.msg, { data: 'on' });
  bus.publish('/act3/blocked', { a: 'x', b: 'y' }); assert.strictEqual(ws.sent.at(-1).msg.data, '{"a":"x","b":"y"}');
  assert.strictEqual(seen.filter(s => s[0] === '@tx').length, 2);
  ws.onmessage({ data: JSON.stringify({ op: 'publish', topic: '/act1/say_text', msg: { data: 'hi' } }) });
  assert.deepStrictEqual(seen.at(-1).slice(0, 2), ['/act1/say_text', 'hi']);
  bus.close();
});

t('Store: 스냅샷 이벤트는 한 번만 로그, 발행 되돌림은 중복 제거, CCTV 는 바뀔 때만', () => {
  const bus = new P.Bus({ url: 'ws://x', robot: 'pinky2', WebSocket: FakeWS }); const log = new P.Log(); const st = new P.Store(bus, log); bus.connect();
  const ws = FakeWS.last; ws.onopen();
  const rx = (topic, data) => ws.onmessage({ data: JSON.stringify({ op: 'publish', topic, msg: typeof data === 'object' && !('data' in data) ? data : { data } }) });
  const snap = { state: 'ACTIVE', persons: [], events: [{ t: 1, kind: 'assign', text: 'H1: 배정' }] };
  rx('/pinky2/care/evac', JSON.stringify(snap)); rx('/pinky2/care/evac', JSON.stringify(snap));
  assert.strictEqual(log.items.filter(e => e.cat === 'rescue').length, 1);
  bus.publish('/act1/gas', 'on'); rx('/act1/gas', 'on');
  assert.strictEqual(log.items.filter(e => /가스불/.test(e.text)).length, 1);
  rx('/act3/cctv_detections', '[{"id":"H1"}]'); rx('/act3/cctv_detections', '[{"id":"H1"}]'); rx('/act3/cctv_detections', '[]');
  assert.strictEqual(log.items.filter(e => e.cat === 'cctv').length, 2);
  assert.ok(st.cctvAge(Date.now()) < 1);
  rx('/amcl_pose', { pose: { pose: { position: { x: 1, y: 2 } } } }); assert.deepStrictEqual([st.pose.x, st.pose.y], [1, 2]);
  assert.ok(log.toText().includes('[CCTV]'));
});

t('Runner: 기대 토픽이 오면 ok, 시간이 지나면 fail', () => {
  let now = 0; const timers = []; const fake = { set: (f, ms) => { timers.push([now + ms, f]); return timers.length - 1; }, clear: () => {} };
  const bus = new P.Bus({ url: 'ws://x', WebSocket: FakeWS }); bus.connect(); FakeWS.last.onopen();
  const r = new SC.Runner(bus, { now: () => now, timers: fake });
  const S = SC.build(cfg, 'pinky2'), scn = S.home.find(s => s.id === 'h_gas');
  r.start(scn);
  const pubs = FakeWS.last.sent.filter(m => m.op === 'publish').map(m => m.topic); assert.deepStrictEqual(pubs, ['/sim/cmd', '/act1/gas']);
  now = 5000; bus.handlers.forEach(h => h('/act1/goto', 'kitchen', now));
  assert.strictEqual(r.runs.h_gas.result[0].state, 'ok'); assert.strictEqual(r.runs.h_gas.result[0].at, 5);
  assert.strictEqual(r.summary('h_gas').wait, 2);
  now = 91000; bus.handlers.forEach(h => h('/act1/say_text', '가스불이 켜져 있어요', now)); // 90초 제한(1번)은 이미 지났지만 2번은 150초 안
  assert.strictEqual(r.runs.h_gas.result[1].state, 'ok');
  timers.filter(x => x[0] <= 300000).forEach(x => x[1]());
  assert.strictEqual(r.runs.h_gas.result[2].state, 'fail');
});

t('시나리오: 연기 버튼은 설정의 구역 이름을 쓴다', () => {
  const S = SC.build(cfg, 'pinky2'); const s1 = S.hosp.find(s => s.id === 'x_smoke1');
  assert.deepStrictEqual(s1.steps[0].pub, ['/act3/smoke', 'safe_B_room']);
  assert.deepStrictEqual(S.hosp.find(s => s.id === 'x_both').steps[0].pub[1], ['safe_B_room', 'safe_A_room']);
  assert.ok(S.zoneBtns.some(s => s.id === 'h_rescued_safe_a'));
  const ids = [...S.home, ...S.manual, ...S.hosp, ...S.hospSim].map(s => s.id); assert.strictEqual(new Set(ids).size, ids.length);
});
console.log(n + ' passed');
