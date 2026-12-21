// EFEM frame structural-analysis result window (post-processor look: result tree, banded contour, legend, table).
// Data = /api/frame result (before / after model_json: nodes, u, r, members, stress, forces, modes, loads, supports).
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const TAGS = { base: '프레임', frame: '프레임', brace: '측면 브레이스', ffu_cross: 'FFU 가로재', ffu_grid: 'FFU 보강재', robot_base: '로봇 베이스', robot_grid: '로봇 보강재', rear_brace: '후면 브레이스', side_knee: '측면 니브레이스', front_top: '전면 상부 브레이스', ffu_ring: 'FFU 받침 링', post: '모서리 기둥 40×80' };
const NB = 12;                                     // contour bands
// band colours, low -> high (blue .. red, post-processor rainbow)
const BANDS = ['#0000ff', '#0040ff', '#0080ff', '#00c0ff', '#00ffe0', '#00ff80', '#40ff00', '#a0ff00', '#ffff00', '#ffc000', '#ff8000', '#ff0000'].map(c => new THREE.Color(c));
const RESULTS = [
  { id: 'dsum', grp: 'disp', name: '전체 변위', unit: 'mm', kind: 'node' },
  { id: 'dx', grp: 'disp', name: 'X 변위', unit: 'mm', kind: 'node' },
  { id: 'dy', grp: 'disp', name: 'Y 변위', unit: 'mm', kind: 'node' },
  { id: 'dz', grp: 'disp', name: 'Z 변위', unit: 'mm', kind: 'node' },
  { id: 'N', grp: 'bar', name: '바요소 축력', unit: 'N', kind: 'elem' },
  { id: 'My', grp: 'bar', name: '바요소 Y방향 굽힘 모멘트', unit: 'N·mm', kind: 'elem' },
  { id: 'Mz', grp: 'bar', name: '바요소 Z방향 굽힘 모멘트', unit: 'N·mm', kind: 'elem' },
  { id: 'S', grp: 'bar', name: '바요소 조합 응력', unit: 'MPa', kind: 'elem' },
];
const fmtE = v => (v < 0 ? '-' : '+') + Math.abs(v).toExponential(4).replace(/e([+-])(\d)$/, 'e$10$2');
const fmt = (v, u) => u === 'mm' ? v.toFixed(4) : u === 'MPa' ? v.toFixed(2) : u === 'Hz' ? v.toFixed(3) : Math.round(v).toLocaleString();

const RNAMES = { robot_foot: '로봇 하부 레벨링 풋 (지지점)', robot_grid: '로봇 바닥 보강재', upgrade: '프로파일 단면 상향 30×30 → 40×40', post_4080: '모서리 기둥 40×80',
  front_top: '전면 상부 띠 브레이스 (LPM 창 위)', side_knee: '측면 코너 니브레이스 (도어 개구 바깥)', rear_brace: '후면 X 브레이스 (로드락 슬릿 위·아래)', ffu_ring: 'FFU 받침 링' };
const V = { op: true, rfc: true, onReinf: null, R: null, ba: 'after', res: 'dsum', mode: -1, k: 1, und: true, loads: true, anim: false, built: false, t0: 0 };
let renderer, scene, camera, ctl, grp, raf = 0, el = {};

