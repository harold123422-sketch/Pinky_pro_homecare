/* 핑키 라이트 공용 라이브러리: rosbridge 연결, 토픽 한글 해석, 로그, 상태 저장소.
   브라우저(window.Pinky)와 node(require)에서 모두 쓴다. 의존성 없음. */
(function (root) {
  'use strict';

  const STR = 'std_msgs/msg/String';
  const AMCL = 'geometry_msgs/msg/PoseWithCovarianceStamped';

  // 화면이 구독하는 토픽 (계약서 docs/TOPICS.md)
  function subscriptions(robot) {
    const out = [
      ['/act1/alert', STR], ['/act1/say_text', STR], ['/act1/play_request', STR], ['/act1/goto', STR], ['/act1/arrived', STR],
      ['/act1/guardian_state', STR], ['/act1/pose_request', STR], ['/act1/pose_result', STR], ['/amcl_pose', AMCL],
      ['/' + robot + '/care/evac', STR], ['/act3/cctv_detections', STR],
      // 사람이 누른 입력도 함께 봐서 "누른 것 -> 로봇 반응" 순서를 로그로 확인한다
      ['/act1/gas', STR], ['/act1/user_response', STR], ['/act1/guardian_ack', STR], ['/act1/abort', STR], ['/act1/pose_override', STR],
      ['/act3/smoke', STR], ['/act3/rescued', STR], ['/act3/staff_ack', STR], ['/act3/person_event', STR],
      ['/act3/blocked', STR], ['/act3/room_check', STR],
      ['/sim/state', STR], ['/sim/cmd', STR],
      // 낙상 감지(fall_detection): 관제 보고, 보호자 알림, 핑키 음성
      ['/fall_report', STR], ['/guardian_alert', STR], ['/pinky_voice', STR],
    ];
    return out;
  }

  function params(search) {
    const q = new URLSearchParams(search || '');
    return { ws: q.get('ws'), robot: q.get('robot') };
  }
  function defaultWs(loc) {
    const host = (loc && loc.hostname) || 'localhost';
    return 'ws://' + host + ':9090';
  }

  function tryJson(s) {
    if (typeof s !== 'string') return s;
    const t = s.trim();
    if (!t || (t[0] !== '{' && t[0] !== '[')) return s;
    try { return JSON.parse(t); } catch (e) { return s; }
  }

  // ---------------------------------------------------------------- rosbridge 클라이언트
  class Bus {
    constructor(opt) {
      this.url = opt.url; this.robot = opt.robot || 'pinky2';
      this.WS = opt.WebSocket || root.WebSocket;
      this.handlers = []; this.statusHandlers = [];
      this.ws = null; this.ok = false; this.closed = false; this.retry = opt.retryMs || 1500;
      this.rx = 0;
    }
    on(fn) { this.handlers.push(fn); return this; }
    onStatus(fn) { this.statusHandlers.push(fn); return this; }
    _status(s, detail) { this.statusHandlers.forEach(f => f(s, detail)); }
    connect() {
      this.closed = false;
      this._status('connecting');
      let ws;
      try { ws = new this.WS(this.url); } catch (e) { this._status('error', '주소 오류: ' + this.url); return this; }
      this.ws = ws;
      ws.onopen = () => {
        this.ok = true; this._status('open');
        for (const [t, ty] of subscriptions(this.robot)) ws.send(JSON.stringify({ op: 'subscribe', topic: t, type: ty }));
      };
      ws.onmessage = (e) => {
        let m; try { m = JSON.parse(e.data); } catch (x) { return; }
        if (m.op === 'publish') {
          this.rx++;
          const d = m.msg && m.msg.data !== undefined ? m.msg.data : m.msg;
          this.handlers.forEach(f => f(m.topic, d, Date.now(), m.msg));
        } else if (m.op === 'status' && m.level === 'error') {
          this._status('warn', m.msg);
        }
      };
      ws.onclose = () => {
        this.ok = false; this._status('closed');
        if (!this.closed) setTimeout(() => this.connect(), this.retry);
      };
      ws.onerror = () => { try { ws.close(); } catch (e) { /* noop */ } };
      return this;
    }
    close() { this.closed = true; if (this.ws) try { this.ws.close(); } catch (e) { /* noop */ } }
    publish(topic, data, type) {
      const ok = !!(this.ws && this.ws.readyState === 1);
      if (ok) this.ws.send(JSON.stringify({ op: 'publish', topic, type: type || STR, msg: { data: typeof data === 'string' ? data : JSON.stringify(data) } }));
      this.handlers.forEach(f => f('@tx', { topic, data, ok }, Date.now()));
      return ok;
    }
  }

  // ---------------------------------------------------------------- 토픽 -> 한글 로그
  const GST = { IDLE: '대기', GO_ZONE: '이동 중', GO_FALL: '쓰러짐 확인하러 이동', ASK: '어르신께 묻는 중', CHECK_POSE: '카메라로 자세 확인 중', ALERT: '보호자 알림 중', CHAT: '말 거는 중' };
  const PHASE = { idle: '스테이션 대기', to_person: '환자에게 이동', leading: '안내 중', waiting_follow: '따라오길 기다림', holding: '쓰러짐 대기', to_room: '방 확인하러 이동', checking: '방 확인 중', stuck: '막힘' };
  const STATUS = { waiting: '대기', assigned: '배정됨', moving: '이동 중', lagging: '뒤처짐', at_safe: '안전구역 도착', rescued: '구조 완료', fallen: '쓰러짐', staff_assist: '직원 대응', blocked: '길 없음' };
  const KIND = { wheelchair: '휠체어', walker: '보행기', visitor: '방문자', senior: '어르신' };
  const CATS = { alert: '경보', pinky: '핑키', input: '조작/입력', rescue: '구조', cctv: 'CCTV', sys: '시스템' };

  // 반환: {cat, text, sev: 'info'|'warn'|'crit', quiet?}. quiet=true 면 로그에 남기지 않는다(상태로만 쓴다).
  function describe(topic, raw, robot) {
    const d = tryJson(raw);
    const s = (x) => (typeof x === 'string' ? x : JSON.stringify(x));
    switch (topic) {
      case '/act1/alert': {
        const a = typeof d === 'object' && d ? d : { text: s(d) };
        const crit = a.severity === 'critical' || a.stage === 2 || a.stage === 'MOCK_RESCUE';
        const tag = a.stage === 'MOCK_RESCUE' ? '모의 119' : a.stage === 'notice' ? '참고' : a.stage != null ? a.stage + '단계' : '';
        const who = (a.recipients || []).map(r => r.label || r).join(', ');
        return { cat: a.kind === 'evac_report' ? 'rescue' : 'alert', sev: crit ? 'crit' : a.stage === 'notice' ? 'info' : 'warn',
          text: (tag ? '[' + tag + '] ' : '') + (a.text || a.note || (a.kind + ' ' + (a.reason || ''))) + (who ? ' → ' + who : '') };
      }
      case '/act1/say_text': return { cat: 'pinky', sev: 'info', text: '핑키 안내방송: ' + s(d) };
      case '/act1/play_request': return { cat: 'pinky', sev: 'info', text: '핑키 음성 파일 재생 요청: ' + s(d) };
      case '/act1/goto': return { cat: 'pinky', sev: 'info', text: '핑키 이동 지시 → ' + s(d) };
      case '/act1/arrived': {
        const [r, n] = s(d).split(':');
        return { cat: 'pinky', sev: r === 'failed' ? 'warn' : 'info', text: r === 'failed' ? '핑키 이동 실패: ' + n : '핑키 도착: ' + n };
      }
      case '/act1/guardian_state': return { cat: 'pinky', sev: 'info', text: '보호자 로직 상태: ' + (GST[s(d)] || s(d)) };
      case '/act1/pose_request': return { cat: 'pinky', sev: 'info', text: '자세 판정 요청 (카메라로 최대 6초 확인)' };
      case '/act1/pose_result': return { cat: 'pinky', sev: s(d) === 'lying' ? 'warn' : 'info', text: '자세 판정 결과: ' + ({ lying: '누워 있음', not_lying: '누워 있지 않음', timeout: '사람이 안 보임(시간 초과)' }[s(d)] || s(d)) };
      case '/act1/gas': return { cat: 'input', sev: 'info', text: '가스불 ' + (/^(on|1|true)$/i.test(s(d).trim()) ? '켜짐' : '꺼짐') + ' (입력)' };
      case '/act1/user_response': return { cat: 'input', sev: 'info', text: '어르신 응답: "네, 괜찮아요" (입력)' };
      case '/act1/guardian_ack': return { cat: 'input', sev: 'info', text: '보호자 확인 (입력)' };
      case '/act1/abort': return { cat: 'input', sev: 'info', text: '핑키 중단 (입력)' };
      case '/act1/pose_override': return { cat: 'input', sev: 'info', text: '자세 판정 강제: ' + s(d) + ' (입력)' };
      case '/act3/smoke': return { cat: 'input', sev: 'warn', text: '연기 입력: ' + s(d) };
      case '/act3/rescued': return { cat: 'input', sev: 'info', text: '구조대 인계 확인 입력: ' + s(d) };
      case '/act3/staff_ack': return { cat: 'input', sev: 'info', text: '직원 도착 입력: ' + s(d) };
      case '/act3/person_event': return { cat: 'input', sev: 'warn', text: '사람 상태 입력: ' + s(d) };
      case '/act3/blocked': return { cat: 'input', sev: 'warn', text: '경로 차단 입력: ' + s(d) };
      case '/act3/room_check': return { cat: 'input', sev: 'info', text: '방 확인 결과: ' + s(d) };
      case '/sim/cmd': return { cat: 'input', sev: 'info', text: '시뮬 전용 명령: ' + s(d) };
      case '/fall_report': {
        const r = typeof d === 'object' && d ? d : { summary: s(d) };
        const crit = ['FALL_DETECTED', 'ANNOUNCED', 'REPORTED', 'LOST'].includes(r.state);
        return { cat: 'alert', sev: crit ? 'crit' : 'warn', text: '[관제 보고' + (r.state_ko ? ' · ' + r.state_ko : '') + '] ' + (r.report_text || r.summary || r.text || s(d)) };
      }
      case '/guardian_alert': {
        const g = typeof d === 'object' && d ? d : { text: s(d) };
        return { cat: 'alert', sev: 'warn', text: '[보호자 알림] ' + (g.text || s(d)) };
      }
      case '/pinky_voice': {
        const v = typeof d === 'object' && d ? d : { text: s(d) };
        return { cat: 'pinky', sev: 'info', text: '핑키 음성(낙상 대응): ' + (v.text || s(d)) };
      }
      case '/act3/cctv_detections': {
        const list = Array.isArray(d) ? d : (d && d.detections) || [];
        return { cat: 'cctv', sev: 'info', quiet: true, text: 'CCTV 감지 ' + list.length + '명: ' + list.map(x => x.id).join(', ') };
      }
      default: return { cat: 'sys', sev: 'info', quiet: true, text: topic + ' ' + s(d) };
    }
  }

  // ---------------------------------------------------------------- 로그
  class Log {
    constructor(max) { this.max = max || 600; this.items = []; this.id = 0; this.t0 = Date.now(); }
    add(cat, text, sev, extra) {
      const e = Object.assign({ id: ++this.id, ts: Date.now(), cat, text, sev: sev || 'info' }, extra || {});
      this.items.push(e);
      if (this.items.length > this.max) this.items.shift();
      return e;
    }
    clock(e) { const d = new Date(e.ts); const p = (n) => String(n).padStart(2, '0'); return p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds()); }
    filtered(cats, q) {
      return this.items.filter(e => (!cats || cats.has(e.cat)) && (!q || e.text.includes(q)));
    }
    toText(list) { return (list || this.items).map(e => this.clock(e) + ' [' + (CATS[e.cat] || e.cat) + '] ' + e.text).join('\n'); }
  }

  // ---------------------------------------------------------------- 상태 저장소
  // 버스 메시지를 받아 최신 상태를 만들고 로그에 한글로 남긴다.
  class Store {
    constructor(bus, log) {
      this.bus = bus; this.log = log; this.robot = bus.robot;
      this.evac = null; this.evacTs = 0; this.pose = null; this.guardian = null; this.speech = null;
      this.alerts = []; this.cctv = { ts: 0, list: [], n: 0 }; this.sim = null; this.simTs = 0;
      this.lastTx = null; this.seenEvents = new Set(); this.topicTs = {};
      this.listeners = [];
      bus.on((t, d, ts) => this.handle(t, d, ts));
    }
    onChange(fn) { this.listeners.push(fn); }
    _fire(kind) { this.listeners.forEach(f => f(kind)); }
    handle(topic, raw, ts) {
      if (topic === '@tx') {
        const info = describe(raw.topic, raw.data, this.robot);
        this.lastTx = { topic: raw.topic, ts, text: typeof raw.data === 'string' ? raw.data : JSON.stringify(raw.data) };
        this.log.add(info.cat === 'input' ? 'input' : info.cat, '→ 발행 ' + info.text.replace(/ \(입력\)$/, ''), 'info', { tx: true, ok: raw.ok });
        if (!raw.ok) this.log.add('sys', '연결이 끊겨 있어 발행하지 못했어요: ' + raw.topic, 'warn');
        this._fire('tx');
        return;
      }
      this.topicTs[topic] = ts;
      const d = tryJson(raw);
      if (topic === '/amcl_pose') {
        const p = d && d.pose && d.pose.pose && d.pose.pose.position;
        if (p) { this.pose = { x: p.x, y: p.y, ts }; this._fire('pose'); }
        return;
      }
      if (topic === '/' + this.robot + '/care/evac') {
        if (typeof d === 'object' && d) {
          this.evac = d; this.evacTs = ts;
          for (const e of d.events || []) {
            const k = e.t + '|' + e.text;
            if (!this.seenEvents.has(k)) { this.seenEvents.add(k); if (this.seenEvents.size > 400) this.seenEvents.clear(); this.log.add('rescue', '구조 흐름: ' + e.text, e.kind === 'fall' || e.kind === 'lost' ? 'crit' : 'info', { simt: e.t }); }
          }
          this._fire('evac');
        }
        return;
      }
      if (topic === '/sim/state') { if (typeof d === 'object') { this.sim = d; this.simTs = ts; this._fire('sim'); } return; }
      if (topic === '/act3/cctv_detections') {
        const list = Array.isArray(d) ? d : (d && d.detections) || [];
        const key = list.map(x => x.id).sort().join(',');
        const changed = key !== this.cctv.key;
        this.cctv = { ts, list, n: this.cctv.n + 1, key };
        if (changed) this.log.add('cctv', describe(topic, raw, this.robot).text, 'info');
        this._fire('cctv');
        return;
      }
      if (topic === '/act1/guardian_state') this.guardian = String(d);
      if (topic === '/act1/say_text') this.speech = { text: String(d), ts };
      const info = describe(topic, raw, this.robot);
      if (topic === '/act1/alert' && typeof d === 'object') { this.alerts.push(Object.assign({ rxTs: ts }, d)); this.alerts = this.alerts.slice(-60); }
      // 같은 화면이 방금 발행한 입력이 되돌아온 것이면 한 번만 남긴다
      if (this.lastTx && this.lastTx.topic === topic && ts - this.lastTx.ts < 1500 && info.cat === 'input') { this._fire('rx'); return; }
      if (!info.quiet) this.log.add(info.cat, info.text, info.sev, { topic });
      this._fire('rx');
    }
    cctvAge(now) { return this.cctv.ts ? (now - this.cctv.ts) / 1000 : null; }
  }

  const api = { subscriptions, params, defaultWs, tryJson, Bus, Log, Store, describe, GST, PHASE, STATUS, KIND, CATS, STR };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.Pinky = api;
})(typeof window !== 'undefined' ? window : globalThis);
