// Large AI prediction view: big KPIs, AI vs engine chart per result, model accuracy (R²) chart.
const esc = v => String(v ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
let root = null;

function css() {
  if (document.getElementById('avCss')) return;
  const s = document.createElement('style'); s.id = 'avCss';
  s.textContent = `
.av{position:fixed;inset:0;z-index:60;background:rgba(9,18,38,.55);display:flex;align-items:center;justify-content:center}
.av[hidden]{display:none}
.av-win{width:min(1500px,calc(100vw - 40px));height:calc(100vh - 40px);background:#f3f6fb;border-radius:12px;overflow:auto;box-shadow:0 20px 60px rgba(0,0,0,.4);font-family:'Malgun Gothic',sans-serif;color:#1d2b44}
.av-bar{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:12px;padding:12px 18px;background:linear-gradient(90deg,#0a1f44,#1b4c8c);color:#fff}
.av-bar b{font-size:18px}.av-bar span{color:#bcd0ee;font-size:13px}.av-bar .sp{flex:1}
.av-bar button{background:rgba(255,255,255,.15);border:1px solid rgba(255,255,255,.35);color:#fff;border-radius:6px;padding:5px 12px;cursor:pointer;font-weight:700}
.av-kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px;padding:16px 18px 6px}
.av-kpi>div{background:#fff;border-radius:12px;padding:14px 16px;border:1px solid #dde3ec;box-shadow:0 2px 6px rgba(15,35,70,.05)}
.av-kpi>div>span{font-size:13px;color:#5d6b82;font-weight:700}
.av-kpi>div>b{display:block;font-size:40px;line-height:1.15;margin:4px 0;color:#0a1f44}
.av-kpi>div>small{font-size:13px;color:#5d6b82}
.av-kpi .ok b{color:#16833a}.av-kpi .ng b{color:#c0392b}
.av-kpi .bar{display:block;height:8px;border-radius:4px;background:#e6ebf3;overflow:hidden;margin-top:6px}.av-kpi .bar i{display:block;height:100%;background:linear-gradient(90deg,#00a9e0,#0a1f44)}
.av-grid{display:grid;grid-template-columns:1.25fr 1fr;gap:14px;padding:8px 18px 18px}
.av-card{background:#fff;border-radius:12px;border:1px solid #dde3ec;padding:14px 16px}
.av-card h4{margin:0 0 8px;font-size:15px}.av-card h4 small{color:#5d6b82;font-weight:500;margin-left:6px;font-size:12px}
.av-card svg text{font-family:'Malgun Gothic',sans-serif}
.av-tbl{width:100%;border-collapse:collapse;font-size:13px}
.av-tbl th,.av-tbl td{padding:6px 8px;border-bottom:1px solid #edf0f5;text-align:right}.av-tbl th{background:#f6f8fb;color:#41506a}
.av-tbl td:first-child,.av-tbl th:first-child{text-align:left}
.av-tbl .grp td{background:#eef3fb;font-weight:700;text-align:left;color:#0a1f44}
.err-ok{color:#16833a}.err-mid{color:#d97706}.err-bad{color:#c0392b}
`;
  document.head.appendChild(s);
  root = document.createElement('div'); root.className = 'av'; root.hidden = true;
  document.body.appendChild(root);
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !root.hidden) root.hidden = true; });
}

const dg = v => Math.abs(v) >= 100 ? 0 : Math.abs(v) >= 1 ? 2 : 4;