function css() {
  if (document.getElementById('fvCss')) return;
  const s = document.createElement('style'); s.id = 'fvCss';
  s.textContent = `
.fv{position:fixed;inset:0;z-index:60;background:rgba(9,18,38,.55);display:flex;align-items:center;justify-content:center}
.fv[hidden]{display:none}
.fv-win{width:calc(100vw - 40px);height:calc(100vh - 40px);background:#e9edf3;border-radius:10px;overflow:hidden;display:flex;flex-direction:column;box-shadow:0 20px 60px rgba(0,0,0,.4);font-family:'Malgun Gothic',sans-serif}
.fv-bar{display:flex;align-items:center;gap:14px;padding:7px 12px;background:linear-gradient(#2c3e5c,#1d2b44);color:#fff;font-size:13px}
.fv-bar b.t{font-size:14px;margin-right:6px}.fv-bar .sp{flex:1}
.fv-bar .seg{display:flex;border:1px solid #5a6e90;border-radius:6px;overflow:hidden}
.fv-bar .seg button{background:transparent;border:0;color:#cfd8e8;padding:4px 10px;cursor:pointer;font-weight:700}
.fv-bar .seg button.on{background:#3d7be0;color:#fff}
.fv-bar label{display:flex;align-items:center;gap:5px;color:#dfe6f2}
.fv-bar input[type=range]{width:110px}
.fv-rf{background:#ff9f1a;border:0;color:#1d2b44;font-weight:800;border-radius:6px;padding:5px 12px;cursor:pointer}
.fv-rf[hidden],.fv-bar .seg[hidden],.fv-bar span[hidden]{display:none}
.fv-side .why{padding:4px 10px 8px;font-size:12px;color:#26354f}.fv-side .why div{margin:3px 0;padding:4px 6px;background:#f6f8fb;border-left:3px solid #ff00ff;border-radius:3px}.fv-side .why small{color:#c0392b;display:block}
.fv-side .verd{margin:8px;padding:8px 10px;border-radius:6px;font-weight:700;font-size:13px}.fv-side .verd.ok{background:#e7f6ec;color:#16833a}.fv-side .verd.ng{background:#fdecea;color:#c0392b}.fv-side .verd small{display:block;font-weight:500;color:#41506a;margin-top:3px}
.fv-side .ap{padding:6px 10px 8px;font-size:12.5px;color:#26354f}.fv-side .ap li{margin:2px 0}.fv-side .ap i{display:inline-block;width:10px;height:10px;border-radius:2px;background:#ff00ff;margin-right:5px;vertical-align:-1px}
.fv-x{background:#c0392b;border:0;color:#fff;width:28px;height:24px;border-radius:5px;cursor:pointer;font-size:15px}
.fv-body{flex:1;display:grid;grid-template-columns:250px 1fr 330px;min-height:0}
.fv-tree{background:#fff;border-right:1px solid #c5ccd8;overflow:auto;font-size:12.5px;padding:6px 0}
.fv-tree .h{padding:5px 10px;font-weight:700;color:#1d2b44;background:#eef2f8;border-bottom:1px solid #dde3ec;margin-top:4px}
.fv-tree .i{padding:3px 10px 3px 22px;cursor:pointer;color:#26354f;white-space:nowrap}
.fv-tree .i.l2{padding-left:34px}
.fv-tree .i:hover{background:#e6eefc}.fv-tree .i.on{background:#3d7be0;color:#fff}
.fv-tree .s{padding:2px 10px 2px 22px;color:#5d6b82;font-size:11.5px}
.fv-cv{position:relative;background:linear-gradient(#5f7392,#c9d2df);min-width:0}
.fv-cv canvas{display:block}
.fv-leg{position:absolute;left:12px;top:12px;background:rgba(255,255,255,.88);border:1px solid #9aa7bb;padding:6px 8px;font:11px Consolas,monospace;color:#111}
.fv-leg .tt{font:700 12px 'Malgun Gothic';margin-bottom:4px}
.fv-leg .r{display:flex;align-items:center;gap:6px;height:16px}.fv-leg .r i{width:22px;height:16px;display:block}
.fv-leg .r span{width:86px}.fv-leg .r em{font-style:normal;color:#555;width:42px;text-align:right}
.fv-info{position:absolute;left:12px;bottom:10px;font:12px Consolas,'Malgun Gothic',monospace;color:#0c1a33;line-height:1.5;white-space:pre}
.fv-tag{position:absolute;pointer-events:none;font:700 11px Consolas,monospace;padding:1px 5px;border-radius:3px;white-space:nowrap;transform:translate(8px,-50%)}
.fv-tag.mx{background:#ff3b30;color:#fff}.fv-tag.op{background:rgba(255,255,255,.85);color:#b45309;border:1px dashed #d97706;font:600 11px 'Malgun Gothic',sans-serif}
.fv-leg .k{display:flex;align-items:center;gap:6px;margin-top:6px;font:11px 'Malgun Gothic';color:#222}.fv-leg .k i{width:22px;height:10px;display:block;border-radius:2px}.fv-tag.mn{background:#1e5eff;color:#fff}
.fv-views{position:absolute;right:10px;top:10px;display:flex;gap:4px}
.fv-views button{background:rgba(255,255,255,.85);border:1px solid #9aa7bb;border-radius:4px;padding:3px 8px;cursor:pointer;font-size:12px}
.fv-side{background:#fff;border-left:1px solid #c5ccd8;overflow:auto;font-size:12px}
.fv-side h5{margin:0;padding:7px 10px;background:#eef2f8;border-bottom:1px solid #dde3ec;font-size:12.5px;color:#1d2b44}
.fv-side table{width:100%;border-collapse:collapse}
.fv-side td,.fv-side th{padding:3px 6px;border-bottom:1px solid #edf0f5;text-align:right;font-family:Consolas,monospace}
.fv-side th{background:#f6f8fb;font-family:'Malgun Gothic';font-weight:700;color:#41506a;position:sticky;top:0}
.fv-side td:first-child,.fv-side th:first-child{text-align:left}
.fv-side .kp{display:grid;grid-template-columns:1fr 1fr;gap:6px;padding:8px}
.fv-side .kp div{border:1px solid #dde3ec;border-radius:6px;padding:6px 8px;color:#5d6b82;font-size:11px}
.fv-side .kp b{display:block;font-size:16px;color:#1d2b44}.fv-side .kp .ng b{color:#c0392b}.fv-side .kp .ok b{color:#16833a}
`;
  document.head.appendChild(s);
}

