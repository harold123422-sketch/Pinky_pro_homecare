/* 2D 평면도 (x 오른쪽, y 위쪽, 원점=시험장 모서리). 두 앱이 같이 쓴다. */
(function (root) {
  'use strict';
  const PAD = 22;
  const PCOL = { senior: '#2563eb', wheelchair: '#0ea5e9', walker: '#8b5cf6', visitor: '#f59e0b' };
  const SCOL = { waiting: '#6b7280', assigned: '#d97706', moving: '#2563eb', lagging: '#d97706', at_safe: '#16a34a', rescued: '#15803d', fallen: '#dc2626', staff_assist: '#dc2626', blocked: '#dc2626' };
  const RCOL = ['#7c3aed', '#0284c7', '#db2777'];

  function tf(cv, A) {
    const w = cv.width - 2 * PAD, h = cv.height - 2 * PAD, k = Math.min(w / A.W, h / A.H);
    const ox = PAD + (w - k * A.W) / 2, oy = PAD + (h - k * A.H) / 2;
    return { k, X: (x) => ox + x * k, Y: (y) => oy + (A.H - y) * k, ix: (px) => (px - ox) / k, iy: (py) => A.H - (py - oy) / k };
  }
  function rect(g, T, r, fill, stroke) {
    g.beginPath(); g.rect(T.X(r[0]), T.Y(r[3]), (r[2] - r[0]) * T.k, (r[3] - r[1]) * T.k);
    if (fill) { g.fillStyle = fill; g.fill(); }
    if (stroke) { g.strokeStyle = stroke; g.lineWidth = 1; g.stroke(); }
  }
  function label(g, text, x, y, color, size) { g.fillStyle = color || '#374151'; g.font = (size || 11) + 'px system-ui,sans-serif'; g.fillText(text, x, y); }

  /* view: {mode:'home'|'hospital', robots:[{x,y,label}], persons:[{x,y,label,kind,status,lying,hidden}],
            smoke:{name:rect}, zones:[{name,label,smoke}], gasOn, speech, highlight:{...}} */
  function draw(cv, cfg, view) {
    const g = cv.getContext('2d'), A = cfg.arena, T = tf(cv, A);
    g.clearRect(0, 0, cv.width, cv.height);
    g.fillStyle = '#fff'; g.fillRect(T.X(0), T.Y(A.H), A.W * T.k, A.H * T.k);
    if (view.mode === 'home') {
      for (const z of cfg.home.zones) {
        rect(g, T, z.rect, z.grade === 'caution' ? 'rgba(217,119,6,.14)' : z.grade === 'safe' ? 'rgba(22,163,74,.09)' : 'rgba(37,99,235,.08)');
        label(g, z.label + (z.grade === 'caution' ? ' ⚠' : ''), T.X(z.rect[0]) + 4, T.Y(z.rect[3]) + 13);
      }
      if (view.gasOn) { g.font = '20px sans-serif'; g.fillText('🔥', T.X(cfg.home.gas_icon[0]) - 10, T.Y(cfg.home.gas_icon[1]) + 7); }
    } else {
      for (const [n, r] of Object.entries(cfg.hospital.rooms)) {
        rect(g, T, r.rect, 'rgba(100,116,139,.12)');
        label(g, n + (r.blind ? ' (CCTV 사각)' : ''), T.X(r.rect[0]) + 4, T.Y(r.rect[3]) + 13);
      }
      for (const z of view.zones || []) {
        const sz = cfg.hospital.safe_zones[z.name]; if (!sz) continue;
        const nd = cfg.nodes[sz.node];
        g.beginPath(); g.arc(T.X(nd[0]), T.Y(nd[1]), 0.1 * T.k + 8, 0, 7);
        g.fillStyle = z.smoke ? 'rgba(220,38,38,.2)' : 'rgba(22,163,74,.2)'; g.fill();
        label(g, (z.label || sz.label).replace(/ \(.*/, ''), T.X(nd[0]) - 26, T.Y(nd[1]) - 0.1 * T.k - 12, '#14532d');
      }
      for (const [n, r] of Object.entries(view.smoke || {})) {
        rect(g, T, r, 'rgba(75,85,99,.45)'); label(g, '연기', T.X(r[0]) + 4, T.Y(r[3]) + 13, '#fff');
      }
    }
    // 벽(바깥 테두리 + 설정에 있는 선분)
    g.strokeStyle = '#111827'; g.lineWidth = 3; g.strokeRect(T.X(0), T.Y(A.H), A.W * T.k, A.H * T.k);
    g.lineWidth = 3; g.lineCap = 'round';
    for (const w of A.walls || []) { g.beginPath(); g.moveTo(T.X(w[0]), T.Y(w[1])); g.lineTo(T.X(w[2]), T.Y(w[3])); g.stroke(); }
    // 길(노드 그래프)
    g.setLineDash([3, 3]); g.strokeStyle = 'rgba(100,116,139,.4)'; g.lineWidth = 1;
    for (const [a, b] of cfg.edges) { g.beginPath(); g.moveTo(T.X(cfg.nodes[a][0]), T.Y(cfg.nodes[a][1])); g.lineTo(T.X(cfg.nodes[b][0]), T.Y(cfg.nodes[b][1])); g.stroke(); }
    g.setLineDash([]);
    for (const [n, p] of Object.entries(cfg.nodes)) { g.fillStyle = '#94a3b8'; g.beginPath(); g.arc(T.X(p[0]), T.Y(p[1]), 2.5, 0, 7); g.fill(); label(g, n, T.X(p[0]) + 4, T.Y(p[1]) - 4, '#94a3b8', 9); }
    // 사람
    for (const p of view.persons || []) {
      const x = T.X(p.x), y = T.Y(p.y); const col = (p.status && SCOL[p.status]) || PCOL[p.kind] || '#444';
      g.save(); g.translate(x, y);
      if (p.lying || p.status === 'fallen') { g.rotate(Math.PI / 2); g.fillStyle = col; g.fillRect(-14, -5, 28, 10); }
      else { g.beginPath(); g.arc(0, 0, 8, 0, 7); g.fillStyle = col; g.fill(); }
      g.restore();
      label(g, p.label + (p.lying ? ' (쓰러짐)' : '') + (p.hidden ? ' (숨음)' : ''), x + 11, y - 9, '#111', 11);
    }
    // 핑키들
    (view.robots || []).forEach((r, i) => {
      if (r.x == null) return;
      const x = T.X(r.x), y = T.Y(r.y), col = RCOL[i % RCOL.length];
      g.beginPath(); g.arc(x, y, 9, 0, 7); g.fillStyle = col; g.fill(); g.strokeStyle = '#fff'; g.lineWidth = 2; g.stroke();
      g.fillStyle = '#fff'; g.font = 'bold 10px sans-serif'; g.fillText(String(i + 1), x - 3, y + 3.5);
      label(g, r.label || '핑키 ' + (i + 1), x + 12, y + 14, col, 11);
      if (i === 0 && view.speech) {
        g.font = '12px system-ui,sans-serif'; const w = g.measureText(view.speech).width + 14;
        const bx = Math.min(Math.max(x - w / 2, 4), cv.width - w - 4), by = Math.max(y - 44, 4);
        g.fillStyle = '#111827'; g.beginPath(); g.roundRect(bx, by, w, 24, 8); g.fill(); g.fillStyle = '#fff'; g.fillText(view.speech, bx + 7, by + 16);
      }
    });
    label(g, 'x →   (원점=왼쪽 아래)', T.X(0) + 4, T.Y(0) - 5, '#94a3b8', 9);
  }

  const api = { draw, tf, SCOL, PCOL };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.PinkyMap = api;
})(typeof window !== 'undefined' ? window : globalThis);
