// 브라우저 종단 시험: node tests/e2e.js   (서버: python3 serve.py --mock --speed 6)
// 필요: playwright 모듈 + 크롬. 환경변수 PLAYWRIGHT_MODULE / CHROME_PATH 로 위치 지정 가능.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const base = process.env.BASE || 'http://127.0.0.1:8080', ws = process.env.WS || 'ws://127.0.0.1:9090';
const out = process.env.OUT || '/tmp/shots';
require('fs').mkdirSync(out, { recursive: true });
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  const errs = [];
  const mk = async (url, w = 1280, h = 1100) => { const pg = await browser.newPage({ viewport: { width: w, height: h } });
    pg.on('pageerror', e => errs.push(url + ' ' + e.message)); pg.on('console', m => { if (m.type() === 'error') errs.push(url + ' console: ' + m.text()); }); await pg.goto(url); return pg; };
  const sim = await mk(`${base}/?ws=${ws}`); const ctl = sim;
  await sleep(1500);
  const text = (pg, sel) => pg.$eval(sel, e => e.innerText);
  const must = (c, m) => { if (!c) { errs.push('FAIL: ' + m); } else console.log('ok', m); };

  must((await text(sim, '#stat')).includes('연결됨'), '시뮬 앱 rosbridge 연결');
  must((await text(ctl, '#cctvchip')).includes('수신 중'), '관제: 가짜 카메라 수신 중 칩');

  await sim.click('#reset'); await sleep(1500);          // 이전 시험 상태 지우기
  // 1-1 가스불
  await sim.click('[data-run="h_gas"]');
  await sleep(14000);                                   // x6 배속: 가상 80초 정도
  const gasExp = await text(sim, '#panel');
  must(/✓ 핑키가 주방으로 이동 지시/.test(gasExp), '가스불: 주방 이동 확인(✓)');
  must(/✓ 보호자 알림\(가스, 1단계\)/.test(gasExp), '가스불: 보호자 알림 확인(✓)');
  must((await text(sim, '#log')).includes('핑키 이동 지시 → kitchen'), '로그에 한글 이동 지시');
  await sim.screenshot({ path: out + '/sim_home.png' });

  // 병원: 연기
  await sim.click('#tabs button[data-tab="hosp"]');
  await sleep(300);
  await sim.click('[data-run="x_smoke1"]');
  await sleep(6000);
  const hsp = await text(sim, '#panel');
  must(/✓ 관제 스냅샷: 대피 진행 중/.test(hsp), '병원 연기: 스냅샷 ACTIVE 확인(✓)');
  must(/✓ 경보 알림 "연기 감지"/.test(hsp), '병원 연기: 경보 알림(✓)');
  await sleep(12000);
  must((await text(ctl, '#statechip')).includes('대피 진행 중'), '관제: 상태 칩 대피 진행 중');
  must(/기준 인원/.test(await text(ctl, '#dk')) && /\b3\b/.test(await text(ctl, '#dk')), '관제: 기준 인원 3');
  await ctl.screenshot({ path: out + '/control_active.png' });

  // 쓰러짐 -> 직원 도착 버튼(관제)
  await sim.click('#tabs button[data-tab="hosp"]'); await sim.click('[data-run="x_fall"]'); await sleep(1500);
  must((await text(ctl, '#da')).includes('쓰러짐'), '관제: 쓰러짐 긴급 알림 표시');
  const staffBtn = await ctl.$('[data-staff="H1"]'); must(!!staffBtn, '관제: 직원 도착 버튼 나타남');
  if (staffBtn) { await staffBtn.click(); await sleep(1500); must(/직원 대응/.test(await text(ctl, '#dp')), '관제 버튼 -> 직원 대응 상태'); }
  await sleep(25000);
  // 구조대 인계(관제 버튼)
  const resc = await ctl.$$('[data-resc]'); for (const b of resc) { await b.click(); await sleep(200); }
  await sleep(1500);
  await ctl.screenshot({ path: out + '/control_after.png' });
  await sim.screenshot({ path: out + '/sim_hosp.png' });
  const log = await text(ctl, '#log');
  must(log.includes('핑키 안내방송'), '관제 로그: 핑키 안내방송 한글');
  console.log(errs.length ? '\n문제:\n' + errs.join('\n') : '\n콘솔 오류 없음');
  await browser.close();
  process.exit(errs.some(e => e.startsWith('FAIL') || e.includes('console') || e.includes('Error')) ? 1 : 0);
})();