function dom() {
  css();
  const d = document.createElement('div'); d.className = 'fv'; d.id = 'fv'; d.hidden = true;
  d.innerHTML = `<div class="fv-win">
  <div class="fv-bar"><b class="t">EFEM 프레임 구조해석 결과</b>
    <span id="fvBAl" style="color:#b9c6dc">비교</span><div class="seg" id="fvBA"><button data-v="before">보강 전</button><button data-v="after">보강 후</button></div>
    <label>변형 배율 <input type="range" id="fvK" min="0" max="300" value="100"><b id="fvKv"></b></label>
    <label><input type="checkbox" id="fvUnd" checked>미변형 형상</label>
    <label><input type="checkbox" id="fvLd" checked>하중·구속</label>
    <label><input type="checkbox" id="fvAn">애니메이션</label><label><input type="checkbox" id="fvOp" checked>개구부 표시</label><label><input type="checkbox" id="fvRfc" checked>보강 구분 색</label>
    <button class="fv-rf" id="fvRf" hidden>자동 보강 실행 →</button><span class="sp"></span><span id="fvCase" style="color:#b9c6dc"></span><button class="fv-x" id="fvX" title="닫기">✕</button></div>
  <div class="fv-body"><div class="fv-tree" id="fvTree"></div>
    <div class="fv-cv" id="fvCv"><div class="fv-leg" id="fvLeg"></div><div class="fv-info" id="fvInfo"></div>
      <div class="fv-views"><button data-v="iso">등각</button><button data-v="front">정면</button><button data-v="side">측면</button><button data-v="top">위</button></div>
      <div class="fv-tag mx" id="fvMx"></div><div class="fv-tag mn" id="fvMn"></div></div>
    <div class="fv-side" id="fvSide"></div></div></div>`;
  document.body.appendChild(d);
  el = { root: d, cv: d.querySelector('#fvCv'), tree: d.querySelector('#fvTree'), leg: d.querySelector('#fvLeg'), info: d.querySelector('#fvInfo'),
    side: d.querySelector('#fvSide'), reinf: d.querySelector('#fvRf'), mx: d.querySelector('#fvMx'), mn: d.querySelector('#fvMn'), kv: d.querySelector('#fvKv') };
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  el.cv.prepend(renderer.domElement);
  scene = new THREE.Scene();
  scene.add(new THREE.AmbientLight(0xffffff, 0.75)); const dl = new THREE.DirectionalLight(0xffffff, 0.9); dl.position.set(1, -2, 3); scene.add(dl);
  camera = new THREE.PerspectiveCamera(30, 1, 10, 1e6); camera.up.set(0, 0, 1);
  ctl = new OrbitControls(camera, renderer.domElement); ctl.enableDamping = true;
  grp = new THREE.Group(); scene.add(grp);
  d.querySelector('#fvX').onclick = close;
  d.querySelector('#fvRf').onclick = () => { if (V.onReinf) V.onReinf(); };
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !d.hidden) close(); });
  d.querySelectorAll('#fvBA button').forEach(b => b.onclick = () => { V.ba = b.dataset.v; build(); });
  d.querySelector('#fvK').oninput = build;
  d.querySelector('#fvUnd').onchange = e => { V.und = e.target.checked; build(); };
  d.querySelector('#fvLd').onchange = e => { V.loads = e.target.checked; build(); };
  d.querySelector('#fvOp').onchange = e => { V.op = e.target.checked; build(); };
  d.querySelector('#fvRfc').onchange = e => { V.rfc = e.target.checked; build(); };
  d.querySelector('#fvAn').onchange = e => { V.anim = e.target.checked; V.t0 = performance.now(); build(); };
  d.querySelectorAll('.fv-views button').forEach(b => b.onclick = () => view(b.dataset.v));
  new ResizeObserver(size).observe(el.cv);
  V.built = true;
}

function size() {
  const w = el.cv.clientWidth, h = el.cv.clientHeight; if (!w || !h) return;
  renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix();
}

const RF_COL = 0xff2bd6, ORG_COL = 0x1e2a78;   // 새 보강 부재 색 (응력·변위 색과 겹치지 않는 분홍)