// AI vs engine: per result, two bars scaled to the larger of the two
function pairChart(rows) {
  const W = 760, rh = 38, top = 26, H = top + rows.length * rh + 8, x0 = 230, bw = W - x0 - 90;
  let s = `<svg viewBox="0 0 ${W} ${H}" width="100%"><text x="${x0}" y="14" font-size="12" fill="#5d6b82">■ 엔진 계산</text><text x="${x0 + 90}" y="14" font-size="12" fill="#00a9e0">■ AI 예측</text>`;
  rows.forEach((r, i) => {
    const y = top + i * rh, mx = Math.max(Math.abs(r.p), Math.abs(r.e), 1e-12);
    const we = bw * Math.abs(r.e) / mx, wp = bw * Math.abs(r.p) / mx;
    s += `<text x="${x0 - 8}" y="${y + 15}" font-size="13" text-anchor="end" fill="#1d2b44">${esc(r.label)}</text>
      <text x="${x0 - 8}" y="${y + 29}" font-size="11" text-anchor="end" fill="#8a96aa">${esc(r.unit)}</text>
      <rect x="${x0}" y="${y + 4}" width="${we}" height="12" rx="3" fill="#9aa7bb"/><rect x="${x0}" y="${y + 18}" width="${wp}" height="12" rx="3" fill="#00a9e0"/>
      <text x="${x0 + we + 5}" y="${y + 14}" font-size="11" fill="#5d6b82">${r.e.toFixed(dg(r.e))}</text>
      <text x="${x0 + wp + 5}" y="${y + 28}" font-size="11" fill="#007fa8" font-weight="700">${r.p.toFixed(dg(r.p))}</text>
      <text x="${W - 4}" y="${y + 22}" font-size="12" text-anchor="end" font-weight="700" fill="${r.cls === 'err-ok' ? '#16833a' : r.cls === 'err-mid' ? '#d97706' : '#c0392b'}">${r.rel == null ? (r.er >= 0 ? '+' : '') + r.er.toFixed(2) + ' ' + esc(r.unit) : (r.rel >= 0 ? '+' : '') + r.rel.toFixed(1) + '%'}</text>`;
  });
  return s + '</svg>';
}

// model accuracy: R² of MLP and GBM per result on the test split
function r2Chart(targets, M) {
  const rows = targets.filter(t => M[t.key] && M[t.key].r2 != null);
  const W = 560, rh = 30, top = 26, H = top + rows.length * rh + 26, x0 = 190, bw = W - x0 - 50, lo = 0.8;
  const X = v => x0 + bw * Math.max(0, (Math.min(1, v) - lo) / (1 - lo));
  let s = `<svg viewBox="0 0 ${W} ${H}" width="100%"><text x="${x0}" y="14" font-size="12" fill="#0a1f44">■ MLP (신경망)</text><text x="${x0 + 110}" y="14" font-size="12" fill="#00a9e0">■ GBM</text>`;
  for (const v of [0.8, 0.85, 0.9, 0.95, 1]) s += `<line x1="${X(v)}" x2="${X(v)}" y1="${top - 4}" y2="${H - 20}" stroke="#e3e8f0"/><text x="${X(v)}" y="${H - 6}" font-size="11" text-anchor="middle" fill="#8a96aa">${v}</text>`;
  rows.forEach((t, i) => {
    const y = top + i * rh, m = M[t.key];
    s += `<text x="${x0 - 8}" y="${y + 16}" font-size="12" text-anchor="end">${esc(t.label)}</text>
      <rect x="${x0}" y="${y + 3}" width="${X(m.r2) - x0}" height="10" rx="2" fill="#0a1f44"/>
      ${m.gbm_r2 != null ? `<rect x="${x0}" y="${y + 15}" width="${X(m.gbm_r2) - x0}" height="10" rx="2" fill="#00a9e0"/>` : ''}
      <text x="${X(m.r2) + 4}" y="${y + 12}" font-size="10.5" fill="#0a1f44">${m.r2.toFixed(3)}</text>`;
  });
  return s + '</svg>';
}

