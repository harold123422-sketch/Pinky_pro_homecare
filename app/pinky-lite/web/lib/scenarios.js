/* 시나리오 버튼 정의 + 실행기.
   - steps : 눌렀을 때 보낼 토픽(pub) / 시뮬 전용 명령(sim) / 기다림(wait 초)
   - expect: "이렇게 되어야 한다" 목록. 실행 뒤 토픽을 지켜보고 ✓(통과) / ✗(시간 초과)를 표시한다 -> 실제 로봇과 맞는지 확인용
   - sim:true 인 단계는 시뮬 전용(/sim/cmd). 실제 로봇에서는 받는 쪽이 없는 것이 정상이다. */
(function (root) {
  'use strict';
  const P = root.Pinky || (typeof require !== 'undefined' ? require('./pinky.js') : null);
  const tj = (d) => P.tryJson(d);

  const pub = (topic, data) => ({ pub: [topic, data] });
  const sim = (cmd) => ({ sim: cmd });
  const wait = (s) => ({ wait: s });

  const alertKind = (kind, stage) => (d) => d && typeof d === 'object' && d.kind === kind && (stage === undefined || d.stage === stage);
  const strHas = (re) => (d) => typeof d === 'string' && re.test(d);

  function build(cfg, robot) {
    const H = cfg.hospital, D = H.demo, evacTopic = '/' + robot + '/care/evac';
    const zoneBtns = Object.entries(H.safe_zones).map(([k, z]) => ({
      id: 'h_rescued_' + k, title: '구조대 인계 확인 · ' + z.label, desc: '그 안전지대에 도착한 사람을 "구조 완료"로 바꿉니다.',
      steps: [pub('/act3/rescued', { zone: k })], expect: [],
    }));
    const home = [
      { id: 'h_gas', title: '1-1 가스불 켜고 안방으로', real: true,
        desc: '가스불 센서를 켬(입력)으로 만들고, 시뮬에서는 어르신을 안방으로 보냅니다. 주방이 비면 핑키가 주방으로 가 물어봅니다.',
        steps: [sim({ cmd: 'scenario', name: 'gas' }), pub('/act1/gas', 'on')],
        expect: [
          { label: '핑키가 주방으로 이동 지시', topic: '/act1/goto', test: strHas(/kitchen|주방/), within: 90 },
          { label: '"가스불이 켜져 있어요" 안내방송', topic: '/act1/say_text', test: strHas(/가스/), within: 150 },
          { label: '보호자 알림(가스, 1단계)', topic: '/act1/alert', test: alertKind('gas', 1), within: 240 },
        ] },
      { id: 'h_gas_off', title: '가스불 끄기', real: true, desc: '가스 센서 입력을 끔으로 되돌립니다.', steps: [pub('/act1/gas', 'off')], expect: [] },
      { id: 'h_fall', title: '1-4 쓰러짐', real: false,
        desc: '시뮬에서 어르신을 거실로 걷게 한 뒤 쓰러뜨립니다. (실제 로봇: 사람이 직접 누워 보세요. 아래 "자세 판정 강제"로도 시험할 수 있어요)',
        steps: [sim({ cmd: 'scenario', name: 'fall' })],
        expect: [
          { label: '핑키가 쓰러짐 확인하러 이동', topic: '/act1/guardian_state', test: strHas(/GO_FALL|CHECK_POSE/), within: 90 },
          { label: '자세 판정 요청', topic: '/act1/pose_request', test: () => true, within: 120 },
          { label: '보호자 알림(쓰러짐, 1단계)', topic: '/act1/alert', test: alertKind('fall', 1), within: 180 },
        ] },
      { id: 'h_bath', title: '1-2 욕실에 오래', real: false, desc: '어르신이 욕실에 들어가 오래 머뭅니다. (욕실 기준 90초)', steps: [sim({ cmd: 'scenario', name: 'bath' })],
        expect: [{ label: '핑키가 욕실로 이동 지시', topic: '/act1/goto', test: strHas(/bathroom|safe_A|욕실/), within: 240 }, { label: '보호자 알림(오래 머묾)', topic: '/act1/alert', test: alertKind('dwell'), within: 360 }] },
      { id: 'h_night', title: '1-3 밤 현관', real: false, desc: '시각을 밤 11시로 바꾸고 어르신을 현관에 세웁니다. (현관 기준 30초)', steps: [sim({ cmd: 'scenario', name: 'night' })],
        expect: [{ label: '보호자 알림(현관에 오래)', topic: '/act1/alert', test: alertKind('dwell'), within: 240 }] },
      { id: 'h_chat', title: '말 걸기(거실에 멍하니)', real: false, desc: '어르신이 거실에서 한참 가만히 서 있습니다.', steps: [sim({ cmd: 'scenario', name: 'chat' })],
        expect: [{ label: '핑키가 말을 건다', topic: '/act1/say_text', test: strHas(/거실|차/), within: 240 }] },
    ];
    const manual = [
      { id: 'm_resp', title: '어르신 "네, 괜찮아요"', real: true, desc: '음성 인식 대신 응답을 보냅니다.', steps: [pub('/act1/user_response', 'ok')], expect: [] },
      { id: 'm_ack', title: '보호자 "확인했어요"', real: true, desc: '보호자 확인을 보냅니다. (모의 119 전에 눌러야 막을 수 있어요)', steps: [pub('/act1/guardian_ack', 'ack')], expect: [] },
      { id: 'm_abort', title: '핑키 중단', real: true, desc: '진행 중인 보호자 로직을 멈춥니다.', steps: [pub('/act1/abort', 'abort')], expect: [] },
      ...[['corridor', '거실(복도)'], ['kitchen', '주방'], ['safe_A', '욕실(안전지대 A)'], ['ward_A', '안방(병실 A)'], ['safe_B', '현관(안전지대 B)'], ['ward_B', '병실 B']].map(([n, ko]) => (
        { id: 'm_goto_' + n, title: '핑키 이동: ' + ko, real: true,
          desc: '1막 로직 없이 바로 이동 지시를 보냅니다. fall_detection 의 act1_goto_bridge 가 Nav2 로 핑키를 움직입니다.',
          steps: [pub('/act1/goto', n)],
          expect: [{ label: '도착(' + ko + ')', topic: '/act1/arrived', test: strHas(new RegExp('arrived:' + n)), within: 90 }] })),
      { id: 'm_pose_req', title: '자세 판정 요청(카메라)', real: true,
        desc: '1막 로직 없이 바로 카메라(YOLO) 자세 판정을 요청합니다. fall_detection 의 act1_pose_bridge 가 6초 안에 답합니다.',
        steps: [pub('/act1/pose_request', 'request')],
        expect: [{ label: '자세 판정 결과(lying / not_lying / timeout)', topic: '/act1/pose_result', test: () => true, within: 10 }] },
      { id: 'm_lying', title: '자세 판정 강제: 누움', real: true, desc: 'YOLO 대신 판정을 lying 으로 고정합니다.', steps: [pub('/act1/pose_override', 'lying')], expect: [] },
      { id: 'm_stand', title: '자세 판정 강제: 서 있음', real: true, desc: '판정을 standing 으로 고정합니다.', steps: [pub('/act1/pose_override', 'standing')], expect: [] },
      { id: 'm_none', title: '자세 판정 강제 해제', real: true, desc: '실제 판정으로 되돌립니다.', steps: [pub('/act1/pose_override', 'none')], expect: [] },
    ];
    const hosp = [
      { id: 'x_smoke1', title: '🔥 연기: ' + D.first.join(', '), real: true, desc: '연기를 켭니다. 그 순간 CCTV가 확인한 거동 불편자가 "기준 인원"이 됩니다. 결과는 관제 앱에서 보세요.',
        steps: [pub('/act3/smoke', D.first.length === 1 ? D.first[0] : D.first)],
        expect: [
          { label: '관제 스냅샷: 대피 진행 중(ACTIVE)', topic: evacTopic, test: (d) => d && d.state === 'ACTIVE', within: 15 },
          { label: '경보 알림 "연기 감지"', topic: '/act1/alert', test: (d) => d && /연기/.test(d.text || ''), within: 15 },
          { label: '핑키 안내방송 "저를 따라오세요"', topic: '/act1/say_text', test: strHas(/따라오/), within: 120 },
        ] },
      { id: 'x_spread', title: '연기 확산 → ' + D.second.join(', '), real: true, desc: '이미 연기가 켜진 뒤에 누르세요. 한 구역 이름만 보내면 그 구역이 더해집니다.',
        steps: [pub('/act3/smoke', D.second.length === 1 ? D.second[0] : D.second)], expect: [{ label: '연기 구역이 늘어남', topic: evacTopic, test: (d) => d && d.smoke && Object.keys(d.smoke).length >= 2, within: 15 }] },
      { id: 'x_both', title: '🔥 연기: 둘 다', real: true, desc: '두 구역을 한 번에 켭니다.', steps: [pub('/act3/smoke', D.both)], expect: [{ label: '대피 진행 중(ACTIVE)', topic: evacTopic, test: (d) => d && d.state === 'ACTIVE', within: 15 }] },
      { id: 'x_clear', title: '연기 끄기', real: true, desc: '연기 구역을 비웁니다.', steps: [pub('/act3/smoke', 'clear')], expect: [] },
      { id: 'x_block', title: '경로 차단 ' + D.blocked.join('–'), real: true, desc: '길 하나를 막습니다. 핑키가 다른 길을 찾는지 봅니다.', steps: [pub('/act3/blocked', { a: D.blocked[0], b: D.blocked[1] })], expect: [] },
      { id: 'x_fall', title: '쓰러짐 H1', real: true, desc: '휠체어 H1이 쓰러졌다고 알립니다.', steps: [pub('/act3/person_event', { type: 'fall', person: 'H1' })],
        expect: [{ label: '긴급 알림(쓰러짐)', topic: '/act1/alert', test: (d) => d && d.severity === 'critical' && /쓰러/.test(d.text || ''), within: 20 }] },
      { id: 'x_rec', title: '일어남 H1', real: true, desc: 'H1이 다시 움직입니다.', steps: [pub('/act3/person_event', { type: 'recovered', person: 'H1' })], expect: [] },
      { id: 'x_staff', title: '직원 도착 H1', real: true, desc: '직원이 쓰러진 H1을 맡았습니다. 핑키는 다음 사람으로 갑니다.', steps: [pub('/act3/staff_ack', { person: 'H1' })], expect: [] },
    ];   // 구조대 인계 확인은 병원 탭의 '안전구역' 표 버튼으로 누른다 (zoneBtns 는 필요하면 여기에 concat)
    const hospSim = [
      { id: 'x_hidden', title: '명단 밖 숨은 환자 추가', real: false, desc: '연기 켜기 전에 누르세요. CCTV 사각지대 병실에 사람이 있는 상황입니다.', steps: [sim({ cmd: 'add_hidden' })], expect: [] },
    ];
    return { home, manual, hosp, hospSim, zoneBtns };
  }

  // 한 번 누른 시나리오의 진행 상태. expect 각 항목: 'wait' | 'ok' | 'fail'
  class Runner {
    constructor(bus, opt) {
      this.bus = bus; this.runs = {}; this.now = (opt && opt.now) || (() => Date.now()); this.timers = (opt && opt.timers) || { set: (f, ms) => setTimeout(f, ms), clear: (id) => clearTimeout(id) };   // setTimeout 을 그대로 넣으면 this 가 바뀌어 'Illegal invocation'
      this.onChange = () => {};
      bus.on((t, d) => { if (t !== '@tx') this.feed(t, tj(d)); });
    }
    start(scn) {
      this.stop(scn.id);
      const run = { scn, t0: this.now(), result: (scn.expect || []).map(e => ({ label: e.label, state: 'wait', at: null })), sent: [], timers: [], done: false };
      this.runs[scn.id] = run;
      let acc = 0;
      for (const st of scn.steps) {
        if (st.wait) { acc += st.wait * 1000; continue; }
        const fire = () => { if (st.pub) run.sent.push(st.pub[0]) && this.bus.publish(st.pub[0], st.pub[1]); else if (st.sim) { run.sent.push('/sim/cmd'); this.bus.publish('/sim/cmd', st.sim); } this.onChange(); };
        if (acc === 0) fire(); else run.timers.push(this.timers.set(fire, acc));
      }
      (scn.expect || []).forEach((e, i) => run.timers.push(this.timers.set(() => { if (run.result[i].state === 'wait') { run.result[i].state = 'fail'; this.onChange(); } }, e.within * 1000)));
      this.onChange();
      return run;
    }
    stop(id) { const r = this.runs[id]; if (r) { r.timers.forEach(t => this.timers.clear(t)); delete this.runs[id]; this.onChange(); } }
    feed(topic, d) {
      const now = this.now();
      for (const run of Object.values(this.runs)) {
        (run.scn.expect || []).forEach((e, i) => {
          const r = run.result[i];
          if (r.state !== 'wait' || e.topic !== topic) return;
          if ((now - run.t0) / 1000 > e.within) return;
          let ok = false; try { ok = !!e.test(d); } catch (x) { ok = false; }
          if (ok) { r.state = 'ok'; r.at = Math.round((now - run.t0) / 100) / 10; this.onChange(); }
        });
      }
    }
    summary(id) { const r = this.runs[id]; if (!r || !r.result.length) return null; const ok = r.result.filter(x => x.state === 'ok').length, fail = r.result.filter(x => x.state === 'fail').length; return { ok, fail, total: r.result.length, wait: r.result.length - ok - fail }; }
  }

  const api = { build, Runner };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.PinkyScenarios = api;
})(typeof window !== 'undefined' ? window : globalThis);