function added() {
  // a member of the 'after' model is new when its middle point does not lie on any member of the 'before' model
  // (members get split by new nodes, so matching end points is not enough); new supports compare by position
  const B = V.R.before, A = V.R.after, key = p => p.map(v => Math.round(v)).join(',');
  const segs = B.members.map(([i, j]) => [B.nodes[i], B.nodes[j]]);
  const onB = q => segs.some(([a, b]) => {
    const d = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], L2 = d[0] ** 2 + d[1] ** 2 + d[2] ** 2;
    const t = ((q[0] - a[0]) * d[0] + (q[1] - a[1]) * d[1] + (q[2] - a[2]) * d[2]) / L2;
    if (t < -1e-6 || t > 1 + 1e-6) return false;
    return (a[0] + t * d[0] - q[0]) ** 2 + (a[1] + t * d[1] - q[1]) ** 2 + (a[2] + t * d[2] - q[2]) ** 2 < 1;
  });
  const bs = new Set(B.supports.map(i => key(B.nodes[i])));
  const mem = new Set(), sup = new Set();
  A.members.forEach(([i, j], e) => {
    const m = [0, 1, 2].map(k => (A.nodes[i][k] + A.nodes[j][k]) / 2);
    if (!onB(m)) mem.add(e);
  });
  A.supports.forEach(i => { if (!bs.has(key(A.nodes[i]))) sup.add(i); });
  return { mem, sup };
}
function foot(p, rad) {
  const pad = new THREE.Mesh(new THREE.CylinderGeometry(rad * 4.5, rad * 5, rad * 1.4, 28), new THREE.MeshLambertMaterial({ color: 0x6b7280 }));
  pad.rotation.x = Math.PI / 2; pad.position.set(p[0], p[1], p[2] - rad * 7); grp.add(pad);
  const stud = new THREE.Mesh(new THREE.CylinderGeometry(rad * 0.9, rad * 0.9, rad * 6, 12), new THREE.MeshLambertMaterial({ color: 0xff00ff }));
  stud.rotation.x = Math.PI / 2; stud.position.set(p[0], p[1], p[2] - rad * 3.5); grp.add(stud);
  const nut = new THREE.Mesh(new THREE.CylinderGeometry(rad * 1.8, rad * 1.8, rad * 1.1, 6), new THREE.MeshLambertMaterial({ color: 0x9ca3af }));
  nut.rotation.x = Math.PI / 2; nut.position.set(p[0], p[1], p[2] - rad * 1.6); grp.add(nut);
}
function model() { return V.R[V.ba] || V.R.after; }
function bbox(m) {
  const b = new THREE.Box3(); m.nodes.forEach(p => b.expandByPoint(new THREE.Vector3(...p))); return b;
}
function view(v) {
  const b = bbox(model()), c = b.getCenter(new THREE.Vector3()), r = b.getSize(new THREE.Vector3()).length() * 1.25;
  const dir = { iso: [-0.9, -1.25, 0.75], front: [0, -1, 0.02], side: [-1, 0, 0.02], top: [0, -0.001, 1] }[v] || [-0.9, -1.25, 0.75];
  const d = new THREE.Vector3(...dir).normalize();
  camera.position.copy(c).addScaledVector(d, r / Math.tan(camera.fov * Math.PI / 360) * 0.55); ctl.target.copy(c); ctl.update();
}

// value of the chosen result: per node (vector) or per member
function nodeVec(m, i, mode) { return mode >= 0 ? m.modes[mode].shape[i] : m.u[i]; }
function compOf(v, id) { return id === 'dx' ? v[0] : id === 'dy' ? v[1] : id === 'dz' ? v[2] : Math.hypot(v[0], v[1], v[2]); }
function elemVal(m, e, id) {
  if (id === 'S') return m.stress[e];
  const f = m.forces[e] || [0, 0, 0]; return id === 'N' ? f[0] : id === 'My' ? f[1] : f[2];
}

// displaced points along one member (cubic beam shape for the static case, straight for modes)
function memberPts(m, mem, k, mode, n) {
  const [i, j] = mem, a = new THREE.Vector3(...m.nodes[i]), b = new THREE.Vector3(...m.nodes[j]);
  const e = b.clone().sub(a), L = e.length(); e.normalize();
  const ui = new THREE.Vector3(...nodeVec(m, i, mode)), uj = new THREE.Vector3(...nodeVec(m, j, mode));
  const pts = [], disp = [];
  const herm = mode < 0 && m.r;
  let si, sj, uit, ujt, ai, aj;
  if (herm) {
    si = new THREE.Vector3(...m.r[i]).cross(e); sj = new THREE.Vector3(...m.r[j]).cross(e);
    ai = ui.dot(e); aj = uj.dot(e);
    uit = ui.clone().addScaledVector(e, -ai); ujt = uj.clone().addScaledVector(e, -aj);
  }
  for (let s = 0; s <= n; s++) {
    const t = s / n; let d;
    if (herm) {
      const h1 = 1 - 3 * t * t + 2 * t ** 3, h2 = t - 2 * t * t + t ** 3, h3 = 3 * t * t - 2 * t ** 3, h4 = -t * t + t ** 3;
      d = uit.clone().multiplyScalar(h1).addScaledVector(si, h2 * L).addScaledVector(ujt, h3).addScaledVector(sj, h4 * L).addScaledVector(e, (1 - t) * ai + t * aj);
    } else d = ui.clone().lerp(uj, t);
    disp.push(d.clone());
    pts.push(a.clone().lerp(b, t).addScaledVector(d, k));
  }
  return { pts, disp };
}

function bandCol(v, lo, hi) {
  const f = hi > lo ? (v - lo) / (hi - lo) : 0;
  return BANDS[Math.max(0, Math.min(NB - 1, Math.floor(f * NB - 1e-9)))];
}