export function openAiView(d, names) {
  if (!d) return;
  css();
  const { info, r } = d, I = info.info || {}, M = I.metrics || {}, P = r.pred, E = r.engine || {};
  const rows = [], trs = [];
  const grp = [['보강 전 (지금 프레임)', info.targets.filter(t => !t.key.startsWith('out_rf_'))], ['자동 보강 후', info.targets.filter(t => t.key.startsWith('out_rf_'))]].filter(g => g[1].length);
  for (const [gname, list] of grp) {
    trs.push(`<tr class="grp"><td colspan="5">${gname}</td></tr>`);
    for (const t of list) {
      const p = P[t.key], e = E[t.key]; if (p == null) continue;
      const has = !(e === '' || e == null), er = has ? p - e : null, rel = has && Math.abs(e) > 1e-9 ? 100 * er / Math.abs(e) : null;
      const mae = M[t.key] && M[t.key].mae;
      const cls = er == null ? '' : (mae != null && Math.abs(er) <= mae * 1.5 ? 'err-ok' : (mae != null && Math.abs(er) <= mae * 4 ? 'err-mid' : 'err-bad'));
      const lab = t.label;
      if (has) rows.push({ label: lab, unit: t.unit, p, e: +e, rel: Math.abs(e) >= 1 ? rel : null, er, cls });
      trs.push(`<tr><td>${esc(t.label)} <small style="color:#8a96aa">${esc(t.unit)}</small></td><td>${p.toFixed(dg(p))}</td><td>${has ? (+e).toFixed(dg(+e)) : '-'}</td><td class="${cls}">${er == null ? '-' : (er >= 0 ? '+' : '') + er.toFixed(dg(p))}</td><td>${M[t.key] && M[t.key].r2 != null ? M[t.key].r2.toFixed(3) : '-'}</td></tr>`);
    }
  }
  const pc = v => v == null ? '-' : (v * 100).toFixed(0) + '%';
  const okp = P.out_ok_prob, speed = r.t_engine_s && r.t_ai_s ? r.t_engine_s / Math.max(r.t_ai_s, 1e-5) : null;
  const k = (lab, v, sub, ok, bar) => `<div class="${ok == null ? '' : ok ? 'ok' : 'ng'}"><span>${lab}</span><b>${v}</b><small>${sub}</small>${bar != null ? `<span class="bar"><i style="width:${(bar * 100).toFixed(0)}%"></i></span>` : ''}</div>`;
  const acc = I.cls_accuracy == null ? '' : typeof I.cls_accuracy === 'number' ? `판정 정확도 ${(I.cls_accuracy * 100).toFixed(1)}%` :
    Object.entries(I.cls_accuracy).map(([kk, v]) => `${(names && names[kk]) || kk} ${(v * 100).toFixed(1)}%`).join(' · ');
  root.innerHTML = `<div class="av-win"><div class="av-bar"><b>AI 예측</b><span>지금 화면의 설계 변수 → 학습된 AI가 결과를 바로 예측하고, 프로그램 엔진 계산과 비교</span><span class="sp"></span><button id="avX">닫기 ✕</button></div>
    <div class="av-kpi">
      ${k('배치 통과 확률 (AI)', pc(okp), `엔진 판정: ${E.out_ok == null ? '-' : E.out_ok ? '통과' : '불합격'}`, E.out_ok == null ? null : (okp >= 0.5) === !!E.out_ok, okp)}
      ${P.out_rf_ok_prob != null ? k('보강 후 구조 통과 (AI)', pc(P.out_rf_ok_prob), `엔진 판정: ${E.out_rf_ok == null ? '-' : E.out_rf_ok ? '통과' : '불합격'}`, E.out_rf_ok == null ? null : (P.out_rf_ok_prob >= 0.5) === !!E.out_rf_ok, P.out_rf_ok_prob) : ''}
      ${P.out_rf_upgrade_prob != null ? k('40×40 승급 필요 (AI)', pc(P.out_rf_upgrade_prob), `엔진: ${E.out_rf_upgrade == null ? '-' : E.out_rf_upgrade ? '필요' : '불필요'}`, E.out_rf_upgrade == null ? null : (P.out_rf_upgrade_prob >= 0.5) === !!E.out_rf_upgrade, P.out_rf_upgrade_prob) : ''}
      ${k('계산 속도', speed ? '×' + Math.round(speed).toLocaleString() : '-', `AI ${(r.t_ai_s * 1000).toFixed(2)} ms · 엔진 ${r.t_engine_s != null ? r.t_engine_s.toFixed(2) + ' s' : '-'}`, null)}
    </div>
    <div class="av-grid">
      <div class="av-card"><h4>AI 예측 vs 엔진 계산<small>막대 길이 = 둘 중 큰 값 기준 · 오른쪽 = 오차 (값이 1보다 작으면 절대 오차)</small></h4>${pairChart(rows)}</div>
      <div class="av-card"><h4>모델 정확도 (시험 데이터 R²)<small>${esc(I.source || '')} ${esc(I.date || '')} · ${I.n_total ?? '-'}건</small></h4>${r2Chart(info.targets, M)}
        <div style="font-size:12.5px;color:#41506a;margin-top:6px">${esc(I.arch || '')}${acc ? '<br>' + esc(acc) : ''}${I.optimization ? `<br>AI 최적 설계 탐색 ${(+I.optimization.n_designs).toLocaleString()}개 / ${I.optimization.seconds}s → 상위 ${I.optimization.top_n}개 중 엔진 통과 ${I.optimization.engine_confirmed ?? '-'}개` : ''}</div></div>
      <div class="av-card" style="grid-column:1/-1"><h4>전체 결과표</h4><table class="av-tbl"><tr><th>항목</th><th>AI 예측</th><th>엔진</th><th>오차</th><th>학습 R²</th></tr>${trs.join('')}</table></div>
    </div></div>`;
  root.querySelector('#avX').onclick = () => { root.hidden = true; };
  root.onclick = e => { if (e.target === root) root.hidden = true; };
  root.hidden = false;
}