function build(full = true) {
  if (!V.R) return;
  const m = model();
  const hasAfter = V.R.history.length > 1;
  if (!hasAfter) V.ba = 'before';
  el.root.querySelectorAll('#fvBA button').forEach(b => b.classList.toggle('on', b.dataset.v === V.ba));
  el.root.querySelector('#fvBA').hidden = !hasAfter; el.root.querySelector('#fvBAl').hidden = !hasAfter;
  const h0 = V.R.history[0];
  el.reinf.hidden = hasAfter || h0.ok;
  const nw = V.ba === 'after' ? added() : { mem: new Set(), sup: new Set() };
  const mode = V.mode, R = RESULTS.find(r => r.id === V.res) || RESULTS[0];
  const size = bbox(m).getSize(new THREE.Vector3()).length();
  const refMax = mode >= 0 ? 1 : Math.max(V.R.before.dmax, 1e-9);   // same scale before / after so the gain is visible
  const kAuto = 0.06 * size / refMax, kRel = +el.root.querySelector('#fvK').value / 100;
  let k = kAuto * kRel;
  if (V.anim) k *= Math.sin((performance.now() - V.t0) / 1000 * Math.PI * 1.2);
  el.kv.textContent = mode >= 0 ? `×${(kAuto * kRel).toFixed(0)} (정규화)` : `×${(kAuto * kRel).toFixed(0)}`;
  while (grp.children.length) { const o = grp.children.pop(); o.geometry && o.geometry.dispose(); }
  const hh = V.ba === 'before' ? V.R.history[0] : V.R.history[V.R.history.length - 1];
  const big = (hh.applied || []).includes('upgrade') || V.R.sz.profile === '40x40';
  const rad = size * 0.0042 * (big ? 1.35 : 1), NS = 24;
  // value range
  const isElem = mode < 0 && R.kind === 'elem';
  let vals = [];
  if (isElem) vals = m.members.map((_, e) => elemVal(m, e, R.id));
  const segs = m.members.map(mem => memberPts(m, mem, k, mode, NS));
  const sv = (d) => mode >= 0 ? d.length() : compOf([d.x, d.y, d.z], R.id);
  if (!isElem) segs.forEach(s => s.disp.forEach(d => vals.push(sv(d))));
  let lo = Math.min(...vals), hi = Math.max(...vals);
  if (Math.abs(hi - lo) < 1e-12) hi = lo + 1e-9;
  const sep = V.rfc && nw.mem.size > 0;        // 보강 후 화면에서 기존 부재(남색) / AI 추가 보강(분홍) 구분
  // tubes with banded colours
  m.members.forEach((mem, e) => {
    const { pts, disp } = segs[e];
    if (nw.mem.has(e)) return;                  // 새 보강 부재는 아래에서 단색으로 (원래 부재와 구분)
    if (sep) {                                  // 보강 구분 색: 원래 있던 부재(모델링한 보강 포함) = 남색
      const curve = new THREE.CatmullRomCurve3(pts, false, 'centripetal');
      grp.add(new THREE.Mesh(new THREE.TubeGeometry(curve, NS * 2, rad, 7, false), new THREE.MeshLambertMaterial({ color: ORG_COL })));
      return;
    }
    const curve = new THREE.CatmullRomCurve3(pts, false, 'centripetal');
    const g = new THREE.TubeGeometry(curve, NS * 2, rad, 7, false);
    const cols = new Float32Array(g.attributes.position.count * 3);
    for (let s = 0; s <= NS * 2; s++) {
      const t = s / (NS * 2), q = Math.min(NS, Math.round(t * NS));
      const c = bandCol(isElem ? vals[e] : sv(disp[q]), lo, hi);
      for (let r = 0; r <= 7; r++) { const idx = (s * 8 + r) * 3; cols[idx] = c.r; cols[idx + 1] = c.g; cols[idx + 2] = c.b; }
    }
    g.setAttribute('color', new THREE.BufferAttribute(cols, 3));
    grp.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true })));
  });
  if (nw.mem.size || nw.sup.size) {           // reinforcement added in the 'after' model
    m.members.forEach((mem, e) => {
      if (!nw.mem.has(e)) return;
      const curve = new THREE.CatmullRomCurve3(segs[e].pts, false, 'centripetal');
      grp.add(new THREE.Mesh(new THREE.TubeGeometry(curve, NS * 2, rad * 1.25, 10, false), new THREE.MeshLambertMaterial({ color: RF_COL, emissive: 0x5a0040 })));
      grp.add(new THREE.Mesh(new THREE.TubeGeometry(curve, NS * 2, rad * 2.2, 10, false), new THREE.MeshBasicMaterial({ color: RF_COL, transparent: true, opacity: 0.18, depthWrite: false })));
    });
    for (const sIdx of nw.sup) foot(m.nodes[sIdx], rad);
  }
  const opTags = [];
  if (V.op && m.openings) {                 // openings that reinforcement must not block (door, load-lock slit, LPM window, FFU)
    for (const o of m.openings) {
      const [x0, y0, z0, x1, y1, z1] = o.box;
      const g = new THREE.BoxGeometry(Math.max(x1 - x0, 8), Math.max(y1 - y0, 8), Math.max(z1 - z0, 8));
      const mesh = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: 0xffb347, transparent: true, opacity: 0.07, depthWrite: false, side: THREE.DoubleSide }));
      mesh.position.set((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2); grp.add(mesh);
      opTags.push([mesh.position.clone(), `${o.name} · 개구부`]);
      const e = new THREE.LineSegments(new THREE.EdgesGeometry(g), new THREE.LineDashedMaterial({ color: 0xd97706, dashSize: 25, gapSize: 15, transparent: true, opacity: 0.7 }));
      e.computeLineDistances();
      e.position.copy(mesh.position); grp.add(e);
    }
  }
  if (V.und) {
    const p = []; m.members.forEach(([i, j]) => p.push(...m.nodes[i], ...m.nodes[j]));
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
    grp.add(new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0x3a4558, transparent: true, opacity: 0.55 })));
  }
  if (V.loads && mode < 0) {
    for (const s of m.supports) {                // constraint symbol (triangle); levelling feet drawn as pad + stud
      if ((m.feet || []).includes(s)) { if (!nw.sup.has(s)) foot(m.nodes[s], rad); continue; }
      const c = new THREE.Mesh(new THREE.ConeGeometry(rad * 4, rad * 6, 3), new THREE.MeshLambertMaterial({ color: 0x18a34a }));
      c.rotation.x = Math.PI / 2; c.position.set(...m.nodes[s]); c.position.z -= rad * 3; grp.add(c);
    }
    const L = Object.entries(m.loads || {}), fm = Math.max(1, ...L.map(([, f]) => Math.hypot(...f)));
    for (const [nd, f] of L) {
      const F = new THREE.Vector3(...f), mag = F.length(); if (mag < 1e-6) continue;
      const len = size * (0.03 + 0.07 * Math.sqrt(mag / fm)), dir = F.clone().normalize();
      const end = new THREE.Vector3(...m.nodes[+nd]);
      grp.add(new THREE.ArrowHelper(dir, end.clone().addScaledVector(dir, -len), len, 0xd62828, len * 0.3, len * 0.15));
    }
  }
  if (!full) return;
  // legend
  const cnt = new Array(NB).fill(0), all = isElem ? vals : segs.flatMap(s => s.disp.map(sv));
  all.forEach(v => cnt[Math.max(0, Math.min(NB - 1, Math.floor((v - lo) / (hi - lo) * NB - 1e-9)))]++);
  const unit = mode >= 0 ? '정규화' : R.unit;
  let lg = sep ? `<div class="tt">보강 구분 보기 <small style="font-weight:400">(${R.name} 최대·최소만 표시)</small></div>` : `<div class="tt">${mode >= 0 ? `MODE ${mode + 1} 상대 변위` : R.name} [${unit}]</div>`;
  if (!sep) for (let b = NB; b >= 0; b--) {
    const v = lo + (hi - lo) * b / NB;
    lg += `<div class="r"><i style="background:${b ? '#' + BANDS[b - 1].getHexString() : 'transparent'};height:${b ? 16 : 0}px"></i><span>${fmtE(v)}</span><em>${b ? (100 * cnt[b - 1] / all.length).toFixed(1) + '%' : ''}</em></div>`;
  }
  if (sep) lg += `<div class="k"><i style="background:#${new THREE.Color(ORG_COL).getHexString()}"></i>기존 부재 (모델링한 보강 포함)</div>`;
  if (nw.mem.size) lg += `<div class="k"><i style="background:#${new THREE.Color(RF_COL).getHexString()}"></i>AI가 새로 추가한 보강</div>`;
  if (sep) lg += `<div class="k" style="color:#667">결과 색(변위·응력)을 보려면 위 ‘보강 구분 색’ 끄기</div>`;
  if (V.op && m.openings) lg += `<div class="k"><i style="background:rgba(255,179,71,.25);border:1px dashed #d97706"></i>개구부 (부재 아님 · 보강이 막지 않는 자리)</div>`;
  el.leg.innerHTML = lg;
  // max / min markers
  let imx = 0, imn = 0, pmx, pmn;
  if (isElem) {
    vals.forEach((v, e) => { if (v > vals[imx]) imx = e; if (v < vals[imn]) imn = e; });
    const mid = e => segs[e].pts[NS >> 1];
    pmx = mid(imx); pmn = mid(imn);
  } else {
    let bx = -Infinity, bn = Infinity;
    segs.forEach(s => s.disp.forEach((d, q) => { const v = sv(d); if (v > bx) { bx = v; pmx = s.pts[q]; } if (v < bn) { bn = v; pmn = s.pts[q]; } }));
  }
  V.tags = [[el.mx, pmx, `MAX ${fmt(hi, unit === '정규화' ? 'mm' : unit)}`], [el.mn, pmn, `MIN ${fmt(lo, unit === '정규화' ? 'mm' : unit)}`]];
  el.opT = el.opT || [];                         // 개구부 이름표 (도어·슬릿·LPM 창·FFU): 부재가 아니라 보강이 막으면 안 되는 자리
  while (el.opT.length < opTags.length) { const t = document.createElement('div'); t.className = 'fv-tag op'; el.cv.appendChild(t); el.opT.push(t); }
  el.opT.forEach((t, i) => { if (i < opTags.length) V.tags.push([t, opTags[i][0], opTags[i][1]]); else t.style.display = 'none'; });
  const H = V.R.history, last = H[H.length - 1], h = V.ba === 'before' ? H[0] : last;
  el.info.textContent = [`TriFab EFEM Configurator · Post-Processor`,
    `해석: ${mode >= 0 ? '모드해석 (고유치)' : '선형 정적해석'}${V.R.history.length > 1 ? ' · ' + (V.ba === 'before' ? '보강 전' : '보강 후') : ''}`,
    `결과: ${mode >= 0 ? `MODE ${mode + 1}  FREQ = ${m.modes[mode].f.toFixed(4)} Hz` : `${R.name} [${R.unit}]`}`,
    `변형 배율: ${(kAuto * kRel).toFixed(1)}${V.anim ? ' (애니메이션)' : ''}`,
    `요소 ${m.members.length} (1D 바) · 절점 ${m.nodes.length} · 구속 ${m.supports.length}` + (V.ba === 'after' ? `  ·  보강 ${(h.applied || []).length}개 (오른쪽 목록)` : '')].join('\n');
  el.root.querySelector('#fvCase').textContent = `프레임 ${V.R.sz.W.toFixed(0)}×${V.R.sz.D.toFixed(0)}×${V.R.sz.H.toFixed(0)} · ${h.applied && h.applied.includes('upgrade') ? '40x40' : V.R.sz.profile}`;
  side(m, R, mode, isElem ? vals : null, h);
  tree(m);
}

function tree(m) {
  const H = V.R.history, h = V.ba === 'before' ? H[0] : H[H.length - 1];
  const it = (id, name, cls = '') => `<div class="i ${cls} ${V.mode < 0 && V.res === id ? 'on' : ''}" data-r="${id}">${name}</div>`;
  const tot = Object.values(m.loads || {}).reduce((a, f) => a + f[2], 0);
  const L = V.R.loads || {};
  el.tree.innerHTML = `<div class="h">▾ 해석 모델</div>
    <div class="s">절점 ${m.nodes.length} · 바 요소 ${m.members.length}</div><div class="s">구속 ${m.supports.length}곳 (캐스터, 병진 고정)</div>
    <div class="s">재질 알루미늄 E 69,000 MPa</div><div class="s">단면 ${h.applied && h.applied.includes('upgrade') ? '40×40' : V.R.sz.profile} 프로파일</div>
    <div class="h">▾ 하중</div>
    <div class="s">FFU ${L.ffu_kg ?? '-'} kg · 로봇 ${L.robot_kg ?? '-'} kg</div><div class="s">로봇 동작 ${L.robot_force ?? '-'} N · LPM ${L.lpm_kg ?? '-'} kg</div>
    <div class="s">자중 ${L.self_weight === false ? '제외' : '포함'} · 합계 Fz ${Math.round(tot).toLocaleString()} N</div>
    <div class="h">▾ 해석 결과 · 선형 정적</div>
    <div class="s">변위</div>${it('dsum', '전체 변위', 'l2')}${it('dx', 'X 변위', 'l2')}${it('dy', 'Y 변위', 'l2')}${it('dz', 'Z 변위', 'l2')}
    <div class="s">바요소</div>${it('N', '축력', 'l2')}${it('My', 'Y방향 굽힘 모멘트', 'l2')}${it('Mz', 'Z방향 굽힘 모멘트', 'l2')}${it('S', '조합 응력', 'l2')}
    <div class="h">▾ 해석 결과 · 모드해석</div>
    ${(m.modes || []).map((md, i) => `<div class="i ${V.mode === i ? 'on' : ''}" data-m="${i}">MODE ${i + 1} (FREQ = ${md.f.toFixed(3)})</div>`).join('')}`;
  el.tree.querySelectorAll('[data-r]').forEach(d => d.onclick = () => { V.mode = -1; V.res = d.dataset.r; build(); });
  el.tree.querySelectorAll('[data-m]').forEach(d => d.onclick = () => {
    V.mode = +d.dataset.m;
    if (!V.anim) { V.anim = true; V.t0 = performance.now(); el.root.querySelector('#fvAn').checked = true; }
    build();
  });
}

function side(m, R, mode, evals, h) {
  const c = V.R.sz.crit || {};
  const kp = (lab, v, u, ok, sub) => `<div class="${ok == null ? '' : ok ? 'ok' : 'ng'}">${lab}<b>${v} ${u}</b>${sub}</div>`;
  const H = V.R.history, single = H.length < 2;
  const verd = h.ok ? `<div class="verd ok">✓ 기준 만족${single ? ' · 보강 필요 없음' : ''}</div>` :
    `<div class="verd ng">✕ 기준 미달${single ? ' → 위 \'자동 보강 실행\'' : ''}<small>${(h.fails || []).join('<br>')}</small></div>`;
  let s = verd;
  if (V.ba === 'after') s += `<h5>적용된 보강 (${H.length - 1}개) · 왜 이 보강인가</h5><div class="why">${H.slice(1).map(x => `<div>${x.step}. ${RNAMES[x.key] || x.name}<small>당시 미달: ${(x.why || []).join(', ') || '-'}</small></div>`).join('')}</div><div class="ap"><i></i>분홍색 = AI가 새로 추가한 보강 (부재·레벨링 풋) · 남색 = 기존 부재</div><div class="ap"><i style="background:#ff9f1a"></i>주황 반투명 = 개구부 (좌우 도어·로드락 슬릿·LPM 창·FFU), 보강을 넣지 않는 곳</div>`;
  s += `<h5>판정 (${single ? '현재 프레임' : V.ba === 'before' ? '보강 전' : '보강 후'})</h5><div class="kp">
    ${kp('FFU 장착부 변위', h.d_ffu.toFixed(3), 'mm', h.judge.ffu, `기준 ≤ ${c.crit_ffu}`)}${kp('로봇 장착부 변위', h.d_robot.toFixed(3), 'mm', h.judge.robot, `기준 ≤ ${c.crit_robot}`)}
    ${kp('최대 조합 응력', h.smax.toFixed(1), 'MPa', h.judge.stress, `허용 ≤ ${c.crit_stress || 70}`)}${kp('1차 고유진동수', h.f && h.f.length ? h.f[0].toFixed(2) : '-', 'Hz', h.judge.freq == null ? null : h.judge.freq, c.crit_f1 ? `기준 ≥ ${c.crit_f1} · 팀 목표` : '참고')}</div>`;
  if (mode >= 0) {
    s += `<h5>고유치 해석 결과</h5><table><tr><th>모드</th><th>진동수 Hz</th><th>주기 s</th><th>주 방향</th></tr>` +
      m.modes.map((md, i) => {
        const sm = [0, 1, 2].map(a => md.shape.reduce((t, v) => t + v[a] * v[a], 0)), ax = 'XYZ'[sm.indexOf(Math.max(...sm))];
        return `<tr style="${i === mode ? 'background:#e6eefc' : ''}"><td>MODE ${i + 1}</td><td>${md.f.toFixed(4)}</td><td>${(1 / md.f).toFixed(4)}</td><td>${ax}</td></tr>`;
      }).join('') + `</table>`;
  } else if (evals) {
    const order = evals.map((v, e) => e).sort((a, b) => Math.abs(evals[b]) - Math.abs(evals[a])).slice(0, 15);
    s += `<h5>${R.name} 상위 15 요소 [${R.unit}]</h5><table><tr><th>요소</th><th>절점 i-j</th><th>부재</th><th>값</th></tr>` +
      order.map(e => { const [i, j, tag] = m.members[e]; return `<tr><td>${e + 1}</td><td>${i + 1}-${j + 1}</td><td>${TAGS[tag] || tag}</td><td>${fmt(evals[e], R.unit)}</td></tr>`; }).join('') + `</table>`;
  } else {
    const nv = m.u.map(v => compOf(v, R.id));
    const order = nv.map((v, i) => i).sort((a, b) => Math.abs(nv[b]) - Math.abs(nv[a])).slice(0, 15);
    const mark = i => i === m.ffu_node ? ' (FFU)' : i === m.robot_node ? ' (로봇)' : m.supports.includes(i) ? ' (구속)' : '';
    s += `<h5>${R.name} 상위 15 절점 [mm]</h5><table><tr><th>절점</th><th>X</th><th>Y</th><th>Z</th><th>값</th></tr>` +
      order.map(i => `<tr><td>${i + 1}${mark(i)}</td><td>${m.u[i][0].toFixed(4)}</td><td>${m.u[i][1].toFixed(4)}</td><td>${m.u[i][2].toFixed(4)}</td><td>${nv[i].toFixed(4)}</td></tr>`).join('') + `</table>`;
  }
  if (!single) s += `<h5>보강 이력</h5><table><tr><th>단계</th><th>FFU</th><th>로봇</th><th>MPa</th><th>Hz</th></tr>` +
    V.R.history.map(x => `<tr><td>${x.step} ${x.name}</td><td>${x.d_ffu.toFixed(3)}</td><td>${x.d_robot.toFixed(3)}</td><td>${x.smax.toFixed(1)}</td><td>${x.f && x.f.length ? x.f[0].toFixed(2) : '-'}</td></tr>`).join('') + `</table>`;
  el.side.innerHTML = s;
}

function loop() {
  raf = requestAnimationFrame(loop);
  if (V.anim && performance.now() - (V.tb || 0) > 40) { V.tb = performance.now(); build(false); }
  ctl.update(); renderer.render(scene, camera);
  const w = el.cv.clientWidth, h = el.cv.clientHeight;
  for (const [d, p, t] of V.tags || []) {
    if (!p || V.anim) { d.style.display = 'none'; continue; }
    const v = p.clone().project(camera); d.style.display = v.z < 1 ? '' : 'none';
    d.style.left = ((v.x + 1) / 2 * w) + 'px'; d.style.top = ((1 - v.y) / 2 * h) + 'px'; d.textContent = t;
  }
}

export function openFemView(R, ba, onReinf) {
  if (!R) return;
  if (!V.built) dom();
  if (onReinf) V.onReinf = onReinf;
  const first = V.R == null;
  V.R = R; V.ba = R.history.length > 1 ? (ba || 'after') : 'before'; V.mode = -1; V.res = V.res || 'dsum';
  el.root.hidden = false; size();
  build(); if (first || !V.viewed) { view('iso'); V.viewed = true; }
  cancelAnimationFrame(raf); loop();
}
export function close() { if (el.root) el.root.hidden = true; cancelAnimationFrame(raf); }
