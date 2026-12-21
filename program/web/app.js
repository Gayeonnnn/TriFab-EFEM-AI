// TriFab EFEM Configurator - screen (three.js). Units: mm, Z up, world = ISSG cluster coordinates.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { CSS2DRenderer, CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { openFemView } from './femview.js';
import { openAiView } from './aiview.js';

const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const D2R = Math.PI / 180;
const api = {
  get: u => fetch(u).then(r => r.json()),
  post: (u, b) => fetch(u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }).then(r => r.json()),
};
let META = null, LAY = null, PROC = null;
const params = {};

// =====================================================================================  scene
const vp = $('#viewport');
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
vp.appendChild(renderer.domElement);
const labelR = new CSS2DRenderer();
Object.assign(labelR.domElement.style, { position: 'absolute', top: '0', left: '0', pointerEvents: 'none' });
vp.appendChild(labelR.domElement);

const scene = new THREE.Scene();
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.75;
const camera = new THREE.PerspectiveCamera(32, 1, 20, 80000);
camera.up.set(0, 0, 1);
camera.position.set(4200, -6200, 4200);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true; controls.dampingFactor = 0.08;
controls.target.set(0, -900, 900);
scene.add(new THREE.HemisphereLight(0xffffff, 0x9aa7b8, 1.1));
const sun = new THREE.DirectionalLight(0xffffff, 1.6); sun.position.set(3000, -5000, 8000); scene.add(sun);
const fill = new THREE.DirectionalLight(0xdde8ff, 0.6); fill.position.set(-5000, 3000, 3000); scene.add(fill);

// floor: light grey with a 600 mm raised-floor tile grid
{
  const c = document.createElement('canvas'); c.width = c.height = 256;
  const g = c.getContext('2d'); g.fillStyle = '#e9edf2'; g.fillRect(0, 0, 256, 256);
  g.strokeStyle = '#cfd6df'; g.lineWidth = 3; g.strokeRect(0, 0, 256, 256);
  g.fillStyle = '#dde3ea'; for (let i = 0; i < 8; i++) for (let j = 0; j < 8; j++) { g.beginPath(); g.arc(16 + i * 32, 16 + j * 32, 3, 0, 7); g.fill(); }
  const tex = new THREE.CanvasTexture(c); tex.wrapS = tex.wrapT = THREE.RepeatWrapping; tex.repeat.set(20, 20);
  tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
  const fl = new THREE.Mesh(new THREE.PlaneGeometry(12000, 12000), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.9 }));
  fl.position.set(0, -600, -1); scene.add(fl);
}

function resize() {
  const w = vp.clientWidth, h = vp.clientHeight;
  renderer.setSize(w, h); labelR.setSize(w, h);
  camera.aspect = w / h; camera.updateProjectionMatrix();
}
window.addEventListener('resize', () => { resize(); if (TL) drawMarks(); });

// materials
const M = {
  prof: new THREE.MeshStandardMaterial({ color: 0xc9ced6, metalness: 0.6, roughness: 0.35 }),
  panel: new THREE.MeshPhysicalMaterial({ color: 0xe3e8ee, metalness: 0.1, roughness: 0.5, side: THREE.DoubleSide }),
  front: new THREE.MeshPhysicalMaterial({ color: 0xdde3ea, metalness: 0.2, roughness: 0.45, side: THREE.DoubleSide }),
  dim: new THREE.LineBasicMaterial({ color: 0x1d4ed8, depthTest: false, transparent: true }),
  dimCh: new THREE.LineBasicMaterial({ color: 0xea580c, depthTest: false, transparent: true }),
  window: new THREE.MeshPhysicalMaterial({ color: 0xbfe1ff, roughness: 0.05, transparent: true, opacity: 0.18, depthWrite: false, side: THREE.DoubleSide }),
  blank: new THREE.MeshStandardMaterial({ color: 0xf2f2ef, metalness: 0.1, roughness: 0.5 }),
  steel: new THREE.MeshStandardMaterial({ color: 0x5a6068, metalness: 0.7, roughness: 0.4 }),
  paint: new THREE.MeshStandardMaterial({ color: 0xeeeeea, metalness: 0.05, roughness: 0.5 }),
  wafer: new THREE.MeshPhysicalMaterial({ color: 0x9aa9c8, metalness: 0.85, roughness: 0.18, iridescence: 0.6, iridescenceIOR: 1.45, emissive: 0x000000 }),
  vtm: new THREE.MeshStandardMaterial({ color: 0xd9dde3, metalness: 0.6, roughness: 0.3 }),
  blade: new THREE.MeshStandardMaterial({ color: 0x3b4049, metalness: 0.3, roughness: 0.5 }),
  bladeB: new THREE.MeshStandardMaterial({ color: 0x4f74a6, metalness: 0.3, roughness: 0.5 }),
  env: new THREE.LineBasicMaterial({ color: 0x1d4ed8, transparent: true, opacity: 0.7 }),
  env2: new THREE.LineDashedMaterial({ color: 0xea580c, dashSize: 25, gapSize: 15 }),
};

// =====================================================================================  assets
const loader = new GLTFLoader(); loader.setMeshoptDecoder(MeshoptDecoder);
const T = {};
function loadGLB(key) {
  return new Promise((res, rej) => loader.load(`assets/glb/${key}.glb`, g => {
    g.scene.scale.setScalar(1000);       // GLB is in metres
    g.scene.traverse(o => { if (o.isMesh) { o.material.side = THREE.DoubleSide; } });
    T[key] = g.scene; res(g.scene);
  }, undefined, rej));
}

// world groups
const G = { efem: new THREE.Group(), panels: new THREE.Group(), robot: new THREE.Group(), parts: new THREE.Group(),
  cluster: new THREE.Group(), labels: new THREE.Group(), env: new THREE.Group(), sim: new THREE.Group(), dims: new THREE.Group(), fem: new THREE.Group() };
Object.values(G).forEach(g => scene.add(g));
const R = { groups: {} };       // robot containers by STEP group name
const clusterNodes = {};
const clusterBoxes = [];

function setupCluster() {
  const c = T.issg; G.cluster.add(c);
  c.traverse(o => {
    const m = /^cl_(.+?)__\d+$/.exec(o.name || '');
    if (m) (clusterNodes[m[1]] = clusterNodes[m[1]] || []).push(o);
  });
  // boxes of every leaf mesh, so the close-up can hide whatever sits above the wafer
  c.updateMatrixWorld(true);
  c.traverse(o => { if (o.isMesh) { o.geometry.computeBoundingBox(); clusterBoxes.push({ o, b: o.geometry.boundingBox.clone().applyMatrix4(o.matrixWorld) }); } });
}
function setupRobot() {
  const src = T.atm; src.updateMatrixWorld(true);
  const keyOf = n => { const m = /^atm_(\w+?)__\d+$/.exec(n || ''); return m ? m[1] : null; };
  const nodes = []; src.traverse(o => { if (keyOf(o.name)) nodes.push(o); });
  const inv = new THREE.Matrix4().copy(src.matrixWorld).invert();
  for (const o of nodes) {
    const k = keyOf(o.name);
    if (!R.groups[k]) { const g = new THREE.Group(); g.matrixAutoUpdate = false; R.groups[k] = g; G.robot.add(g); }
    const local = new THREE.Matrix4().multiplyMatrices(inv, o.matrixWorld);
    o.parent.remove(o); o.matrixAutoUpdate = false; o.matrix.copy(local); R.groups[k].add(o);
  }
  if (R.groups.wafer) R.groups.wafer.visible = false;
  // tell the two hands of the twin chuck apart: lower hand dark grey, upper hand steel blue
  const tint = { '537': 0x3b4048, '559': 0x4f74a6 };
  for (const [k, c] of Object.entries(tint)) R.groups[k]?.traverse(o => {
    if (o.isMesh) { o.material = o.material.clone(); o.material.color.setHex(c); o.material.metalness = 0.35; o.material.roughness = 0.45; }
  });
}

// =====================================================================================  robot kinematics
const _m = () => new THREE.Matrix4();
const mT = (x, y, z) => _m().makeTranslation(x, y, z);
const mRz = (deg, px = 0, py = 0) => mT(px, py, 0).multiply(_m().makeRotationZ(deg * D2R)).multiply(mT(-px, -py, 0));
function mStretch(ux, uy, uz, px, py, pz, k) {
  const a = k - 1, m = _m();
  m.set(1 + a * ux * ux, a * ux * uy, a * ux * uz, 0, a * uy * ux, 1 + a * uy * uy, a * uy * uz, 0,
        a * uz * ux, a * uz * uy, 1 + a * uz * uz, 0, 0, 0, 0, 1);
  return mT(px, py, pz).multiply(m).multiply(mT(-px, -py, -pz));
}
function robotFK(q) {
  const r = LAY.robot, [bx, by] = r.base;
  const E = [bx + r.L1 * Math.cos(q[0] * D2R), by + r.L1 * Math.sin(q[0] * D2R)];
  const W = [E[0] + r.L2 * Math.cos(q[1] * D2R), E[1] + r.L2 * Math.sin(q[1] * D2R)];
  const C = [W[0] + r.H * Math.cos(q[2] * D2R), W[1] + r.H * Math.sin(q[2] * D2R)];
  return { E, W, C };
}
// twin chuck (ATM_R9_ASSY_v3): two hands on one wrist axis, 537 = lower hand, 559 = upper hand (+14 mm).
// The hand that works points at the station; the idle hand folds back over link 2.
function setRobot(q, zWafer, hands) {
  const r = LAY.robot, [bx, by, bz] = r.base, k = r.k, S = _m().makeScale(1000, 1000, 1000);
  const dz = zWafer - r.z_range[1];
  const lift = r.dS + dz;
  const base = mT(bx, by, bz);
  const E = [r.L1 * Math.cos(q[0] * D2R), r.L1 * Math.sin(q[0] * D2R)];
  const W = [E[0] + r.L2 * Math.cos(q[1] * D2R), E[1] + r.L2 * Math.sin(q[1] * D2R)];
  const e0 = r.elbow0, w0 = r.wrist0;
  const set = (key, m) => { const g = R.groups[key]; if (g) { g.matrix.copy(base).multiply(m).multiply(S); g.matrixWorldNeedsUpdate = true; } };
  const kh = (r.housing_h + r.dS) / r.housing_h;
  set('210', mStretch(0, 0, 1, 0, 0, r.housing_z0, kh));
  set('379', mT(0, 0, lift));
  set('452', mT(0, 0, lift).multiply(mRz(q[0] - r.a1_0)).multiply(mStretch(0, 1, 0, 0, 0, 0, k)));
  set('511', mT(E[0] - e0[0], E[1] - e0[1], lift).multiply(mRz(q[1] - r.a2_0, e0[0], e0[1])).multiply(mStretch(-1, 0, 0, e0[0], e0[1], 0, k)));
  hands = hands || { '537': q[2], '559': q[2] };
  for (const h of ['537', '559']) {
    const a0 = r.a3_0[h];
    set(h, mT(W[0] - w0[0], W[1] - w0[1], lift).multiply(mRz(hands[h] - a0, w0[0], w0[1]))
      .multiply(mStretch(Math.cos(a0 * D2R), Math.sin(a0 * D2R), 0, w0[0], w0[1], 0, k)));
  }
  if (R.groups['559']) R.groups['559'].visible = !!r.twin;
}

// =====================================================================================  EFEM (parametric, same numbers as the STEP)
function clear(g) { while (g.children.length) { const c = g.children[g.children.length - 1]; g.remove(c); c.traverse?.(o => { if (o.isCSS2DObject) o.element.remove(); }); } }
function basisMesh(geo, mat, xAxis, yAxis, zAxis, pos) {
  const m = new THREE.Mesh(geo, mat); m.matrixAutoUpdate = false;
  m.matrix.makeBasis(new THREE.Vector3(...xAxis), new THREE.Vector3(...yAxis), new THREE.Vector3(...zAxis)).setPosition(...pos);
  return m;
}
function rectShape(w, h, holes = []) {
  const s = new THREE.Shape(); s.moveTo(0, 0); s.lineTo(w, 0); s.lineTo(w, h); s.lineTo(0, h); s.lineTo(0, 0);
  for (const [x0, y0, x1, y1] of holes) { const p = new THREE.Path(); p.moveTo(x0, y0); p.lineTo(x0, y1); p.lineTo(x1, y1); p.lineTo(x1, y0); p.lineTo(x0, y0); s.holes.push(p); }
  return s;
}
// team EFEM housing (EFEM_부품추가.step): parts keep their team shape; only depth / mirror / split windows /
// robot plate / aligner table follow the inputs (same rules as engine/housing.py and the STEP output)
let efemBoxes = [];
const perfTex = (() => {
  const c = document.createElement('canvas'); c.width = c.height = 32; const g = c.getContext('2d');
  g.fillStyle = '#fff'; g.fillRect(0, 0, 32, 32); g.globalCompositeOperation = 'destination-out';
  g.beginPath(); g.arc(16, 16, 9.2, 0, 7); g.fill();
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; return t;
})();
function perforated(node) {
  node.geometry.computeBoundingBox(); const b = node.geometry.boundingBox, sz = b.getSize(new THREE.Vector3()), c = b.getCenter(new THREE.Vector3());
  const tex = perfTex.clone(); tex.needsUpdate = true; tex.repeat.set(sz.x * node.scale.x * 1000 / 17.4, sz.y * node.scale.y * 1000 / 17.4);
  const m = new THREE.Mesh(new THREE.BoxGeometry(sz.x, sz.y, Math.max(sz.z, 0.002)),
    new THREE.MeshStandardMaterial({ color: 0xc9cfd6, metalness: 0.55, roughness: 0.4, alphaMap: tex, alphaTest: 0.5, side: THREE.DoubleSide }));
  m.position.copy(c);
  const w = new THREE.Group(); w.position.copy(node.position); w.quaternion.copy(node.quaternion); w.scale.copy(node.scale); w.add(m); w.name = node.name;
  return w;
}
function buildEfem() {
  clear(G.efem); clear(G.panels); clear(G.parts);
  const H = LAY.housing, mx = H.mirror ? -1 : 1;
  const mk = () => { const g = new THREE.Group(); g.position.set(...H.origin); g.scale.set(1000 * mx, 1000, 1000); return g; };
  const cf = mk(), cp = mk(); G.efem.add(cf); G.panels.add(cp);
  for (const src of T.housing.children) {
    const m = /^hz_([A-Z]+)_(.+?)__\d+$/.exec(src.name || ''); if (!m) continue;
    const tag = m[1], rest = m[2];
    if (H.split && (tag === 'LP' || tag === 'LPF')) continue;          // rebuilt below
    if (H.no_aligner && tag === 'AL') continue;                         // no aligner: team table left out
    let o = /_PERF$/.test(rest) ? perforated(src) : src.clone();
    const g = new THREE.Group(); g.add(o); g.name = rest;
    if (tag === 'S') g.scale.y = H.sy;
    else if (tag === 'F' || tag === 'LP' || tag === 'LPF') g.position.y = -H.dD / 2000;
    else if (tag === 'R') g.position.y = H.dD / 2000;
    else if (tag === 'LPR') g.position.set(H.lpr / 1000, -H.dD / 2000, 0);
    else if (tag === 'RB') g.position.set(H.rb[0] / 1000, H.rb[1] / 1000, H.rb[2] / 1000);
    else if (tag === 'AL') g.position.set(H.al[0] / 1000, H.al[1] / 1000, 0);
    (/^(PANEL|DOOR)_/.test(rest) ? cp : cf).add(g);
  }
  if (H.split) {        // front LPM panel + posts rebuilt with windows at the new LPM positions (team coords, mm)
    const cs = new THREE.Group(); cs.position.set(...H.origin); cs.scale.x = mx; G.panels.add(cs);
    const fw = H.front_win, x0 = -692, x1 = 692, zt = H.front_panel_z1, yf = H.y_front - H.dD / 2;
    const wins = H.lpm_x.map(x => [x - fw.half_w - x0, fw.z0, x + fw.half_w - x0, fw.z1]);
    cs.add(basisMesh(new THREE.ExtrudeGeometry(rectShape(x1 - x0, zt, wins), { depth: 10, bevelEnabled: false }), M.front, [1, 0, 0], [0, 0, 1], [0, -1, 0], [x0, yf, 0]));
    const cf2 = new THREE.Group(); cf2.position.set(...H.origin); cf2.scale.x = mx; G.efem.add(cf2);
    for (const x of H.lpm_x) for (const px of [x - fw.half_w - 41.5, x + fw.half_w + 41.5]) {
      if (Math.abs(px) > 645) continue;
      const b = new THREE.Mesh(new THREE.BoxGeometry(30, 30, 1356), M.prof); b.position.set(px, yf + 15, 30 + 678); cf2.add(b);
    }
  }
  // team models
  const place = (tpl, o) => { const c = tpl.clone(); const g = new THREE.Group(); g.add(c); g.position.set(o.x, o.y, o.z); g.rotation.z = (o.rot || 0) * D2R; G.parts.add(g); return g; };
  LAY.lpms.forEach(o => place(T.lpm, o));
  G.foupObjs = LAY.foups.map(o => place(T.foup, o));
  if (LAY.aligner.enabled !== false) place(T.aligner, LAY.aligner).traverse(o => { if (/^aligner_wafer/.test(o.name)) o.visible = false; });
  G.ffu = place(T.ffu, LAY.ffu);
  // world boxes of the housing parts (the wafer close-up hides what is above the wafer)
  scene.updateMatrixWorld(true); efemBoxes = [];
  for (const root of [G.efem, G.panels]) root.traverse(o => { if (o.isMesh) { o.geometry.computeBoundingBox(); efemBoxes.push({ o, b: o.geometry.boundingBox.clone().applyMatrix4(o.matrixWorld) }); } });
  buildLabels(); buildEnvelope(); buildDims();
  applyToggles();
}

function buildEnvelope() {
  clear(G.env);
  const r = LAY.robot, [bx, by] = r.base, z = r.z_range[0];
  const circ = (rad, mat, zz) => {
    const pts = []; for (let i = 0; i <= 128; i++) { const a = i / 128 * Math.PI * 2; pts.push(new THREE.Vector3(bx + rad * Math.cos(a), by + rad * Math.sin(a), zz)); }
    const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), mat); l.computeLineDistances(); return l;
  };
  G.env.add(circ(r.L1 + r.L2 + r.H, M.env, z), circ(r.swing_r, M.env2, z));
  const disc = new THREE.Mesh(new THREE.RingGeometry(0, r.L1 + r.L2 + r.H, 96), new THREE.MeshBasicMaterial({ color: 0x1d4ed8, transparent: true, opacity: 0.06, depthWrite: false, side: THREE.DoubleSide }));
  disc.position.set(bx, by, z); G.env.add(disc);
}

// =====================================================================================  labels
const labelObjs = {};
function mkLabel(key, text, pos) {
  const d = document.createElement('div'); d.className = 'lbl'; d.innerHTML = text;
  const o = new CSS2DObject(d); o.position.set(...pos); o.userData.prio = 3; G.labels.add(o); labelObjs[key] = o; return o;
}
function buildLabels() {
  clear(G.labels); for (const k in labelObjs) delete labelObjs[k];
  LAY.lpms.forEach(l => mkLabel(l.id, l.id, [l.x, l.y - 300, 1420]));
  if (LAY.aligner.enabled !== false) { const a = LAY.aligner.wafer; mkLabel('ALIGNER', 'ALIGNER', [a[0], a[1], a[2] + 180]); }
  const r = LAY.robot.base; mkLabel('ATM', 'ATM ROBOT', [r[0], r[1], LAY.robot.z_range[1] + 220]);
  mkLabel('FFU', 'FFU 1175×650', [0, LAY.frame.y, LAY.frame.z + LAY.frame.H + 60]);
  const C = LAY.cluster;
  mkLabel('LL1', '로드락 A', [C.LL1[0], C.LL1[1], 1450]); mkLabel('LL2', '로드락 B', [C.LL2[0], C.LL2[1], 1450]);
  mkLabel('ISSG1', 'ISSG 1', [C.ISSG1[0], C.ISSG1[1], 1700]); mkLabel('ISSG2', 'ISSG 2', [C.ISSG2[0], C.ISSG2[1], 1700]);
  mkLabel('ISSG3', 'ISSG 3', [C.ISSG3[0], C.ISSG3[1], 1700]); mkLabel('COOL', '냉각 챔버', [C.COOL[0], C.COOL[1], 1500]);
  mkLabel('VTM', '진공 로봇', [0, 0, 1350]);
}

// =====================================================================================  toggles & views
const VIS = { panels: 'trans', ffu: 'show', cover: 'trans', lids: 'hide' };
const transCache = new Map();
function transOf(m) {
  if (Array.isArray(m)) return m.map(transOf);
  let t = transCache.get(m);
  if (!t) { t = m.clone(); t.transparent = true; t.opacity = Math.min(m.opacity ?? 1, 0.16); t.depthWrite = false; transCache.set(m, t); }
  return t;
}
function setMode(objs, mode) {
  for (const root of objs) {
    if (!root) continue;
    root.visible = mode !== 'hide';
    root.traverse(o => {
      if (!o.isMesh) return;
      if (!o.userData.m0) o.userData.m0 = o.material;
      if (o.userData.keep) return;
      o.material = mode === 'trans' ? transOf(o.userData.m0) : o.userData.m0;
    });
  }
}
const COVER_RE = /^F_COVER/, LID_RE = /^(06_VTM_LID|06_VTM_VIEWPORT|A_LL1_LID|A_LL2_LID|A_LL1_VIEWPORT|A_LL2_VIEWPORT|LAMPHEAD_|QWIN_|D_COOL_LID)/;
const coverNodes = () => Object.entries(clusterNodes).filter(([k]) => COVER_RE.test(k)).flatMap(([, a]) => a);
const lidNodes = () => Object.entries(clusterNodes).filter(([k]) => LID_RE.test(k)).flatMap(([, a]) => a);
function applyToggles() {
  setMode([G.panels], VIS.panels);
  setMode([G.ffu], VIS.ffu);
  setMode(coverNodes(), VIS.cover);
  setMode(lidNodes(), VIS.lids);
  G.labels.visible = $('#tgLabels').checked;
  if (labelObjs.FFU) labelObjs.FFU.visible = VIS.ffu !== 'hide';
  G.dims.visible = $('#tgDims').checked;
  G.env.visible = $('#tgEnvelope').checked;
  $('#pip').classList.toggle('off', !$('#tgPip').checked);
  $$('.seg').forEach(sg => sg.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.m === VIS[sg.dataset.k])));
}
$$('.seg').forEach(sg => sg.querySelectorAll('button').forEach(b => b.onclick = () => { VIS[sg.dataset.k] = b.dataset.m; applyToggles(); }));
['#tgDims', '#tgLabels', '#tgEnvelope', '#tgPip', '#tgFlow'].forEach(s => $(s).addEventListener('change', applyToggles));
$('#vtHead').onclick = () => $('#vtPanel').classList.toggle('closed');

// =====================================================================================  dimensions (rebuilt with every layout)
function dimLine(a, b, off, text, changed, ext = true) {
  const A = new THREE.Vector3(...a), B = new THREE.Vector3(...b), O = new THREE.Vector3(...off);
  const A1 = A.clone().add(O), B1 = B.clone().add(O), mat = changed ? M.dimCh : M.dim;
  const pts = [A1, B1];
  if (ext && O.length() > 1) { const e = O.clone().setLength(O.length() + 40); pts.push(A, A.clone().add(e), B, B.clone().add(e)); }
  // ticks (architectural slash) at both ends
  const dir = B1.clone().sub(A1).normalize(), n = O.length() > 1 ? O.clone().normalize() : new THREE.Vector3(0, 0, 1);
  const tk = dir.clone().add(n).setLength(45);
  for (const P of [A1, B1]) pts.push(P.clone().sub(tk), P.clone().add(tk));
  const g = new THREE.BufferGeometry().setFromPoints(pts);
  const idx = [0, 1]; for (let i = 2; i < pts.length; i += 2) idx.push(i, i + 1); g.setIndex(idx);
  const l = new THREE.LineSegments(g, mat); l.renderOrder = 10; G.dims.add(l);
  const d = document.createElement('div'); d.className = 'lbl dim' + (changed ? ' ch' : ''); d.innerHTML = text;
  const o = new CSS2DObject(d); o.position.copy(A1).add(B1).multiplyScalar(0.5); o.userData.prio = 5; G.dims.add(o);
}
function buildDims() {
  clear(G.dims);
  const f = LAY.frame, r = LAY.robot, P = LAY.params, team = f.D_team;
  const W = f.W, Dd = f.D, X0 = f.x - W / 2, X1 = X0 + W, Y0 = f.y - Dd / 2, Y1 = Y0 + Dd, z0 = f.z, zt = f.z + f.H;
  dimLine([X0, Y0, zt], [X1, Y0, zt], [0, 0, 420], `EFEM 폭 <b>${W.toFixed(0)}</b>`);
  dimLine([X1, Y0, zt], [X1, Y1, zt], [0, 0, 420], `깊이 <b>${Dd.toFixed(0)}</b>${Dd !== team ? `<small>팀 ${team}</small>` : ''}`, Dd !== team);
  dimLine([X0, Y0, z0], [X0, Y0, zt], [-260, 0, 0], `프레임 높이 <b>${f.H.toFixed(0)}</b>`);
  // LPM pitch
  const lx = f.lpm_x, zs = 900 + 60, yl = Y0 - 640;
  if (lx.length > 1) dimLine([lx[0], yl, zs], [lx[1], yl, zs], [0, 0, 0], `LPM 간격 <b>${Math.abs(lx[1] - lx[0]).toFixed(0)}</b>`, P.lpm_layout === 'split', false);
  // robot: reach, Z stroke, pedestal
  const [bx, by, bz] = r.base, zr = r.z_range;
  const reach = r.L1 + r.L2 + r.H, ang = 205 * D2R;
  dimLine([bx, by, zr[0]], [bx + reach * Math.cos(ang), by + reach * Math.sin(ang), zr[0]], [0, 0, 0], `리치 R <b>${reach.toFixed(0)}</b>`, Math.abs(r.k - 1) > 1e-3, false);
  const xs = bx + 330;
  dimLine([xs, by, zr[0]], [xs, by, zr[1]], [0, 0, 0], `Z 스트로크 <b>${(zr[1] - zr[0]).toFixed(0)}</b><small>${zr[0].toFixed(0)}~${zr[1].toFixed(0)}</small>`, false, false);
  if (bz > 1) dimLine([bx - 240, by, 0], [bx - 240, by, bz], [0, 0, 0], `받침대 <b>${bz.toFixed(0)}</b>`, false, false);
  // transfer height to load lock
  const ll = LAY.cluster.LL1;
  dimLine([ll[0] + 300, Y1 + 40, 0], [ll[0] + 300, Y1 + 40, ll[2]], [0, 0, 0], `반송 높이 <b>${ll[2].toFixed(0)}</b>`, false, false);
}

const tween = { t: 1 };
function goView(v) {
  $$('.vbtn').forEach(b => b.classList.toggle('on', b.dataset.view === v));
  if (!LAY) return;
  const ffuMode = (v === 'efem' || v === 'top') ? 'hide' : 'show';
  if (VIS.ffu !== ffuMode && !(ffuMode === 'show' && VIS.ffu === 'trans')) { VIS.ffu = ffuMode; applyToggles(); }
  const yE = LAY.frame.y;
  const V = {
    iso: [[3600, -5600, 4300], [0, -700, 800]],
    efem: [[1250, yE - 1350, 3500], [-60, yE + 40, 950]],
    top: [[0, -760, 8200], [0, -750, 900]],
    front: [[250, yE - 4300, 1250], [0, yE, 1000]],
  }[v];
  tween.p0 = camera.position.clone(); tween.t0 = controls.target.clone();
  tween.p1 = new THREE.Vector3(...V[0]); tween.t1 = new THREE.Vector3(...V[1]); tween.t = 0;
}
$$('.vbtn').forEach(b => b.addEventListener('click', () => goView(b.dataset.view)));

// =====================================================================================  simulation objects
const wafer = new THREE.Mesh(new THREE.CylinderGeometry(150, 150, 1.6, 72), M.wafer);
wafer.rotation.x = Math.PI / 2; G.sim.add(wafer);
const notch = new THREE.Mesh(new THREE.BoxGeometry(6, 1.8, 6), new THREE.MeshBasicMaterial({ color: 0x222222 })); notch.position.set(0, 0, 146); wafer.add(notch);
// Vacuum robot = the team model (ISSG v24 fix4 23_VACUUM_ROBOT_DD_FROGLEG_300MM), split into links by
// tools/prepare_vtm.py (vtm.glb). Dual frog-leg: two upper arms on the hub, each carries two forearms (one per blade);
// blade A wrist slides along +Y, blade B along -Y. Arm angle alpha: 0 = home (as modelled), + reaches blade A out, - blade B.
const VTM = {
  g: new THREE.Group(), n: null, phiHome: 0,
  el: [393.5, 33.0],            // elbow bearings of the right upper arm at home (x, +-y)
  e: 43.5,                      // wrist bearings x offset (+-)
  b: Math.hypot(393.5 - 43.5, 201 - 33),   // forearm length (elbow bearing -> wrist bearing)
  yw0: 201.0, wafer: 304.5,     // wrist y at home, wrist -> wafer centre along the blade
};
VTM.a = Math.hypot(VTM.el[0], VTM.el[1]); VTM.d = Math.atan2(VTM.el[1], VTM.el[0]);
G.sim.add(VTM.g);
function setupVTM() {
  const src = T.vtm; if (!src) return;
  const n = {};
  for (const c of [...src.children]) {
    const key = c.name.split('__')[0];
    if (!n[key]) { n[key] = new THREE.Group(); n[key].name = 'VTM_' + key; VTM.g.add(n[key]); }
    const m = c.clone(); m.scale.setScalar(1000); n[key].add(m);
  }
  VTM.n = n; setVTM(-90, 0);
}
function vtmGeo() { }
function vtmPose(al) {                 // link positions in the robot frame (blade A on +Y) for arm angle al (rad)
  const { a, d, b, e } = VTM;
  const PA = [a * Math.cos(al + d), a * Math.sin(al + d)], PB = [a * Math.cos(al - d), a * Math.sin(al - d)];
  const yA = PA[1] + Math.sqrt(Math.max(0, b * b - (PA[0] - e) ** 2));
  const yB = PB[1] - Math.sqrt(Math.max(0, b * b - (PB[0] - e) ** 2));
  return { PA, PB, yA, yB };
}
function vtmPhiFor(blade, r) {         // arm angle that puts the wafer centre of this blade at radius r (bisection)
  const f = al => { const p = vtmPose(al); return blade === 'A' ? p.yA + VTM.wafer : -(p.yB - VTM.wafer); };
  let lo = blade === 'A' ? -0.9 : -1.55, hi = blade === 'A' ? 1.55 : 0.9;
  for (let k = 0; k < 60; k++) { const m = (lo + hi) / 2; const v = f(m); if ((v < r) === (blade === 'A')) lo = m; else hi = m; }
  return (lo + hi) / 2;
}
function setVTM(th, al) {
  // th = heading of blade A (deg, world); the team model has blade A on +Y, so the robot frame turns by th - 90
  const p = vtmPose(al), rot = (th - 90) * D2R, n = VTM.n;
  if (n) {
    VTM.g.rotation.z = rot;
    const ang = (o, q, tx, ty) => Math.atan2(ty - q[1], tx - q[0]) - Math.atan2(o[1], o[0]);
    if (n.uaR) n.uaR.rotation.z = al;
    if (n.uaL) n.uaL.rotation.z = -al;
    const E = VTM.el, yw0 = VTM.yw0, e = VTM.e;
    const home = { AR: [e - E[0], yw0 - E[1]], AL: [-e + E[0], yw0 - E[1]], BR: [e - E[0], -yw0 + E[1]], BL: [-e + E[0], -yw0 + E[1]] };
    const piv = { AR: p.PA, BR: p.PB, AL: [-p.PA[0], p.PA[1]], BL: [-p.PB[0], p.PB[1]] };
    const tgt = { AR: [e, p.yA], AL: [-e, p.yA], BR: [e, p.yB], BL: [-e, p.yB] };
    for (const k of ['AR', 'AL', 'BR', 'BL']) {
      const g = n['fa' + k]; if (!g) continue;
      g.position.set(piv[k][0], piv[k][1], 0); g.rotation.z = ang(home[k], piv[k], tgt[k][0], tgt[k][1]);
    }
    if (n.wA) n.wA.position.set(0, p.yA, 0);
    if (n.wB) n.wB.position.set(0, p.yB, 0);
  }
  const c = Math.cos(rot), s = Math.sin(rot), wA = p.yA + VTM.wafer, wB = p.yB - VTM.wafer;
  return { A: [-s * wA, c * wA, 1100], B: [-s * wB, c * wB, 1100] };
}
// chamber glow
const glow = {};
for (const k of ['ISSG1', 'ISSG2', 'ISSG3', 'COOL']) {
  const disc = new THREE.Mesh(new THREE.CircleGeometry(175, 64), new THREE.MeshBasicMaterial({ color: 0xff7a1a, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false }));
  const light = new THREE.PointLight(0xff8c2a, 0, 1400, 1.6);
  G.sim.add(disc, light); glow[k] = { disc, light };
}
function placeGlows() {
  for (const k in glow) { const p = LAY.cluster[k]; glow[k].disc.position.set(p[0], p[1], p[2] + 40); glow[k].light.position.set(p[0], p[1], p[2] + 160); }
}

// =====================================================================================  timeline
let TL = null;
const sim = { t: 0, playing: true, speed: 10, waferNo: 1 };
function interpFrames(frames, t) {
  let lo = 0, hi = frames.length - 1;
  if (t <= frames[0].t) return frames[0];
  if (t >= frames[hi].t) return frames[hi];
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (frames[m].t <= t) lo = m; else hi = m; }
  const a = frames[lo], b = frames[hi], f = (t - a.t) / Math.max(1e-6, b.t - a.t);
  const q = a.q.map((v, i) => { let d = b.q[i] - v; d = ((d + 540) % 360) - 180; return v + d * f; });
  return { q, z: a.z + (b.z - a.z) * f, carry: a.carry, label: a.label };
}
function stationAngle(k) { const p = LAY.cluster[k]; return [Math.atan2(p[1], p[0]) / D2R, Math.hypot(p[0], p[1])]; }

function buildTimeline() {
  const P = PROC, rec = P.recipes[$('#selRecipe').value];
  const chSel = +$('#selChamber').value;
  const ch = 'ISSG' + (chSel || ((sim.waferNo - 1) % 3) + 1);
  const fr = LAY.plan.frames.filter(f => f.q);
  const segs = LAY.plan.segments;
  const sLL1 = segs.find(s => s.station === 'LL1'), sLL2 = segs.find(s => s.station === 'LL2');
  const tA = sLL1 ? sLL1.t1 : fr[fr.length - 1].t;
  const phases = [], ev = [];    // ev: [t, holder]
  let t = 0;
  const ph = (id, dur, extra = {}) => { phases.push({ id, t0: t, t1: t + dur, ...extra }); t += dur; return phases[phases.length - 1]; };
  // A: EFEM in
  ph('A', tA, { atm: [0, tA] });
  ev.push([0, 'FOUP1']);
  let carry = false;
  for (const f of fr) { if (f.t > tA) break; if (f.carry !== carry) { ev.push([f.t, f.carry ? 'ATM' : (f.station || 'ALIGNER')]); carry = f.carry; } }
  ph('LL', P.t_ll_pump);
  // VTM keyframes
  // VTM keyframes [t, arm heading (blade A side), arm angle phi]. Dual blade: blade A carries the clean wafer in
  // (LL1 -> ISSG), blade B takes the hot oxidised wafer out (ISSG -> cooling chamber -> LL2), so the two never mix.
  vtmGeo(); const H0 = VTM.phiHome;
  const vk = [[0, -90, H0]];
  let vth = -90;
  const vmove = (st, act, blade) => {
    const [th0, r] = stationAngle(st), th = blade === 'B' ? th0 + 180 : th0, phi = vtmPhiFor(blade, r);
    const dth = Math.abs(((th - vth + 540) % 360) - 180);
    const t0 = t; const trot = dth / P.vtm.rot_deg_s + 0.2;
    vk.push([t0, vth, H0]); vk.push([t0 + trot, th, H0]);
    vk.push([t0 + trot + P.vtm.ext_s, th, phi]);
    ev.push([t0 + trot + P.vtm.ext_s, act === 'pick' ? 'VTM_' + blade : st]);
    vk.push([t0 + trot + P.vtm.ext_s + 0.4, th, phi]);
    vk.push([t0 + trot + 2 * P.vtm.ext_s + 0.4, th, H0]);
    vth = th; return trot + 2 * P.vtm.ext_s + 0.4;
  };
  let p1 = ph('1', 0); p1.t1 = t + vmove('LL1', 'pick', 'A'); t = p1.t1; p1.t1 = t + vmove(ch, 'place', 'A'); t = p1.t1;
  const Tp = P.T_proc;
  ph('2', P.t_pump, { temp: [ch, P.T_load, P.T_load] });
  ph('3', P.t_pre, { temp: [ch, P.T_load, P.T_pre] });
  ph('4', P.t_gas, { temp: [ch, P.T_pre, P.T_pre], gas: ['H2', 'O2'] });
  ph('5', (Tp - P.T_pre) / P.ramp_up + P.t_stab, { temp: [ch, P.T_pre, Tp], gas: ['H2', 'O2'] });
  ph('6', rec.oxid_s, { temp: [ch, Tp, Tp], gas: ['H2', 'O2'], ox: true });
  ph('7', (Tp - P.T_unload) / P.ramp_down, { temp: [ch, Tp, P.T_unload], gas: ['N2'] });
  let p8 = ph('8', P.t_match); p8.t1 = t + vmove(ch, 'pick', 'B'); t = p8.t1;
  let p9 = ph('9', 0); p9.t1 = t + vmove('COOL', 'place', 'B'); t = p9.t1;
  ph('10', P.t_cool, { temp: ['COOL', P.T_unload, P.T_cool_end], gas: ['N2'], cool: true });
  let p11 = ph('11', P.t_match); p11.t1 = t + vmove('COOL', 'pick', 'B'); t = p11.t1; p11.t1 = t + vmove('LL2', 'place', 'B'); t = p11.t1;
  const tv = t; vk.push([tv, vth, H0]); vk.push([tv + 1.2, -90, H0]);
  ph('12', P.t_ll_vent, { gas: ['N2'] });
  const tB0 = sLL2 ? sLL2.t0 : tA, tEnd = fr[fr.length - 1].t;
  const pB = ph('B', tEnd - tB0, { atm: [tB0, tEnd] });
  carry = false;
  for (const f of fr) { if (f.t < tB0) continue; if (f.carry !== carry) { ev.push([pB.t0 + f.t - tB0, f.carry ? 'ATM' : 'FOUP1']); carry = f.carry; } }
  TL = { phases, ev, vk, total: t, ch, rec, tA, tB0, frames: fr };
  // temperature curve for the chart
  TL.curve = []; for (let s = 0; s <= 300; s++) { const tt = s / 300 * t; TL.curve.push([tt, tempAt(tt).T]); }
  drawMarks(); drawSteps();
}
function tempAt(t) {
  const p = TL.phases.find(q => t >= q.t0 && t < q.t1) || TL.phases[TL.phases.length - 1];
  const P = PROC;
  if (p.temp) {
    const f = (t - p.t0) / Math.max(1e-6, p.t1 - p.t0);
    if (p.cool) return { T: P.T_cool_end + (p.temp[1] - P.T_cool_end) * Math.exp(-4.2 * f), where: p.temp[0], p };
    return { T: p.temp[1] + (p.temp[2] - p.temp[1]) * Math.min(1, f * (p.id === '5' ? (p.t1 - p.t0) / Math.max(1e-6, p.t1 - p.t0 - P.t_stab) : 1)), where: p.temp[0], p };
  }
  const idx = TL.phases.indexOf(p);
  const hotAfter = TL.phases.findIndex(q => q.id === '2');
  const coolEnd = TL.phases.findIndex(q => q.id === '10');
  if (idx > hotAfter && idx < coolEnd) return { T: P.T_unload, p };
  return { T: 25, p };
}
function holderAt(t) { let h = TL.ev[0][1]; for (const [tt, hh] of TL.ev) { if (tt <= t) h = hh; else break; } return h; }
function vtmAt(t) {
  const vk = TL.vk; if (t <= vk[0][0]) return [vk[0][1], vk[0][2]];
  for (let i = 1; i < vk.length; i++) if (t <= vk[i][0]) {
    const a = vk[i - 1], b = vk[i], f = (t - a[0]) / Math.max(1e-6, b[0] - a[0]), s = f * f * (3 - 2 * f);
    let d = b[1] - a[1]; d = ((d + 540) % 360) - 180; return [a[1] + d * s, a[2] + (b[2] - a[2]) * s];
  }
  const l = vk[vk.length - 1]; return [l[1], l[2]];
}
function stationPos(k) {
  if (k === 'FOUP1' || k === 'FOUP2') { const s = LAY.stations[k]; return [s.c[0], s.c[1], s.z]; }
  if (k === 'ALIGNER') return LAY.aligner.wafer;
  return LAY.cluster[k];
}
const SHORT = { A: 'EFEM 투입', LL: 'LL 배기', B: 'EFEM 회수' };
function drawMarks() {
  const box = $('#tlMarks'); box.innerHTML = '';
  for (const p of TL.phases) {
    const d = document.createElement('div'); d.style.width = ((p.t1 - p.t0) / TL.total * 100) + '%';
    const s = PROC.steps.find(x => x.id === p.id); const wpx = box.clientWidth * (p.t1 - p.t0) / TL.total; const txt = SHORT[p.id] || (s ? s.txt.slice(0, 1) : p.id); d.textContent = wpx >= txt.length * 11 + 4 ? txt : (wpx >= 12 ? (s ? s.txt.slice(0, 1) : '') : '');
    d.title = s ? s.txt : p.id; d.style.background = p.ox ? 'rgba(234,88,12,.18)' : p.cool ? 'rgba(2,132,199,.14)' : '';
    box.appendChild(d);
  }
}
function drawSteps() {
  const box = $('#stepList'); box.innerHTML = '';
  for (const s of PROC.steps) {
    const p = TL.phases.find(q => q.id === s.id); const d = document.createElement('div'); d.dataset.id = s.id;
    d.innerHTML = `<i>${s.who}</i><span>${s.txt}</span><em>${p ? (p.t1 - p.t0).toFixed(0) + ' s' : ''}</em>`; box.appendChild(d);
  }
  $('#procNote').textContent = PROC._note + ` · 현재: ${TL.rec.name}, 챔버 ${TL.ch.replace('ISSG', 'ISSG ')}, 1장 전체 ${TL.total.toFixed(0)} s (장비 병렬 운전 없이 1장 기준).`;
}

function updateSim(dt) {
  if (!TL) return;
  if (sim.playing) {
    sim.t += dt * sim.speed;
    if (sim.t > TL.total + 1.5) { sim.t = 0; sim.waferNo++; buildTimeline(); }
  }
  const t = Math.min(sim.t, TL.total);
  const ph = TL.phases.find(p => t >= p.t0 && t < p.t1) || TL.phases[TL.phases.length - 1];
  // ATM
  let a;
  if (ph.atm) a = interpFrames(TL.frames, ph.atm[0] + (t - ph.t0));
  else if (t < TL.tA) a = interpFrames(TL.frames, t);
  else a = interpFrames(TL.frames, ph.id === 'B' ? TL.tB0 : (t >= TL.phases.find(p => p.id === 'B').t0 ? TL.tB0 : TL.tA));
  // which hand works: lower hand (537) brings the new wafer in, upper hand (559) takes the oxidised wafer out
  const twin = !!LAY.robot.twin, pB = TL.phases.find(p => p.id === 'B');
  let up = 0;                                  // 0 = lower hand works, 1 = upper hand works
  if (twin && t >= pB.t0) up = Math.min(1, (t - pB.t0) / 0.8);
  const fold = q => q[1] + 180 + 14, lerpA = (x, y, f) => { let d = ((y - x + 540) % 360) - 180; return x + d * f; };
  const hands = { '537': lerpA(a.q[2], fold(a.q), up), '559': twin ? lerpA(fold(a.q), a.q[2], up) : a.q[2] };
  const dzUp = (LAY.robot.wafer_z_top['559'] - LAY.robot.wafer_z_top['537']) * up;
  setRobot(a.q, a.z - dzUp, hands);
  sim.hand = !twin ? '싱글 핸드' : up > 0.5 ? '상부 핸드' : '하부 핸드';
  // VTM
  const [vth, vr] = vtmAt(t); const vc = setVTM(vth, vr);
  // wafer
  const h = holderAt(t);
  let pos, spin = 0;
  if (h === 'ATM') { const k = robotFK(a.q); pos = [k.C[0], k.C[1], a.z + 1]; }
  else if (h === 'VTM_A' || h === 'VTM_B') { const v = vc[h.slice(4)]; pos = [v[0], v[1], 1100.5]; }
  else pos = stationPos(h);
  if (h === 'ALIGNER' && a.label && a.label.includes('정렬')) spin = t * 6;
  wafer.position.set(pos[0], pos[1], pos[2] + 1); wafer.rotation.set(Math.PI / 2, spin, 0);
  // temperature / glow
  const tp = tempAt(t);
  const hot = Math.max(0, (tp.T - 300) / 750);
  M.wafer.emissive.setRGB(1.0 * hot, 0.35 * hot * hot, 0.05 * hot); M.wafer.emissiveIntensity = 1.6 * hot;
  for (const k in glow) {
    const on = tp.where === k && (ph.temp) ? 1 : 0;
    const lv = k === 'COOL' ? 0 : on * Math.max(0, (tp.T - 350) / 700);
    glow[k].disc.material.opacity = lv * 0.85; glow[k].light.intensity = lv * 9e5;
  }
  if (ph.ox) M.wafer.color.setHex(TL.rec.oxid_s > 40 ? 0x9b8ac9 : 0xa2a5d2); else if (t < TL.phases.find(p => p.id === '6').t0) M.wafer.color.setHex(0x9aa9c8);
  // labels on chambers
  for (const k of ['ISSG1', 'ISSG2', 'ISSG3', 'COOL']) {
    const o = labelObjs[k]; if (!o) continue;
    const active = tp.where === k && ph.temp;
    const base = k === 'COOL' ? '냉각 챔버' : k.replace('ISSG', 'ISSG ');
    o.element.className = 'lbl' + (active ? (k === 'COOL' ? ' cool' : ' hot') : '');
    o.element.innerHTML = base + (active ? `<small>${tp.T.toFixed(0)} ℃</small>` : (k === TL.ch ? '<small>배정</small>' : ''));
  }
  // HUD
  const s = PROC.steps.find(x => x.id === ph.id);
  $('#simStep').textContent = s ? s.txt : ph.id; $('#simTime').textContent = `${t.toFixed(1)} / ${TL.total.toFixed(0)} s · 웨이퍼 #${sim.waferNo}`;
  $('#tlFill').style.width = (t / TL.total * 100) + '%';
  hmi(t, ph, tp, h);
  pipInfo(h, tp);
  updateFlow(dt, h, ph, tp);
}
const WHERE = { FOUP1: 'FOUP 1', ATM: 'ATM 로봇', ALIGNER: '얼라이너', LL1: '로드락 A', LL2: '로드락 B', VTM: '진공 로봇', VTM_A: '진공 로봇 · 블레이드 A', VTM_B: '진공 로봇 · 블레이드 B', ISSG1: 'ISSG 1', ISSG2: 'ISSG 2', ISSG3: 'ISSG 3', COOL: '냉각 챔버' };
let lastHmi = 0;
function hmi(t, ph, tp, h) {
  const now = performance.now(); if (now - lastHmi < 90) return; lastHmi = now;
  $('#hmiWafer').textContent = '#' + sim.waferNo; $('#hmiWhere').textContent = (WHERE[h] || h) + (h === 'ATM' ? ` (${sim.hand})` : '');
  $('#hmiTemp').textContent = tp.T.toFixed(0) + ' ℃';
  const pres = { A: '760', LL: '760→0.1', '1': '20', '2': '<1', '3': '<1', '4': '10', '5': '10', '6': '10', '7': '20', '8': '20', '9': '20', '10': '5', '11': '20', '12': '0.1→760', B: '760' }[ph.id] || '760';
  $('#hmiPres').textContent = pres + ' Torr';
  const g = PROC.gas, on = ph.gas || [];
  $('#gasBox').innerHTML = ['H2', 'O2', 'N2'].map(k => `<div class="${on.includes(k) ? 'on' : ''}">${k.replace('2', '₂')}<b>${on.includes(k) ? g[k].toFixed(1) : '0.0'} slm</b></div>`).join('');
  $$('#stepList div').forEach(d => {
    const p = TL.phases.find(q => q.id === d.dataset.id);
    d.className = !p ? '' : t >= p.t1 ? 'done' : (t >= p.t0 ? 'cur' : '');
  });
  // chart
  const c = $('#tempChart'), x = c.getContext('2d'), W = c.width, H = c.height;
  x.clearRect(0, 0, W, H); x.fillStyle = '#0b1f45'; x.fillRect(0, 0, W, H);
  const px = tt => 34 + (W - 44) * tt / TL.total, py = T => H - 18 - (H - 34) * T / 1100;
  x.strokeStyle = 'rgba(255,255,255,.12)'; x.fillStyle = 'rgba(255,255,255,.55)'; x.font = '10px sans-serif';
  for (const T of [0, 400, 800, 1050]) { x.beginPath(); x.moveTo(34, py(T)); x.lineTo(W - 10, py(T)); x.stroke(); x.fillText(T, 4, py(T) + 3); }
  for (const p of TL.phases) if (p.ox) { x.fillStyle = 'rgba(234,88,12,.25)'; x.fillRect(px(p.t0), 10, px(p.t1) - px(p.t0), H - 28); }
  x.strokeStyle = '#38bdf8'; x.lineWidth = 2; x.beginPath();
  TL.curve.forEach(([tt, T], i) => i ? x.lineTo(px(tt), py(T)) : x.moveTo(px(tt), py(T))); x.stroke();
  x.strokeStyle = '#fbbf24'; x.beginPath(); x.moveTo(px(t), 8); x.lineTo(px(t), H - 16); x.stroke();
  x.fillStyle = '#fff'; x.font = 'bold 11px sans-serif'; x.fillText('웨이퍼 온도 (℃)  ' + TL.rec.name, 40, 22);
}
$('#btnPlay').onclick = () => { sim.playing = !sim.playing; $('#btnPlay').textContent = sim.playing ? '❚❚' : '▶'; };
$('#btnRestart').onclick = () => { sim.t = 0; sim.waferNo = 1; buildTimeline(); };
$('#selSpeed').onchange = e => sim.speed = +e.target.value;
$('#selRecipe').onchange = () => { buildTimeline(); };
$('#selChamber').onchange = () => { buildTimeline(); };
$('#timeline').addEventListener('click', e => { const r = e.currentTarget.getBoundingClientRect(); sim.t = (e.clientX - r.left) / r.width * TL.total; });

// =====================================================================================  UI: params, checks, dims, logs
const LAYOUT_SVG = {
  left: [1, 1, 0], right: [0, 1, 1], split: [1, 0, 1],
};
function slotSvg(arr) {
  return `<svg width="64" height="22" viewBox="0 0 64 22"><rect x="1" y="1" width="62" height="20" rx="3" fill="none" stroke="currentColor" stroke-width="1.2"/>` +
    arr.map((v, i) => `<rect x="${5 + i * 19}" y="5" width="16" height="12" rx="2" fill="${v ? 'currentColor' : 'none'}" stroke="currentColor" stroke-dasharray="${v ? '' : '2 2'}"/>`).join('') + '</svg>';
}
const AUTO_SRC = { robot_x: l => l.robot.base[0], efem_depth: l => l.frame.D, lpm_pitch: l => Math.abs(l.frame.lpm_x[1] - l.frame.lpm_x[0]) };
function updateAutoHints() {
  if (!LAY) return;
  $$('.param.auto').forEach(el => { const f = AUTO_SRC[el.dataset.key]; if (f && el._hint) el._hint(f(LAY)); });
}
function buildParams() {
  const box0 = $('#paramList'), boxA = $('#advList'); box0.innerHTML = ''; boxA.innerHTML = '';
  const GROUPS = { robot: ['ATM 로봇', ''], lpm: ['LPM · 로드포트', ''], place: ['얼라이너 · 로봇 위치', '자동 = 간섭 없는 자리 탐색'], frame: ['EFEM 프레임', '자동 = 선회 반경으로 산출'], crit: ['판정 기준', '검증 합격선'] };
  const ADV = ['lpm_pitch', 'aligner_pos', 'robot_x', 'efem_depth', 'clear'];      // folded under "고급 설정"
  const last = new Map();
  for (const [k, d] of Object.entries(META.params)) {
    params[k] = d.default;
    const g = d.group || 'robot';
    const box = ADV.includes(k) ? boxA : box0;
    if (last.get(box) !== g) {
      last.set(box, g);
      if (GROUPS[g]) { const h = document.createElement('div'); h.className = 'pgroup' + (box.children.length ? '' : ' first'); h.innerHTML = `<b>${GROUPS[g][0]}</b><span>${GROUPS[g][1]}</span>`; box.appendChild(h); }
    }
    const el = document.createElement('div'); el.className = 'param';
    if (d.type === 'auto') {
      el.classList.add('auto');
      el.innerHTML = `<div class="ph"><span class="pl">${d.label}</span><span class="pv"><button class="autob on" title="자동 / 직접 입력">자동</button><input type="number" min="${d.min}" max="${d.max}" step="${d.step}"><em>${d.unit}</em></span></div><div class="help">${d.help} · 범위 ${d.min}~${d.max}</div>`;
      const ab = el.querySelector('.autob'), num = el.querySelector('input');
      const upd = () => { const au = params[k] === null || params[k] === undefined; ab.classList.toggle('on', au); num.classList.toggle('dim', au); if (!au) num.value = params[k]; };
      el._hint = v => { if (params[k] === null || params[k] === undefined) num.value = Math.round(v); };
      ab.onclick = () => { if (params[k] === null || params[k] === undefined) { params[k] = Math.max(d.min, Math.min(d.max, Math.round((+num.value || d.min) / d.step) * d.step)); } else params[k] = null; upd(); recalc(true); };
      num.onchange = () => { const v = Math.max(d.min, Math.min(d.max, +num.value)); params[k] = v; upd(); recalc(true); };
      num.onfocus = () => { if (params[k] === null || params[k] === undefined) { params[k] = Math.max(d.min, Math.min(d.max, +num.value || d.min)); upd(); } };
      el._set = v => { params[k] = v; upd(); };
      upd();
    } else if (d.type === 'bool') {
      el.innerHTML = `<div class="ph"><span class="pl">${d.label}</span></div><div class="switch"><button data-v="1">있음 (핸드 2)</button><button data-v="0">없음 (핸드 1)</button></div><div class="help">${d.help}</div>`;
      const bs = el.querySelectorAll('button');
      const upd = () => bs.forEach(b => b.classList.toggle('on', (b.dataset.v === '1') === !!params[k]));
      bs.forEach(b => b.onclick = () => { params[k] = b.dataset.v === '1'; upd(); recalc(true); }); upd();
    } else if (d.type === 'choice' && !LAYOUT_SVG[Object.keys(d.choices)[0]]) {
      el.innerHTML = `<div class="ph"><span class="pl">${d.label}</span></div><div class="segs">${Object.entries(d.choices).map(([v, t]) => `<button data-v="${v}">${t}</button>`).join('')}</div><div class="help">${d.help}</div>`;
      const bs = el.querySelectorAll('button');
      const upd = () => bs.forEach(b => b.classList.toggle('on', b.dataset.v === params[k]));
      bs.forEach(b => b.onclick = () => { params[k] = b.dataset.v; upd(); recalc(true); }); upd();
      el._set = v => { params[k] = v; upd(); };
    } else if (d.type === 'choice') {
      el.innerHTML = `<div class="ph"><span class="pl">${d.label}</span></div><div class="layouts">${Object.entries(d.choices).map(([v, t]) => `<button data-v="${v}">${slotSvg(LAYOUT_SVG[v])}${t}</button>`).join('')}</div><div class="help">${d.help}</div>`;
      const bs = el.querySelectorAll('button');
      const upd = () => bs.forEach(b => b.classList.toggle('on', b.dataset.v === params[k]));
      bs.forEach(b => b.onclick = () => { params[k] = b.dataset.v; upd(); recalc(true); }); upd();
    } else {
      el.innerHTML = `<div class="ph"><span class="pl">${d.label}</span><span class="pv"><input type="number" min="${d.min}" max="${d.max}" step="${d.step}" value="${d.default}"><em>${d.unit}</em></span></div>
        <input type="range" min="${d.min}" max="${d.max}" step="${d.step}" value="${d.default}"><div class="help">${d.help} · 범위 ${d.min}~${d.max}</div>`;
      const num = el.querySelector('input[type=number]'), rng = el.querySelector('input[type=range]');
      rng.oninput = () => { num.value = rng.value; params[k] = +rng.value; recalc(false); };
      rng.onchange = () => recalc(true);
      num.onchange = () => { const v = Math.max(d.min, Math.min(d.max, +num.value)); num.value = rng.value = v; params[k] = v; recalc(true); };
      el._set = v => { num.value = rng.value = v; params[k] = v; };
    }
    el.dataset.key = k; box.appendChild(el);
    const pl = el.querySelector('.pl'), hp = el.querySelector('.help');       // description on hover (keeps the panel short)
    if (pl && hp) { pl.title = hp.textContent; pl.classList.add('tip'); hp.style.display = 'none'; }
  }
}
let recalcTimer = null, reqNo = 0;
// ---- "recalculating" card over the 3D view: shows what runs and a bar based on how long it took last time
const busy = { t0: 0, est: 1, title: '', timer: null, raf: 0 };
const calcEst = { layout: 1500, rec: 6000 };
function busyShow(title, estMs) {
  busy.t0 = performance.now(); busy.est = estMs; busy.title = title;
  const fl = $('#cbFill'); fl.style.transition = 'none'; fl.style.width = '0%'; void fl.offsetWidth; fl.style.transition = '';
  clearTimeout(busy.timer);
  busy.timer = setTimeout(() => { $('#calcBusy').hidden = false; busyTick(); }, 150);   // quick answers never flash the card
}
function busyTick() {
  cancelAnimationFrame(busy.raf);
  if ($('#calcBusy').hidden) return;
  const el = performance.now() - busy.t0, f = Math.min(0.95, el / busy.est);
  $('#cbTitle').textContent = busy.title;
  const left = Math.max(0, (busy.est - el) / 1000);
  $('#cbSub').textContent = left > 0.4 ? `약 ${left < 10 ? left.toFixed(1) : left.toFixed(0)}초 남음 · 경과 ${(el / 1000).toFixed(1)}초` : `거의 끝났습니다 · 경과 ${(el / 1000).toFixed(1)}초`;
  $('#cbFill').style.width = (f * 100).toFixed(1) + '%';
  busy.raf = requestAnimationFrame(busyTick);
}
function busyHide() { clearTimeout(busy.timer); $('#cbFill').style.width = '100%'; setTimeout(() => { if (!busy.pending) $('#calcBusy').hidden = true; }, 180); }
function recalc(log) {
  clearTimeout(recalcTimer);
  recalcTimer = setTimeout(async () => {
    const my = ++reqNo, t = performance.now();
    busy.pending = true; busyShow('배치·동작 경로 다시 계산 중 (자세 300여 개 간섭 확인)', calcEst.layout);
    const lay = await api.post('/api/layout', { params, log, recommend: false });
    calcEst.layout = 0.5 * calcEst.layout + 0.5 * (performance.now() - t);
    if (my !== reqNo) return;
    busy.pending = false; busyHide();
    applyLayout(lay, log);
    if (log) askRecommend(lay, my);
  }, log ? 0 : 120);
}
function applyLayout(lay, withRec) {
  if (FEM.res && LAY && JSON.stringify(LAY.params) !== JSON.stringify(lay.params)) { FEM.res = null; clear(G.fem); $('#fmResult').innerHTML = '<div class="fem-hint">배치가 바뀌었습니다. 다시 해석해 주세요.</div>'; }
  LAY = lay; buildEfem(); placeGlows(); renderChecks(); renderDims(); updateAutoHints(); FLOW.rec = undefined; flowUpdate();
  if (STAGE === '3') { const t = $('.stg[data-st="3"] .tab.on'); if (t && t.dataset.tab === 'ai') aiLoad(); if (PL.data) $('#plShow').click(); }
  if (withRec && lay.recommend !== undefined) renderRec(lay.recommend);
  buildTimeline();
  if (withRec) loadLogs();
}
async function askRecommend(lay, my) {
  if (lay.checks.n_fail === 0) { renderRec(null); return; }
  const b = $('#recBox'); b.hidden = false; b.innerHTML = '<b>자동 추천</b><br>통과하는 설계를 찾는 중… (AI 모델이 있으면 AI 탐색 → 엔진 확인)';
  const t = performance.now();
  busy.pending = true; busyShow('자동 추천: 통과하는 설계 찾는 중', calcEst.rec);
  const r = await api.post('/api/recommend', { params: lay.params, fem: femIn() });
  calcEst.rec = 0.5 * calcEst.rec + 0.5 * (performance.now() - t);
  if (my === reqNo) { busy.pending = false; busyHide(); renderRec(r.recommend); FLOW.rec = r.recommend; flowUpdate(); }
}
function renderRec(rec) {
  const b = $('#recBox');
  if (!rec) { b.hidden = true; return; }
  const ai = rec.ai && rec.found;
  b.hidden = false; b.innerHTML = `<b>${ai ? 'AI 추천 <span class="tag ok">AI 탐색 + 엔진 확인</span>' : '자동 추천'}</b><br>${esc(rec.text)}` + (rec.reach ? `<br><button>추천값 적용</button>` : '');
  const btn = b.querySelector('button');
  if (btn) btn.onclick = () => {
    const set = ai ? rec.set : { reach: rec.reach };
    for (const [k, v] of Object.entries(set)) {
      if (k === 'profile') { const pb = $$('#fmProf button').find(x => x.dataset.v === v); if (pb) pb.click(); continue; }
      const el = $$('.param').find(e => e.dataset.key === k); if (el) el._set(v);
    }
    recalc(true);
  };
}
function renderChecks() {
  const c = LAY.checks, items = c.items;
  const ok = c.n_fail === 0;
  const fr = LAY.frame;
  $('#sumBox').className = 'summary' + (ok ? '' : ' ng');
  $('#sumBox').innerHTML = `<div class="big">${ok ? '검증 통과 · 간섭 0건' : `확인 필요 ${c.n_fail}건 · 간섭 ${c.interference}건`}</div>
    <div class="sm">리치·Z 범위·동작 경로 간섭을 ${LAY.plan.frames.length}개 자세로 자동 확인 (계산 ${LAY.elapsed_s}s, 배치 후보 ${LAY.search.candidates}개)</div>
    <div class="kpis"><div>EFEM<b>${fr.W.toFixed(0)}×${fr.D.toFixed(0)}</b></div><div>최소 여유<b>${c.min_clear.toFixed(0)} mm</b></div><div>ATM 1장 왕복<b>${LAY.plan.frames[LAY.plan.frames.length - 1].t.toFixed(1)} s</b></div></div>`;
  const groups = {};
  items.forEach(i => (groups[i.group] = groups[i.group] || []).push(i));
  $('#checkList').innerHTML = Object.entries(groups).map(([g, arr]) => `<div class="cgroup"><h4><span>${g}</span><span>${arr.filter(a => a.ok).length}/${arr.length}</span></h4>` +
    arr.map(i => `<div class="citem ${i.ok ? '' : 'ng'}"><div class="ic">${i.ok ? '✓' : '!'}</div><div><div class="nm">${i.name}</div><div class="cr">${i.crit}${i.note ? ' · ' + i.note : ''}</div></div><div class="vl">${i.value}</div></div>`).join('') + '</div>').join('');
}
function renderDims() {
  const f = LAY.frame, r = LAY.robot, a = LAY.aligner, P = LAY.params;
  const rows = (title, arr) => `<div class="dimgrp"><h4>${title}</h4>${arr.map(([k, v, ch]) => `<div><span>${k}</span><b class="${ch ? 'ch' : ''}">${v}</b></div>`).join('')}</div>`;
  $('#dimList').innerHTML =
    rows('EFEM 프레임 (자동 결정)', [['폭 × 깊이 × 높이', `${f.W.toFixed(0)} × ${f.D.toFixed(0)} × ${f.H.toFixed(0)} mm`, f.D !== f.D_team],
      ['팀 프레임 깊이 대비', `${(f.D - f.D_team) >= 0 ? '+' : ''}${(f.D - f.D_team).toFixed(0)} mm`, f.D !== f.D_team], ['프로파일', (typeof FEM !== 'undefined' ? FEM.prof.replace('x', ' × ') : '30 × 30') + ' 알루미늄'],
      ['LPM 개구부 중심 X', f.lpm_x.map(x => x.toFixed(1)).join(', ') + ' mm'], ['블랭크 커버 구간', `${f.bay[0].toFixed(0)} ~ ${f.bay[1].toFixed(0)} mm`],
      ['로드락 쪽 뒷면 개구부', `${(2 * f.rear_win.half_w).toFixed(0)} × ${(f.rear_win.z1 - f.rear_win.z0).toFixed(0)} mm ×2`]]) +
    rows('ATM 로봇', [['설치 위치 X, Y', `${r.base[0].toFixed(0)}, ${r.base[1].toFixed(0)} mm`], ['설치면 높이(받침대)', `${r.base[2].toFixed(0)} mm`],
      ['링크1 / 링크2 / 핸드', `${r.L1.toFixed(1)} / ${r.L2.toFixed(1)} / ${r.H.toFixed(1)} mm`, Math.abs(r.k - 1) > 1e-3], ['R9 대비 배율', `×${r.k.toFixed(3)}`],
      ['웨이퍼 높이 범위', `${r.z_range[0].toFixed(0)} ~ ${r.z_range[1].toFixed(0)} mm (FFL)`], ['선회 최소 반경', `${r.swing_r.toFixed(0)} mm`],
      ['리프트 하우징 길이 변화', `${r.dS >= 0 ? '+' : ''}${r.dS.toFixed(0)} mm`, r.dS !== 0], ['핸드', P.twin_chuck ? '트윈척 (2개)' : '싱글 (1개)']]) +
    rows('얼라이너·FOUP·로드락', [...(a.enabled === false ? [['얼라이너', '없음 (FOUP → 로드락 직행)']] : [['얼라이너 웨이퍼 중심', a.wafer.map(v => v.toFixed(0)).join(', ') + ' mm'], ['얼라이너 방향', `${a.rot.toFixed(1)}°`]]),
      ...LAY.foups.map(fp => [fp.id + ' 웨이퍼 중심 (도킹 후)', `${fp.x.toFixed(0)}, ${(fp.y_dock ?? fp.y).toFixed(0)} · 1~25번 ${LAY.stations[fp.id].z_all.map(v => v.toFixed(0)).join('~')}`]),
      ['로드락 A / B 웨이퍼', `±300, ${LAY.cluster.LL1[1].toFixed(0)}, z ${LAY.cluster.LL1[2]}`], ['FFU 위치', `z ${LAY.ffu.z.toFixed(0)} (바 ${(f.z + f.ffu_bar_z).toFixed(0)} 위)`]]) +
    `<div class="note">좌표: ISSG 클러스터 기준 (VTM 중심 0,0 · 바닥 z=0 · EFEM은 -Y 쪽). 주황색 값은 입력값 때문에 팀 기본 모델에서 바뀐 치수입니다.</div>`;
}
async function loadLogs() {
  const rows = await api.get('/api/logs');
  $('#logList').innerHTML = rows.slice(0, 30).map(r => `<div class="logrow"><b>${r.datetime}</b> · ${r.action} · v${r.version}<br>리치 ${r.reach_mm} · Z ${r.z_stroke_mm} · 트윈척 ${r.twin_chuck} · 받침대 ${r.pedestal_mm} · ${r.lpm_layout}<br>EFEM ${r.efem_WxDxH} · 불합격 ${r.checks_fail} · 간섭 ${r.interference} · ${r.elapsed_s}s ${r.output ? '· ' + r.output : ''}</div>`).join('') || '<div class="note">기록 없음</div>';
}
$$('.tab').forEach(b => b.onclick = () => {       // tab groups are per stage
  const st = b.closest('.stg') || document;
  st.querySelectorAll('.tab').forEach(x => x.classList.toggle('on', x === b));
  st.querySelectorAll('.pane').forEach(p => p.classList.toggle('on', p.id === 'pane-' + b.dataset.tab));
  if (b.dataset.tab === 'ai') aiLoad(); if (b.dataset.tab === 'time') tsLoad();
});
$('#btnFolder').onclick = async () => { const r = await api.get('/api/open_output'); if (r.path) $('#jobLog').textContent = '출력 폴더: ' + r.path; };
// ---- STEP export: modal with stage list, progress bar and time left.
// The server sends the stages with the time each took on this PC last time (output/step_timing.json);
// the bar moves on the browser clock, so it keeps moving even while Python is busy reading a big STEP.
const SJ = { job: null, j: null, raf: 0, run: false };
const fmtS = s => s >= 60 ? `${Math.floor(s / 60)}분 ${String(Math.round(s % 60)).padStart(2, '0')}초` : `${Math.max(0, Math.round(s))}초`;
function stepProgress(j, now) {
  const st = j.stages || []; let done = 0, left = 0;
  st.forEach((x, i) => {
    if (x.skip) return;
    if (x.end) done += x.end - x.start;
    else if (x.start) { const el = now - x.start; done += el; left += Math.max(x.exp - el, Math.min(5, x.exp * 0.1)); }
    else left += x.exp;
  });
  return { f: j.done ? 1 : done / Math.max(1e-6, done + left), left: j.done ? 0 : left };
}
function stepDraw() {
  cancelAnimationFrame(SJ.raf);
  const j = SJ.j; if (!j) return;
  const now = Date.now() / 1000, p = stepProgress(j, now), pct = Math.round(p.f * 100);
  $('#smPct').textContent = pct + '%'; $('#smFill').style.width = (p.f * 100).toFixed(1) + '%';
  $('#smEta').textContent = j.done ? (j.ok ? '완료' : '오류') : (p.left > 1 ? `약 ${fmtS(p.left)} 남음` : '거의 끝났습니다');
  $('#smTime').textContent = `경과 ${fmtS((j.done && j.elapsed ? j.elapsed : now - j.t0))}` + (j.done && j.ok ? ` · ${j.size_mb} MB` : '');
  $('#smStages').innerHTML = (j.stages || []).map((x, i) => {
    const cls = x.skip ? 'skip' : x.end ? 'done' : x.start ? (j.done && !j.ok ? 'err' : 'run') : '';
    const t = x.skip ? '건너뜀' : x.end ? fmtS(x.end - x.start) : x.start ? `${fmtS(now - x.start)} / 약 ${fmtS(x.exp)}` : `약 ${fmtS(x.exp)}`;
    return `<li class="${cls}"><span class="ic">${x.end && !x.skip ? '✓' : cls === 'err' ? '!' : ''}</span><span>${x.label}</span><em>${t}</em></li>`;
  }).join('');
  const btn = $('#btnStep');
  if (!j.done) { btn.textContent = `STEP 만드는 중… ${pct}% · ${p.left > 1 ? fmtS(p.left) + ' 남음' : '마무리'}`; btn.classList.add('prog'); btn.style.setProperty('--p', pct + '%'); }
  if (!j.done) SJ.raf = requestAnimationFrame(stepDraw);
}
// parts to save (engine/step_builder.PART_GROUPS)
const SP_PARTS = [['frame', '알루미늄 프로파일'], ['fastener', '브라켓·볼트'], ['panel', '패널·도어'], ['base', '캐스터·테이블'],
  ['acc', '부속품 (신호등 등)'], ['robot', 'ATM 로봇'], ['lpm', 'LPM'], ['foup', 'FOUP'], ['aligner', '얼라이너'], ['ffu', 'FFU']];
$('#spList').innerHTML = SP_PARTS.map(([k, n]) => `<label class="check"><input type="checkbox" data-sp="${k}" checked> ${n}</label>`).join('');
function spSet(v) {
  document.querySelectorAll('#spPreset button').forEach(b => b.classList.toggle('on', b.dataset.v === v));
  $('#spList').hidden = v !== 'custom';
  if (v !== 'custom') document.querySelectorAll('#spList input').forEach(c => { c.checked = v === 'all' || c.dataset.sp === 'frame'; });
}
document.querySelectorAll('#spPreset button').forEach(b => b.onclick = () => spSet(b.dataset.v));
function spParts() {
  const p = [...document.querySelectorAll('#spList input')].filter(c => c.checked).map(c => c.dataset.sp);
  return p.length === SP_PARTS.length ? null : p;
}
function stepModalOpen(open) { $('#stepModal').hidden = !open; }
$('#smHide').onclick = () => stepModalOpen(false);
$('#smClose').onclick = () => stepModalOpen(false);
$('#btnStep').onclick = async () => {
  const btn = $('#btnStep');
  if (SJ.run) { stepModalOpen(true); return; }          // while running the button reopens the progress window
  SJ.run = true; $('#dlLink').hidden = true; $('#jobLog').textContent = '';
  $('#smDl').hidden = true; $('#smClose').hidden = true; $('#smHide').hidden = false; $('#smTitle').textContent = 'STEP 파일 만드는 중';
  $('#smSub').textContent = '팀 STEP을 모아 EFEM 조립품을 만듭니다' + ($('#cbCluster').checked ? ' (ISSG 클러스터 포함)' : '');
  SJ.j = { t0: Date.now() / 1000, stages: [], done: false }; stepModalOpen(true); stepDraw();
  const parts = spParts();
  if (parts && !parts.length && !$('#cbCluster').checked) { SJ.run = false; stepModalOpen(false); $('#jobLog').textContent = '저장할 부품을 하나 이상 고르세요'; return; }
  if (parts) $('#smSub').textContent = '선택한 부품만 저장: ' + SP_PARTS.filter(([k]) => parts.includes(k)).map(([, n]) => n).join(' · ');
  let job;
  try { ({ job } = await api.post('/api/step', { params, cluster: $('#cbCluster').checked, parts })); } catch (e) { job = null; }
  if (!job) {
    SJ.run = false; SJ.j = { ...SJ.j, done: true, ok: false }; stepDraw(); btn.textContent = 'STEP 생성';
    $('#smTitle').textContent = 'STEP 파일 만들기 실패'; $('#smSub').textContent = 'Python 엔진에 연결하지 못했습니다. 프로그램 창(검은 창)이 켜져 있는지 확인해 주세요.';
    $('#smHide').hidden = true; $('#smClose').hidden = false; return;
  }
  const poll = async () => {
    const j = await api.get('/api/job/' + job);
    SJ.j = j; stepDraw();
    $('#jobLog').textContent = j.log.join('\n'); $('#jobLog').scrollTop = 1e9;
    if (!j.done) return setTimeout(poll, 700);
    SJ.run = false; btn.classList.remove('prog'); btn.textContent = 'STEP 생성';
    $('#smHide').hidden = true; $('#smClose').hidden = false;
    $('#smTitle').textContent = j.ok ? 'STEP 파일 완성' : 'STEP 파일 만들기 실패';
    if (j.ok) {
      const href = '/output/' + j.file, txt = `STEP 다운로드 (${j.size_mb} MB)`;
      const a = $('#dlLink'); a.hidden = false; a.href = href; a.textContent = txt;
      const d = $('#smDl'); d.hidden = false; d.href = href; d.textContent = txt; FLOW.step = true; flowUpdate();
      $('#smSub').textContent = j.file;
      loadLogs();
    } else $('#smSub').textContent = '오류가 났습니다. 아래 로그를 확인해 주세요.';
  };
  poll();
};


// =====================================================================================  frame analysis tab (teammate's EFEM_Frame_Auto engine)
const FEM = { res: null, ba: 'after', prof: '30x30' };
const REINF_NAMES = { robot_foot: '로봇 하부 레벨링 풋 추가', robot_grid: '로봇 바닥 보강재 추가', upgrade: '프로파일 단면 상향 (30×30 → 40×40)', post_4080: '모서리 기둥 40×80', front_top: '전면 상부 띠 브레이스 (LPM 창 위)', side_knee: '측면 코너 니브레이스 (도어 개구 바깥)', rear_brace: '후면 X 브레이스 (로드락 슬릿 위·아래)', ffu_ring: 'FFU 받침 링 (FFU 테두리 아래)' };
const REINF_OLD = { brace: '측면 대각 브레이스', ffu_grid: 'FFU 지지 가로재' };
$('#fmCands').innerHTML = Object.entries(REINF_NAMES).map(([k, t]) => `<label><input type="checkbox" data-c="${k}" checked> ${t}</label>`).join('');
function femIn() {          // stage ② structural inputs the AI model also uses
  const o = femOpts('analyze');
  return { ffu_kg: o.loads.ffu_kg, robot_kg: o.loads.robot_kg, robot_force: o.loads.robot_force, lpm_kg: o.loads.lpm_kg, profile: o.profile };
}
function femOpts(mode) {
  const n = id => +$(id).value;
  return { mode, profile: FEM.prof, self_weight: $('#fmSW').checked, source: 'config',
    loads: { ffu_kg: n('#fmFfu'), robot_kg: n('#fmRob'), robot_force: n('#fmForce'), lpm_kg: n('#fmLpm') },
    crit: { crit_ffu: n('#fmCF'), crit_robot: n('#fmCR'), crit_stress: n('#fmSA'), crit_f1: n('#fmCQ'), crit_clear: +params.clear || 5 },
    panels: { t_front: n('#fmTF'), t_side: n('#fmTS'), t_top: n('#fmTT') },
    candidates: $$('#fmCands input').filter(i => i.checked).map(i => i.dataset.c), goal: $('#fmGoal').value, max_iter: n('#fmIter') };
}
function stressCol(s, allow) {
  const f = Math.min(1, s / allow), c = new THREE.Color();
  const stops = [[0, [0.15, 0.39, 0.92]], [0.4, [0.09, 0.64, 0.29]], [0.7, [0.92, 0.70, 0.03]], [1, [0.86, 0.15, 0.15]]];
  for (let i = 1; i < stops.length; i++) if (f <= stops[i][0]) {
    const [f0, a] = stops[i - 1], [f1, b] = stops[i], t = (f - f0) / (f1 - f0);
    return c.setRGB(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t);
  }
  return c.setRGB(0.86, 0.15, 0.15);
}
function femDraw() {
  clear(G.fem);
  const R = FEM.res; if (!R || !$('#fmShow').checked) return;
  const m = R[FEM.ba], k = +$('#fmScale').value;
  const P = i => new THREE.Vector3(m.nodes[i][0] + m.u[i][0] * k, m.nodes[i][1] + m.u[i][1] * k, m.nodes[i][2] + m.u[i][2] * k);
  const geo = new THREE.CylinderGeometry(1, 1, 1, 8); geo.rotateX(Math.PI / 2);
  m.members.forEach(([i, j, tag], e) => {
    const a = P(i), b = P(j), L = a.distanceTo(b);
    const mesh = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: stressCol(m.stress[e], m.allow), depthTest: false, transparent: true, opacity: 0.95 }));
    mesh.position.copy(a).lerp(b, 0.5); const r = tag === 'base' ? 13 : 17; mesh.scale.set(r, r, L); mesh.lookAt(b); mesh.renderOrder = 20; G.fem.add(mesh);
  });
  for (const s of m.supports) {
    if ((m.feet || []).includes(s)) {          // levelling foot: pad + threaded stud (not a caster)
      const pad = new THREE.Mesh(new THREE.CylinderGeometry(38, 42, 14, 24), new THREE.MeshBasicMaterial({ color: 0x4b5563, depthTest: false }));
      pad.rotation.x = Math.PI / 2; pad.position.copy(P(s)); pad.position.z -= 72; pad.renderOrder = 21; G.fem.add(pad);
      const stud = new THREE.Mesh(new THREE.CylinderGeometry(9, 9, 60, 12), new THREE.MeshBasicMaterial({ color: 0xd946ef, depthTest: false }));
      stud.rotation.x = Math.PI / 2; stud.position.copy(P(s)); stud.position.z -= 35; stud.renderOrder = 21; G.fem.add(stud);
      continue;
    }
    const c = new THREE.Mesh(new THREE.ConeGeometry(30, 50, 12), new THREE.MeshBasicMaterial({ color: 0x0b1f45, depthTest: false }));
    c.rotation.x = -Math.PI / 2; c.position.copy(P(s)); c.position.z -= 30; c.renderOrder = 21; G.fem.add(c);
  }
  for (const [nd, col] of [[m.ffu_node, 0xdc2626], [m.robot_node, 0x7c3aed]]) {
    const s = new THREE.Mesh(new THREE.SphereGeometry(28, 16, 12), new THREE.MeshBasicMaterial({ color: col, depthTest: false }));
    s.position.copy(P(nd)); s.renderOrder = 22; G.fem.add(s);
  }
}
function femRender() {
  const R = FEM.res; if (!R) return;
  const h = R.history, last = h[h.length - 1], c = R.sz.crit;
  const kp = (lab, v, unit, ok, sub) => `<div class="${ok ? '' : 'ng'}">${lab}<b>${v} ${unit}</b>${sub}</div>`;
  $('#fmResult').innerHTML = `<button class="btn primary wide fv-open" id="fvOpen">▣ 해석 결과 창 열기 <small>변위·축력·모멘트·응력·모드</small></button><div class="fem-card"><h4>결과 · ${last.ok ? '기준 만족' : '기준 초과'} <small style="color:var(--mute);font-weight:600">(${R.elapsed_s}s · ${R.source === 'team' ? '팀원 산출 ' : ''}해석 프레임 ${R.sz.W.toFixed(0)}×${R.sz.D.toFixed(0)}×${R.sz.H.toFixed(0)} · ${last.applied.includes('upgrade') ? '40x40' : R.sz.profile})</small></h4>
    <div class="fem-kpis">${kp('FFU 장착부 변위', last.d_ffu.toFixed(3), 'mm', last.judge.ffu, ` 기준 ≤ ${c.crit_ffu}`)}${kp('로봇 장착부 변위', last.d_robot.toFixed(3), 'mm', last.judge.robot, ` 기준 ≤ ${c.crit_robot}`)}
    ${kp('최대 응력', last.smax.toFixed(1), 'MPa', last.judge.stress, ` 허용 ≤ ${c.crit_stress || 70}`)}${kp('1차 고유진동수', last.f && last.f.length ? last.f[0].toFixed(2) : '-', 'Hz', last.judge.freq !== false, c.crit_f1 ? ` 기준 ≥ ${c.crit_f1} · 팀 목표` : ' · 참고')}${kp('프레임 무게', last.frame_kg.toFixed(1), 'kg', true, ` · 패널 포함 ${last.total_kg.toFixed(0)} kg`)}</div>
    <table class="fem-hist"><tr><th>단계</th><th>보강</th><th>FFU mm</th><th>로봇 mm</th><th>MPa</th><th>Hz</th><th>kg</th><th></th></tr>
    ${h.map(x => `<tr><td>${x.step}</td><td>${x.name}</td><td>${x.d_ffu.toFixed(3)}</td><td>${x.d_robot.toFixed(3)}</td><td>${x.smax.toFixed(1)}</td><td>${x.f && x.f.length ? x.f[0].toFixed(2) : '-'}</td><td>${x.frame_kg.toFixed(1)}</td><td class="${x.ok ? 'ok' : 'ng'}">${x.ok ? '만족' : '초과'}</td></tr>`).join('')}</table>
    ${h.length > 1 && !last.ok ? '<div class="fem-hint">후보나 최대 반복 횟수를 늘려 보세요.</div>' : ''}
    ${last.applied.includes('robot_foot') ? '<div class="fem-hint">레벨링 풋은 완전 고정으로 계산해서 로봇 변위가 0으로 나옵니다. 실제 값은 NFX로 확인하세요.</div>' : ''}</div>`;
  $$('#fmBA button').forEach(b => { b.disabled = b.dataset.v === 'after' && R.history.length < 2; });
  $('#fmBA').closest('.fem-row').hidden = R.history.length < 2;
  $('#fvOpen').onclick = () => openFemView(FEM.res, FEM.ba, () => femRun('reinforce'));
  femDraw();
}
async function femRun(mode) {
  const btn = mode === 'reinforce' ? $('#fmReinf') : $('#fmRun'), t = btn.textContent; btn.disabled = true; btn.textContent = '계산 중…';
  busy.pending = true; busyShow(mode === 'reinforce' ? '자동 보강: 보강 후보를 하나씩 해석 중' : '프레임 구조해석 중', mode === 'reinforce' ? 1500 : 400);
  try {
    FEM.res = await api.post('/api/frame', { params, opts: femOpts(mode) }); FEM.ba = mode === 'reinforce' ? 'after' : 'before';
    $$('#fmBA button').forEach(b => b.classList.toggle('on', b.dataset.v === FEM.ba)); femRender(); loadLogs(); nxRender(); flowUpdate();
    openFemView(FEM.res, FEM.ba, () => femRun('reinforce'));
  } finally { busy.pending = false; busyHide(); btn.disabled = false; btn.textContent = t; }
}
$('#fmRun').onclick = () => femRun('analyze');
$('#fmReinf').onclick = () => femRun('reinforce');
$$('#fmProf button').forEach(b => b.onclick = () => { FEM.prof = b.dataset.v; $$('#fmProf button').forEach(x => x.classList.toggle('on', x === b)); });
$$('#fmBA button').forEach(b => b.onclick = () => { FEM.ba = b.dataset.v; $$('#fmBA button').forEach(x => x.classList.toggle('on', x === b)); femDraw(); });
$('#fmScale').oninput = () => { $('#fmScaleV').textContent = '×' + $('#fmScale').value; femDraw(); };
$('#fmShow').onchange = femDraw;

$('#fmSA').onchange = () => { $('#fmSAv').textContent = $('#fmSA').value; };
$$('[data-ex]').forEach(b => b.onclick = async () => {
  const t = b.textContent; b.disabled = true; b.textContent = '저장 중…';
  try {
    const r = await api.post('/api/frame/export', { params, kind: b.dataset.ex, opts: femOpts('reinforce') });
    $('#fmFiles').innerHTML = (r.files || []).map(f => `<a href="/output/${f}" download>⬇ ${f}</a>`).join('') + $('#fmFiles').innerHTML;
  } finally { b.disabled = false; b.textContent = t; }
});


// =====================================================================================  flow bar (1 layout -> 2 structure -> 3 STEP) + one-line warning
const FLOW = { rec: undefined, step: false };
function flowUpdate() {
  if (!LAY) return;
  const c = LAY.checks, fails = c.items.filter(i => !i.ok);
  const s1 = $('#fs1'); s1.textContent = fails.length ? `${fails.length}건 확인` : '통과'; s1.className = fails.length ? 'ng' : 'ok';
  const s2 = $('#fs2');
  if (typeof FEM !== 'undefined' && FEM.res) { const l = FEM.res.history[FEM.res.history.length - 1]; s2.textContent = l.ok ? '기준 만족' : '기준 초과'; s2.className = l.ok ? 'ok' : 'ng'; }
  else { s2.textContent = '미실행'; s2.className = ''; }
  const s3 = $('#fs3'); s3.textContent = FLOW.step ? '생성 완료' : '미생성'; s3.className = FLOW.step ? 'ok' : '';
  if (typeof STAGE !== 'undefined' && STAGE === '3') renderSummary();
  const w = $('#fWarn');
  if (!fails.length) {
    const femOk = typeof FEM !== 'undefined' && FEM.res;
    w.className = 'fwarn ok';
    w.innerHTML = `✓ 배치 검증 모두 통과 → 다음: ${femOk ? (FLOW.step ? '결과 확인 · 로그 기록 완료' : '③ STEP 출력') : '② 구조해석·자동 보강'}`;
    return;
  }
  const f = fails[0];
  let act;
  if (FLOW.rec === undefined) act = '조치 찾는 중…';
  else if (FLOW.rec && FLOW.rec.ai && FLOW.rec.found) act = `AI 추천안 적용 (${Object.keys(FLOW.rec.set).length}개 변수, 엔진 확인 통과)`;
  else if (FLOW.rec && FLOW.rec.reach) act = `로봇 리치 ${FLOW.rec.reach} mm 이상 (EFEM 깊이 ${FLOW.rec.D.toFixed(0)} mm)`;
  else act = '리치만으로는 해결 불가 → LPM 배치·로드포트 높이·받침대 높이·Z 스트로크 조정';
  w.className = 'fwarn ng';
  w.innerHTML = `⚠ [${f.group}] ${f.name} ${f.value}${fails.length > 1 ? ` 외 ${fails.length - 1}건` : ''} <b>→ 조치: ${act}</b>`;
  w.title = w.textContent;
}
let STAGE = '1';
function goStage(n) {
  STAGE = String(n);
  $$('.fstep').forEach(x => x.classList.toggle('on', x.dataset.go === STAGE));
  $$('.stg').forEach(s => s.classList.toggle('on', s.dataset.st === STAGE));
  $('.left').scrollTop = 0; $('.right').scrollTop = 0;
  if (STAGE === '2' && !NX.data) nxLoad();
  if (G.fem) G.fem.visible = STAGE === '2';
  if (STAGE === '3') { renderSummary(); loadLogs(); sweepPoll(); const t = $('.stg[data-st="3"] .tab.on'); if (t && t.dataset.tab === 'ai') aiLoad(); if (t && t.dataset.tab === 'time') tsLoad(); }
}
$$('.fstep, .nextb').forEach(b => b.onclick = () => goStage(b.dataset.go));

// ------------------------------------------------------------------ ③ part list (team BOM x current configuration)
const won = v => v === '' || v == null ? '' : Math.round(v).toLocaleString('ko-KR');
const esc = v => String(v ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const PL = { data: null, eq: '', q: '' };
function plRender() {
  const d = PL.data; if (!d) return;
  const eqs = d.summary.map(s => s['장비']);
  const rows = d.rows.filter(r => (!PL.eq || r['장비'] === PL.eq) && (!PL.q || (r['품명'] + r['도번 / 모델'] + r['메이커']).toLowerCase().includes(PL.q.toLowerCase())));
  let html = `<div class="fem-card"><h4>장비별 요약 <small>${esc(d.source)} · 지금 구성 대수 반영</small></h4><table class="xt"><tr><th>장비</th><th>대수</th><th>가공</th><th>구매</th><th>구매품 금액</th></tr>` +
    d.summary.map(x => `<tr><td>${esc(x['장비'])}</td><td>${x['대수']}</td><td>${x['가공 품목']}</td><td>${x['구매 품목']}</td><td>${won(x['구매품 금액 (원)'])}</td></tr>`).join('') +
    `<tr class="grp"><td>합계</td><td></td><td>${d.summary.reduce((a, x) => a + x['가공 품목'] * (x['대수'] ? 1 : 0), 0)}</td><td>${d.summary.reduce((a, x) => a + x['구매 품목'] * (x['대수'] ? 1 : 0), 0)}</td><td>${won(d.summary.reduce((a, x) => a + x['구매품 금액 (원)'], 0))}</td></tr></table><div class="note">${esc(d.note)}</div></div>`;
  html += `<div class="pl-filter"><select id="plEq"><option value="">전체 장비</option>${eqs.map(e => `<option ${e === PL.eq ? 'selected' : ''}>${esc(e)}</option>`).join('')}</select><input id="plQ" placeholder="품명·도번·메이커 검색" value="${esc(PL.q)}"></div>`;
  html += `<div class="pl-scroll"><table class="xt"><tr><th>품명 / 도번·모델</th><th>구분</th><th>총 수량</th><th>금액</th></tr>`;
  let last = '';
  for (const r of rows) {
    if (r['장비'] !== last) { html += `<tr class="grp"><td colspan="4">${esc(r['장비'])} × ${r['대수']}</td></tr>`; last = r['장비']; }
    html += `<tr><td>${esc(r['품명'])}<small>${esc(r['도번 / 모델'])}${r['메이커'] ? ' · ' + esc(r['메이커']) : ''}${r['재질'] && r['재질'] !== '-' ? ' · ' + esc(r['재질']) : ''}</small></td><td class="k">${r['구분']}</td><td>${r['총 수량']}</td><td>${won(r['금액 (원)'])}</td></tr>`;
  }
  html += `</table></div><div class="note">${rows.length}개 품목 표시</div>`;
  $('#plBox').innerHTML = html;
  $('#plEq').onchange = e => { PL.eq = e.target.value; plRender(); };
  $('#plQ').oninput = e => { PL.q = e.target.value; clearTimeout(PL.t); PL.t = setTimeout(() => { plRender(); const q = $('#plQ'); q.focus(); q.setSelectionRange(q.value.length, q.value.length); }, 250); };
}
function stageTab(name) { const b = $(`.stg[data-st="3"] .tab[data-tab="${name}"]`); if (b) b.click(); }
$('#plShow').onclick = async () => { $('#plShow').disabled = true; PL.data = await api.post('/api/partlist', { params }); $('#plShow').disabled = false; stageTab('parts'); plRender(); };
for (const [id, fmt] of [['#plXlsx', 'xlsx']]) $(id).onclick = async () => {
  const r = await api.post('/api/partlist', { params, fmt }); const f = r.files && r.files[0]; if (!f) return;
  const a = $('#plLink'); a.hidden = false; a.href = 'output/' + f; a.textContent = `${f} 다운로드`; loadLogs();
};

// ------------------------------------------------------------------ ③ dataset sweep (training data for the AI model)
let sweepTimer = null;
function sweepShow(s) {
  const pr = $('#dsProg'), go = $('#dsGo');
  if (s.running) {
    pr.hidden = false; go.disabled = true;
    const pct = s.n ? 100 * s.done / s.n : 0; $('#dsFill').style.width = pct.toFixed(1) + '%';
    const eta = s.eta_s != null ? ` · 남은 시간 약 ${s.eta_s >= 90 ? Math.round(s.eta_s / 60) + '분' : Math.round(s.eta_s) + '초'}` : '';
    $('#dsText').textContent = `${s.done} / ${s.n}건 계산 (통과 ${s.ok}건)${eta} · 화면은 계속 쓸 수 있습니다`;
  } else {
    go.disabled = false;
    if (s.summary) { pr.hidden = false; $('#dsFill').style.width = '100%'; $('#dsText').textContent = `완료: ${s.summary.n}건 (통과 ${s.summary.n_ok}건), ${Math.round(s.summary.elapsed_s)}초 · ${s.summary.file}`; }
    else if (s.error) { pr.hidden = false; $('#dsText').textContent = '오류: ' + s.error; }
    if (s.dataset_exists) { const a = $('#dsLink'); a.hidden = false; a.href = 'output/dataset.csv'; }
  }
  $('#dsStop').style.display = s.running ? '' : 'none';
}
async function sweepPoll() {
  clearTimeout(sweepTimer);
  const s = await api.get('/api/sweep/status'); sweepShow(s);
  if (s.running) sweepTimer = setTimeout(sweepPoll, 1000);
  else if (s.summary && STAGE === '3') tsLoad();
}
$('#dsGo').onclick = async () => { const n = +$('#dsN').value || 1000; sweepShow(await api.post('/api/sweep/start', { n })); sweepPoll(); };
$('#dsStop').onclick = async () => { await api.post('/api/sweep/stop', {}); };

// ------------------------------------------------------------------ ③ AI prediction vs engine (L3 model, L4 verification)
const AI = { busy: false };
const CLS_NAMES = { out_ok: '배치 통과', out_rf_ok: '보강 후 통과', out_rf_upgrade: '40×40 승급' };
async function aiLoad() {
  const box = $('#aiBox'); if (!box || AI.busy) return;
  const info = await api.get('/api/ai/info');
  if (!info.loaded) {
    box.innerHTML = `<div class="fem-card"><h4>AI 예측 <small>모델 없음</small></h4>
      <div class="note">학습된 모델 파일이 아직 없습니다.<br>① 왼쪽 'AI 학습 데이터셋'으로 dataset.csv를 만들고 ② 엘리스 GPU에서 ai/train_elice.ipynb를 실행한 뒤
      ③ 결과 efem_ai_model.json을 프로그램 폴더의 <b>models</b>에 넣고 다시 켜면 여기 예측값이 나옵니다.</div></div>`;
    return;
  }
  AI.busy = true;
  if (!$('#aiSize')) box.innerHTML = `<div id="aiSize" class="fem-card sz-card"></div><div id="aiJudge" class="fem-card"><div class="note">AI 예측과 엔진 계산 중…</div></div><div id="aiInfo"></div>`;
  sizeRender(SZ.job);
  if (!SZ.polled) { SZ.polled = true; sizePoll(); }
  const r = await api.post('/api/ai/predict', { params, fem: femIn() }); AI.busy = false; AI.last = { info, r };
  const I = info.info || {}, M = I.metrics || {}, P = r.pred, E = r.engine || {};
  const row = t => {
    const p = P[t.key], e = E[t.key];
    const er = (e === '' || e == null) ? null : p - e, rel = er != null && Math.abs(e) > 1e-9 ? 100 * er / Math.abs(e) : null;
    const mae = M[t.key] && M[t.key].mae;
    const cls = er == null ? '' : (mae != null && Math.abs(er) <= mae * 1.5 ? 'err-ok' : (mae != null && Math.abs(er) <= mae * 4 ? 'err-mid' : 'err-bad'));
    const dg = Math.abs(e || p) >= 100 ? 0 : Math.abs(e || p) >= 1 ? 2 : 4;
    return `<tr><td>${t.label}<small>${t.unit}${M[t.key] && M[t.key].r2 != null ? ` · 학습 R² ${M[t.key].r2.toFixed(3)}` : ''}</small></td><td>${p.toFixed(dg)}</td><td>${e == null || e === '' ? '-' : (+e).toFixed(dg)}</td><td class="${cls}">${er == null ? '-' : (er >= 0 ? '+' : '') + er.toFixed(dg)}${rel != null && Math.abs(e) > 1 ? `<small>${rel.toFixed(1)}%</small>` : ''}</td></tr>`;
  };
  // 규격을 정할 때 보는 핵심 항목만 먼저 보여 주고, 나머지는 접어 둠
  const KEY = ['out_min_clear_mm', 'out_efem_D_mm', 'out_rf_d_ffu_mm', 'out_rf_f1_hz', 'out_rf_frame_kg'];
  const keyT = KEY.map(k => info.targets.find(t => t.key === k)).filter(Boolean);
  const restT = info.targets.filter(t => !KEY.includes(t.key));
  const head = `<tr><th>항목</th><th>AI 예측</th><th>엔진</th><th>오차</th></tr>`;
  const grp = [['보강 전 · 지금 프레임 그대로', restT.filter(t => !t.key.startsWith('out_rf_'))],
               ['자동 보강 후 · ② 자동 보강 버튼과 같은 계산', restT.filter(t => t.key.startsWith('out_rf_'))]].filter(g => g[1].length);
  const restRows = grp.map(([g, l]) => `<tr class="grp"><td colspan="4">${g}${g.startsWith('자동') && E.out_rf_applied ? ` <small>엔진 보강안: ${esc(E.out_rf_applied.split('+').map(a => REINF_NAMES[a] || REINF_OLD[a] || a).join(', '))}</small>` : ''}</td></tr>` + l.map(row).join('')).join('');
  const okp = P.out_ok_prob, oke = E.out_ok;
  const speed = r.t_engine_s && r.t_ai_s ? (r.t_engine_s / Math.max(r.t_ai_s, 1e-5)) : null;
  const pass = (p, e) => `<b class="${p == null ? '' : p >= 0.9 ? 'ok' : p >= 0.5 ? 'mid' : 'ng'}">${p != null ? (p * 100).toFixed(0) + '%' : '-'}</b><small>엔진: ${e == null ? '-' : e ? '통과' : '불합격'}</small>`;
  $('#aiJudge').innerHTML = `<h4>지금 설계 판정 <small>AI 예측 vs 엔진 계산 · 지금 화면의 변수</small></h4>
    <div class="ai-kpi j3"><div>배치 통과 (AI)${pass(okp, oke)}</div>
    ${P.out_rf_ok_prob != null ? `<div>보강 후 구조 통과 (AI)${pass(P.out_rf_ok_prob, E.out_rf_ok)}</div>` : ''}
    <div>AI 속도<b>${speed ? '×' + Math.round(speed).toLocaleString() : '-'}</b><small>엔진보다 빠름</small></div></div>
    ${reinfBlock(P, E)}
    <details class="adv"><summary>상세 항목 전체 보기 <small>AI 예측 vs 엔진 ${info.targets.length}개 · 여유·깊이·보강 전/후 변위·응력·진동수·무게</small></summary>
      <table class="xt">${head}<tr class="grp"><td colspan="4">규격 정할 때 핵심 항목</td></tr>${keyT.map(row).join('')}${restRows}</table>
      <div class="note">오차 색: 초록 = 학습 MAE의 1.5배 이내, 주황 = 4배 이내, 빨강 = 그 이상. 엔진 ${r.t_engine_s != null ? r.t_engine_s.toFixed(3) + ' s' : '-'} · AI ${(r.t_ai_s * 1000).toFixed(2)} ms (1건)</div>
    </details>
    <button class="btn wide fv-open" id="avOpen" style="margin-top:8px">▣ AI 예측 크게 보기 <small>예측 vs 엔진 그래프 · 정확도</small></button>`;
  $('#aiInfo').innerHTML = `<details class="adv card fem-card"><summary>학습 정보 <small>${esc(I.source || '-')} · ${esc(I.date || '-')} · ${I.n_total ?? '-'}건 · ${esc(info.file)}</small></summary><div class="fixed">
      <div><span>학습 환경</span><b>${esc(I.source || '-')} · ${esc(I.device || '')}${I.source === 'Elice GPU' ? '<span class="tag ok">GPU</span>' : '<span class="tag">시험 학습</span>'}</b></div>
      <div><span>학습 날짜</span><b>${esc(I.date || '-')}</b></div>
      <div><span>데이터</span><b>${I.n_total ?? '-'}건 (학습 ${I.n_train ?? '-'} / 시험 ${I.n_test ?? '-'})</b></div>
      <div><span>모델</span><b>${esc(I.arch || '-')}</b></div>
      <div><span>판정 정확도</span><b>${I.cls_accuracy == null ? '-' : typeof I.cls_accuracy === 'number' ? (I.cls_accuracy * 100).toFixed(1) + '%' : Object.entries(I.cls_accuracy).map(([k, v]) => `${CLS_NAMES[k] || k} ${(v * 100).toFixed(1)}%`).join(' · ')}</b></div>
      ${I.optimization ? `<div><span>AI 최적 설계 탐색</span><b>${(+I.optimization.n_designs).toLocaleString()}개 ${I.optimization.seconds}s → 상위 ${I.optimization.top_n}개 중 엔진 통과 ${I.optimization.engine_confirmed ?? '-'}개</b></div>` : ''}
    </div><table class="xt" style="margin-top:6px"><tr><th>항목</th><th>R² (MLP)</th><th>MAE</th><th>R² (GBM)</th></tr>
    ${info.targets.map(t => { const m = M[t.key] || {}; return `<tr><td>${t.label}</td><td>${m.r2 != null ? m.r2.toFixed(3) : '-'}</td><td>${m.mae != null ? (+m.mae).toPrecision(3) : '-'}</td><td>${m.gbm_r2 != null ? m.gbm_r2.toFixed(3) : '-'}</td></tr>`; }).join('')}</table></details>`;
  $('#avOpen').onclick = () => openAiView(AI.last, CLS_NAMES);
  const go = $('#rfGo');
  if (go) go.onclick = async () => {          // AI 판단(40×40 승급) 반영 → 엔진 자동 보강 → 보강 전/후 3D 창
    if (P.out_rf_upgrade_prob != null && P.out_rf_upgrade_prob >= 0.5) {
      const up = $$('#fmCands input').find(i => i.dataset.c === 'upgrade'); if (up) up.checked = true;
    }
    const t = go.innerHTML; go.disabled = true; go.innerHTML = '보강안 계산 중… <small>보강 후보를 하나씩 해석</small>';
    try { await femRun('reinforce'); } finally { go.disabled = false; go.innerHTML = t; }
  };
}


// 보강 추천: AI = 보강이 필요한지·몇 개·효과(보강 전→후), 엔진 자동 보강 = 어떤 부재를 어떤 순서로
const reinfList = codes => (codes && codes.length) ? `<ol class="rf-list">${codes.map(a => `<li>${esc(REINF_NAMES[a] || REINF_OLD[a] || a)}</li>`).join('')}</ol>` : '<div class="note">추가할 보강 부재가 없습니다.</div>';
function reinfBlock(P, E) {
  if (P.out_rf_n == null && P.out_rf_upgrade_prob == null) return '';
  const C = femOpts('analyze').crit, num = v => v == null || v === '' ? null : +v;
  const n = Math.round(P.out_rf_n ?? 0), up = P.out_rf_upgrade_prob;
  const need = n > 0 || (num(E.out_rf_n) || 0) > 0;
  const ba = (lab, k0, k1, lim, ge, u, dg) => {
    const a = num(E[k0]) ?? P[k0], b = num(E[k1]) ?? P[k1]; if (a == null || b == null) return '';
    const okA = ge ? a >= lim : a <= lim, okB = ge ? b >= lim : b <= lim;
    return `<tr><td>${lab}<small>기준 ${ge ? '≥' : '≤'} ${lim} ${u}</small></td><td class="${okA ? 'ok' : 'ng'}">${(+a).toFixed(dg)}</td><td>→</td><td class="${okB ? 'ok' : 'ng'}">${(+b).toFixed(dg)}</td></tr>`;
  };
  const plan = E.out_rf_applied ? String(E.out_rf_applied).split('+').filter(Boolean) : [];
  return `<div class="rf-box"><h5>보강 추천 <small>AI가 필요 여부·개수·효과를 예측, 부재는 엔진 자동 보강으로 확인</small></h5>
    <div class="rf-sum"><span class="tag ${need ? '' : 'ok'}">${need ? `보강 필요 · 약 ${n}개` : '보강 없이 통과'}</span>${up != null ? `<span class="tag ${up >= 0.5 ? '' : 'ok'}">40×40 승급 ${up >= 0.5 ? '필요' : '불필요'} (${(up * 100).toFixed(0)}%)</span>` : ''}</div>
    ${plan.length ? `<div class="rf-plan"><b>추천 보강 순서</b>${reinfList(plan)}</div>` : ''}
    <table class="xt rf-ba"><tr><th>보강 효과</th><th>보강 전</th><th></th><th>보강 후</th></tr>
      ${ba('FFU 장착부 변위', 'out_fem_d_ffu_mm', 'out_rf_d_ffu_mm', C.crit_ffu, false, 'mm', 2)}
      ${ba('1차 고유진동수', 'out_fem_f1_hz', 'out_rf_f1_hz', C.crit_f1, true, 'Hz', 1)}
      ${ba('최대 응력', 'out_fem_smax_mpa', 'out_rf_smax_mpa', C.crit_stress, false, 'MPa', 1)}</table>
    <button class="btn primary wide rf-go" id="rfGo">🔧 AI로 최적의 보강안 찾기 <small>보강 완료 모습을 3D로 보기</small></button>
    <div class="note">AI 예측(보강 필요 · 40×40 승급)을 반영해 자동 보강 엔진이 부재를 넣고, 보강 전/후 3D 창이 열립니다. 메인 3D 화면에도 보강된 프레임이 표시됩니다.</div></div>`;
}

// ------------------------------------------------------------------ ③ AI 추천 EFEM 규격 (가로 × 깊이 × 높이)
const SZ = { job: null, timer: null, polled: false, pick: null };
const LPM_KR = { left: '왼쪽 2대', right: '오른쪽 2대', split: '양쪽 1대씩' }, ALN_KR = { auto: '자동', left: '왼쪽', right: '오른쪽' };
async function sizePoll() {
  clearTimeout(SZ.timer);
  SZ.job = await api.get('/api/ai/size/status'); sizeRender(SZ.job);
  if (SZ.job.running) SZ.timer = setTimeout(sizePoll, 1000);
}
async function sizeStart(mode) {
  const o = femOpts('analyze'); SZ.pick = null;
  SZ.job = await api.post('/api/ai/size/start', { mode, params, fem: femIn(), crit: o.crit }); sizeRender(SZ.job); sizePoll();
}
function sizeRender(j) {
  const el = $('#aiSize'); if (!el) return;
  const btns = run => `<div class="sz-btns"><button class="btn primary" id="szAi" ${run ? 'disabled' : ''}>AI로 최적 규격 찾기 <small>약 20~40초</small></button>
    <button class="btn" id="szCur" ${run ? 'disabled' : ''}>지금 설계로 계산 <small>몇 초</small></button></div>`;
  const R = j && j.result, now = LAY ? LAY.frame : null;
  let body;
  if (j && j.running) {
    body = `<div class="sz-run"><div class="sz-spin"></div><div><b>계산 중… ${j.t_s ?? 0} s</b>${(j.log || []).slice(-3).map(s => `<small>${esc(s)}</small>`).join('')}</div></div>`;
  } else if (j && j.error) {
    body = `<div class="note ng">계산 오류: ${esc(j.error)}</div>`;
  } else if (R && !R.ok) {
    body = `<div class="note ng">${esc(R.error || '추천 실패')}</div>`;
  } else if (R && R.ok) {
    const ps = R.profiles.filter(x => x.found && x.size && x.size.found);
    const prof = R.best || (ps[0] && ps[0].profile);
    const x = R.profiles.find(p => p.profile === prof) || ps[0];
    if (!x) body = `<div class="note ng">조건을 만족하는 규격을 찾지 못했습니다.</div>`;
    else {
      const s = x.size, d = x.design || {};
      const dl = (a, b) => now ? `<small class="${a - b > 0 ? 'up' : a - b < 0 ? 'dn' : ''}">지금 ${Math.round(b)} (${a - b > 0 ? '+' : ''}${Math.round(a - b)})</small>` : '';
      const kv = (a, b, c = '') => `<div><span>${a}</span><b class="${c}">${b}</b></div>`;
      body = `<div class="sz-big"><div><span>가로 W (mm)</span><b>${s.W}</b>${dl(s.W, now && now.W)}</div><i>×</i><div><span>깊이 D (mm)</span><b>${s.D}</b>${dl(s.D, now && now.D)}</div><i>×</i><div><span>높이 H (mm)</span><b>${s.H}</b>${dl(s.H, now && now.H)}</div></div>
        <div class="sz-sub"><span class="tag ${s.ok ? 'ok' : 'ng'}">${s.ok ? '배치·구조 기준 통과' : '기준 미달 · ' + esc(s.fail)}</span> 바닥부터 높이 ${s.H_floor} mm · ${x.profile.replace('x', '×')} 프레임 ${s.frame_kg} kg${s.rf_n ? ` · 보강 ${s.rf_n}개` : ' · 보강 없음'}</div>
        <div class="fixed sz-key">${kv('FFU 장착부 변위', `${s.d_ffu} mm`)}${kv('1차 고유진동수', `${s.f1} Hz`)}${kv('최대 응력', `${s.smax} MPa`)}</div>
        <details class="adv"><summary>왜 이 크기인가요? <small>크기 결정 이유 · 여유 근거 · 추천 설계 변수</small></summary><div class="fixed">
          ${kv('가로', `줄이면 걸리는 항목: ${esc(s.W_limit || '-')}`)}${kv('높이', `가장 높은 기준: ${esc(s.H_limit || '-')} (FFU 아래면 ${s.ffu_bottom} mm)`)}
          ${Object.entries(R.margin_why || {}).map(([k, w]) => kv(`여유 ${R.margin[k]} mm`, esc(w))).join('')}
          ${kv('리치 · Z 스트로크', `${d.reach} · ${d.z_stroke} mm`)}${kv('받침대 · 로드포트 높이', `${d.pedestal_h} · ${d.lp_height} mm`)}
          ${kv('트윈척 · LPM · 얼라이너', `${d.twin_chuck ? '있음' : '없음'} · ${LPM_KR[d.lpm_layout] || d.lpm_layout} · ${ALN_KR[d.aligner_pos] || d.aligner_pos}`)}
          ${R.mode === 'ai' ? kv('AI 탐색', `설계 ${(+R.n).toLocaleString()}개 ${R.t_ai_s}s → 조건 만족 ${(+R.n_ok).toLocaleString()}개 → 엔진 확인 ${x.n_check}개 중 통과 ${x.n_pass}개`) : kv('계산', '지금 화면 설계 그대로')}
        </div><div class="note">${esc(R.ref || '')}${R.csv ? `<br>결과 파일: output/${esc(R.csv)}` : ''}</div></details>`;
    }
  } else {
    body = `<div class="note">AI가 설계 20만 개를 평가해 통과할 설계를 고르고, 그 장비를 근거 있는 여유로 감싸는 <b>가장 작은 EFEM 크기</b>를 계산합니다.${now ? `<br>지금 프레임: ${Math.round(now.W)} × ${Math.round(now.D)} × ${Math.round(now.H)} mm` : ''}</div>`;
  }
  const meta = R && R.ok && !(j && j.running) ? `<small>${R.mode === 'ai' ? 'AI 추천' : '지금 설계 기준'}${R.date ? ' · ' + esc(R.date) : ''}</small>` : '<small>가로 × 깊이 × 높이</small>';
  el.innerHTML = `<h4>EFEM 최적 규격 ${meta}</h4>${body}${btns(j && j.running)}`;
  $('#szAi').onclick = () => sizeStart('ai'); $('#szCur').onclick = () => sizeStart('current');
}

// ------------------------------------------------------------------ ③ time saving vs manual work (L4)
async function tsLoad() {
  const d = await api.get('/api/timesave'), box = $('#tsBox'); if (!box) return;
  const fm = s => s == null ? '-' : s >= 60 ? (s / 60).toFixed(1) + '분' : s.toFixed(s < 1 ? 2 : 1) + '초';
  const mx = Math.max(...d.rows.map(r => r.manual_min * 60));
  box.innerHTML = `<div class="fem-card"><h4>수작업 대비 시간 단축 <small>프로그램 = run_log.csv 실측 평균</small></h4>
    <table class="xt"><tr><th>작업</th><th>수작업</th><th>프로그램</th><th>단축률</th></tr>
    ${d.rows.map(r => `<tr><td>${r.job}<small>${esc(r.what)}</small>${(r.steps || []).length ? `<details class="ts-steps"><summary>근거</summary>${r.steps.map(([t, m]) => `<div>${esc(t)}<b>${m}분</b></div>`).join('')}</details>` : ''}</td><td>${r.manual_min}분${r.assumed ? '<span class="tag">추정</span>' : '<span class="tag ok">실측</span>'}</td><td>${fm(r.prog_s)}<small>${r.n}회</small></td><td>${r.saving_pct != null ? r.saving_pct.toFixed(r.saving_pct > 99 ? 2 : 1) + '%' : '-'}</td></tr>`).join('')}
    </table>
    <div class="ai-kpi"><div>수작업 환산<b>${d.total.manual_h}시간</b></div><div>프로그램 실제<b>${d.total.prog_h}시간</b></div><div>절감<b>${d.total.saved_h}시간</b></div></div>
    <div class="ts-bars">${d.rows.filter(r => r.prog_s != null).map(r => `<div class="ts-bar"><span>${r.job} 수작업</span><i style="width:${100 * r.manual_min * 60 / mx}%"></i></div><div class="ts-bar"><span>프로그램</span><i class="p" style="width:${Math.max(0.6, 100 * r.prog_s / mx)}%"></i></div>`).join('')}</div>
    <div class="note">${esc(d.note)} 절감 = 실행 횟수 × (수작업 − 프로그램).</div></div>`;
}

function renderSummary() {
  if (!LAY) return;
  const P = LAY.params, c = LAY.checks, f = LAY.frame, ch = META.params;
  const v = k => { const d = ch[k], x = P[k]; if (d.type === 'bool') return x ? '있음' : '없음'; if (d.type === 'choice') return d.choices[x]; if (x == null) return '자동'; return `${x} ${d.unit}`; };
  const fem = FEM.res ? FEM.res.history[FEM.res.history.length - 1] : null;
  const row = (a, b, cls = '') => `<div><span>${a}</span><b class="${cls}">${b}</b></div>`;
  $('#sumAll').innerHTML = `<h4>설계 요약 <small>지금 화면의 값 · STEP에 그대로 들어갑니다</small></h4>
    <div class="sum-sec"><h5>① 배치·검증</h5>${['reach', 'z_stroke', 'twin_chuck', 'pedestal_h', 'lpm_layout', 'lp_height'].map(k => row(ch[k].label, v(k))).join('')}
      ${row('EFEM 크기', `${f.W.toFixed(0)} × ${f.D.toFixed(0)} × ${f.H.toFixed(0)} mm`)}${row('검증', c.n_fail ? `확인 필요 ${c.n_fail}건 · 간섭 ${c.interference}건` : '모두 통과 · 간섭 0건', c.n_fail ? 'ng' : 'ok')}</div>
    <div class="sum-sec"><h5>② 구조해석</h5>${fem ? row('결과', fem.ok ? '기준 만족' : '기준 초과', fem.ok ? 'ok' : 'ng') + row('FFU / 로봇 변위', `${fem.d_ffu.toFixed(3)} / ${fem.d_robot.toFixed(3)} mm`) + row('최대 응력 · 1차', `${fem.smax.toFixed(1)} MPa · ${fem.f && fem.f.length ? fem.f[0].toFixed(2) : '-'} Hz`) + row('보강', fem.applied.length ? fem.applied.map(a => REINF_NAMES[a] || REINF_OLD[a] || a).join(', ') : '없음') : row('결과', '미실행 (② 단계에서 실행)')}</div>
    <div class="sum-sec"><h5>③ STEP</h5>${row('STEP 파일', FLOW.step ? '생성 완료 (왼쪽에서 다운로드)' : '미생성', FLOW.step ? 'ok' : '')}</div>`;
}

// =====================================================================================  NFX cross-check
const NX = { stage: 'after', nfx: {}, data: null, metric: 'dmax' };
const NX_M = [['dmax', '최대 변위', 'mm', 3], ['d_ffu', 'FFU 장착부 변위', 'mm', 3], ['d_robot', '로봇 장착부 변위', 'mm', 3], ['smax', '최대 응력', 'MPa', 1], ['f1', '1차 고유진동수', 'Hz', 2]];
function nxProg() {
  if (!FEM.res) return null;
  const h = FEM.res.history, x = NX.stage === 'before' ? h[0] : h[h.length - 1];
  return { dmax: x.dmax, d_ffu: x.d_ffu, d_robot: x.d_robot, smax: x.smax, f1: x.f && x.f.length ? x.f[0] : null, ffu_node: x.ffu_node, robot_node: x.robot_node, applied: x.applied };
}
function nxRender() {
  const p = nxProg();
  $('#nxTab').innerHTML = `<tr><th>항목</th><th>프로그램<br><small>빔 FEM</small></th><th>NFX</th><th>오차</th></tr>` + NX_M.map(([k, lab, u, d]) => {
    const pv = p ? p[k] : null, nv = NX.nfx[k];
    const e = pv != null && nv !== undefined && nv !== '' && +nv ? (pv - nv) / nv * 100 : null;
    return `<tr><td>${lab} <small>${u}</small></td><td>${pv == null ? '-' : pv.toFixed(d)}</td><td><input type="number" step="any" data-k="${k}" value="${nv ?? ''}"></td><td class="${e == null ? '' : Math.abs(e) <= 10 ? 'ok' : 'ng'}">${e == null ? '' : (e >= 0 ? '+' : '') + e.toFixed(1) + '%'}</td></tr>`;
  }).join('') + (p ? `<tr class="nx-nodes"><td colspan="4">NFX에서 읽을 절점: FFU 장착부 <b>${p.ffu_node}</b> · 로봇 장착부 <b>${p.robot_node}</b> (내보낸 nodes.csv 번호)${p.applied.length ? ' · 보강: ' + p.applied.map(a => REINF_NAMES[a] || REINF_OLD[a] || a).join(', ') : ''}</td></tr>` : `<tr class="nx-nodes"><td colspan="4">먼저 위에서 구조해석 또는 자동 보강을 실행하세요.</td></tr>`);
  $$('#nxTab input').forEach(i => i.onchange = () => { NX.nfx[i.dataset.k] = i.value === '' ? '' : +i.value; nxRender(); });
  const o = femOpts('x'), L = o.loads;
  $('#nxBC').innerHTML = [['FFU', `${L.ffu_kg} kg, 상부 4모서리 (점당 ${(L.ffu_kg * 9.81 / 4).toFixed(1)} N)`], ['ATM 로봇', `${L.robot_kg} kg (-Z) + 동작 하중 ${L.robot_force} N (+X)`], ['LPM', `${L.lpm_kg} kg / 대`],
    ['자중', o.self_weight ? '프레임 바 + 패널 무게 포함' : '제외'], ['경계조건', '캐스터·레벨링 풋 절점 병진 3방향 구속 (회전 자유)'], ['재질·단면', `알루미늄 E 69,000 MPa, ${FEM.prof}`],
    ['응력 출력', 'NFX PBAR 응력 회복점 (±15, ±15) 입력 필요 (없으면 축응력만 나옴)']].map(([a, b]) => `<div><span>${a}</span><b>${b}</b></div>`).join('');
  nxStats();
}
function nxStats() {
  const D = NX.data; if (!D) return;
  const st = D.stats, m = st[NX.metric];
  const opts = NX_M.map(([k, lab]) => `<option value="${k}" ${k === NX.metric ? 'selected' : ''}>${lab}${st[k] ? ` (${st[k].n})` : ''}</option>`).join('');
  let svg = '<div class="fem-hint">저장된 대조 케이스가 없습니다. 케이스가 2개 이상 쌓이면 R²·MAE가 계산됩니다.</div>';
  if (m) {
    const pr = m.pairs, mx = Math.max(...pr.flat()) * 1.1 || 1, W = 300, H = 170, P = 30, sx = v => P + v / mx * (W - P - 8), sy = v => H - P + 8 - v / mx * (H - P);
    svg = `<svg class="nx-plot" viewBox="0 0 ${W} ${H + 8}"><line x1="${sx(0)}" y1="${sy(0)}" x2="${sx(mx)}" y2="${sy(mx)}" stroke="#94a3b8" stroke-dasharray="4 3"/>
      <line x1="${P}" y1="${sy(0)}" x2="${W - 8}" y2="${sy(0)}" stroke="#cbd5e1"/><line x1="${P}" y1="${sy(0)}" x2="${P}" y2="4" stroke="#cbd5e1"/>
      ${pr.map(([p, q]) => `<circle cx="${sx(q)}" cy="${sy(p)}" r="4" fill="#1d4ed8" fill-opacity=".75"/>`).join('')}
      <text x="${W - 8}" y="${H + 4}" text-anchor="end">NFX ${m.unit}</text><text x="${P + 4}" y="12">프로그램 ${m.unit}</text><text x="${sx(mx) - 4}" y="${sy(mx) + 14}" text-anchor="end" fill="#64748b">y = x</text></svg>
      <div class="nx-kpi"><div>케이스<b>${m.n}</b></div><div>R²<b>${m.r2 == null ? '-' : m.r2.toFixed(3)}</b></div><div>MAE<b>${m.mae.toPrecision(3)} ${m.unit}</b></div><div>평균 오차<b>${m.mape.toFixed(1)}%</b></div></div>`;
  }
  const all = NX_M.filter(([k]) => st[k]).map(([k, lab, u]) => { const x = st[k]; return `<tr><td>${lab}</td><td>${x.n}</td><td>${x.r2 == null ? '-' : x.r2.toFixed(3)}</td><td>${x.mae.toPrecision(3)} ${u}</td><td>${x.mape.toFixed(1)}%</td></tr>`; }).join('');
  const seeded = D.rows.some(r => String(r.case || '').startsWith('B1217_0727-'));
  const head = all ? `<div class="fem-hint" style="margin:4px 0"><b>NFX 대조 ${D.rows.length}건</b>${seeded ? ' · 팀 NFX 해석 (12/17)' : ''}</div>
    <table class="fem-hist nx-rows"><tr><th>항목</th><th>건수</th><th>R²</th><th>MAE</th><th>평균 오차</th></tr>${all}</table>` : '';
  $('#nxStats').innerHTML = head + `<div class="fem-row"><span>정확도</span><select id="nxMetric">${opts}</select></div>${svg}` +
    (D.rows.length ? `<table class="fem-hist nx-rows"><tr><th>케이스</th><th>단계</th><th>변위 오차</th><th>Hz 오차</th></tr>${D.rows.slice(0, 6).map(r => `<tr><td>${r.case || r.datetime.slice(5, 16)}</td><td>${r.stage}</td><td>${r.err_dmax_pct === '' ? '-' : r.err_dmax_pct + '%'}</td><td>${r.err_f1_pct === '' ? '-' : r.err_f1_pct + '%'}</td></tr>`).join('')}</table>` : '');
  $('#nxMetric').onchange = e => { NX.metric = e.target.value; nxStats(); };
  const R = D.reference;
  $('#nxRef').innerHTML = `<b>참고 · ${R.name}</b><br>NFX: 최대 변위 ${R.dmax} mm · 최대 응력 ${R.smax} MPa · 1차 ${R.f1} Hz. ${R.note}`;
}
// NFX batch pack: many cases for people to run in NFX, one result workbook back
async function nbPoll() {
  const s = await api.get('/api/nfx_batch/status'), pr = $('#nbProg');
  pr.hidden = false; pr.querySelector('i').style.width = (s.n ? 100 * s.done / s.n : 0) + '%';
  pr.querySelector('span').textContent = s.error ? '오류: ' + s.error : s.running ? `케이스 ${s.done} / ${s.n} 만드는 중 · ${s.elapsed_s}s` : `완료 ${s.n}건 · ${s.elapsed_s}s`;
  if (s.running) { setTimeout(nbPoll, 1000); return; }
  $('#nbGo').disabled = false;
  if (s.zip) { const a = $('#nbLink'); a.hidden = false; a.href = 'output/' + s.zip; a.textContent = `${s.zip} 다운로드 (폴더: output/${s.folder})`; loadLogs(); }
}
$('#nbGo').onclick = async () => { $('#nbGo').disabled = true; await api.post('/api/nfx_batch/start', { n: +$('#nbN').value || 50, groups: +$('#nbG').value || 5 }); nbPoll(); };
$('#nbFile').onchange = async e => {
  const f = e.target.files[0]; if (!f) return;
  const buf = new Uint8Array(await f.arrayBuffer()); let bin = '';
  for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
  $('#nbMsg').textContent = '불러오는 중…';
  const r = await api.post('/api/nfx_batch/import', { b64: btoa(bin) }); e.target.value = '';
  if (r.error) { $('#nbMsg').textContent = '불러오지 못했습니다: ' + r.error; return; }
  $('#nbMsg').innerHTML = `묶음 ${esc(r.import.batch)}: <b>${r.import.imported}건</b> 반영${r.import.empty ? ` · 빈 칸 ${r.import.empty}건은 건너뜀` : ''}. 아래 정확도 그래프와 output/nfx_compare.csv, 학습용 output/nfx_dataset.csv에 들어갔습니다.`;
  NX.data = r; nxStats(); loadLogs();
};
async function nxLoad() { NX.data = await api.get('/api/nfx_compare'); nxRender(); }
$$('#nxStage button').forEach(b => b.onclick = () => { NX.stage = b.dataset.v; $$('#nxStage button').forEach(x => x.classList.toggle('on', x === b)); nxRender(); });
$('#nxFile').onchange = async e => {
  const f = e.target.files[0]; if (!f) return;
  const text = await f.text(), p = nxProg() || {};
  const r = await api.post('/api/nfx_parse', { text, ffu_node: p.ffu_node, robot_node: p.robot_node });
  const got = Object.keys(r.values || {});
  Object.assign(NX.nfx, r.values || {}); if (!$('#nxCase').value) $('#nxCase').value = f.name.replace(/\.(csv|txt)$/i, '');
  nxRender(); e.target.value = '';
  $('#nxRef').insertAdjacentHTML('afterbegin', `<div class="nx-msg">${got.length ? `불러옴: ${got.map(k => NX_M.find(m => m[0] === k)[1]).join(', ')}` : 'CSV에서 값을 찾지 못했습니다. 결과 기입표(item,value) 또는 절점·변위 열이 있는 NFX 결과표인지 확인해 주세요.'}</div>`);
};
$('#nxSave').onclick = async () => {
  if (!FEM.res) { alertMsg('먼저 구조해석을 실행하세요.'); return; }
  if (!NX_M.some(([k]) => NX.nfx[k] !== undefined && NX.nfx[k] !== '')) { alertMsg('NFX 값을 하나 이상 입력하세요.'); return; }
  const b = $('#nxSave'); b.disabled = true;
  try {
    const opts = femOpts(FEM.res.history.length > 1 ? 'reinforce' : 'analyze');
    NX.data = await api.post('/api/nfx_compare', { params, opts, stage: NX.stage, nfx: NX.nfx, case: $('#nxCase').value, save: true });
    nxStats(); loadLogs();
    $('#nxRef').insertAdjacentHTML('afterbegin', '<div class="nx-msg ok">저장했습니다 → output/nfx_compare.csv</div>');
  } finally { b.disabled = false; }
};
function alertMsg(t) { $('#nxRef').insertAdjacentHTML('afterbegin', `<div class="nx-msg">${t}</div>`); }


// =====================================================================================  wafer close-up (top-right) + label de-clutter
const pipCam = new THREE.PerspectiveCamera(42, 340 / 250, 10, 20000); pipCam.up.set(0, 0, 1);
const pipEye = new THREE.Vector3(0, -1000, 2000), pipLook = new THREE.Vector3();
function pipInfo(h, tp) {
  const el = $('#pipInfo'); if (!el) return;
  el.textContent = (WHERE[h] || h) + (h === 'ATM' ? ` · ${sim.hand}` : '') + (tp.T > 30 ? ` · ${tp.T.toFixed(0)} ℃` : '');
}
function renderPip(dt) {
  const box = $('#pip'); if (!LAY || box.classList.contains('off')) return;
  const vr = vp.getBoundingClientRect(), br = box.getBoundingClientRect();
  const x = br.left - vr.left, w = br.width, h = br.height, y = vr.height - (br.top - vr.top) - h;
  if (w < 10 || y < 0) return;
  const wp = wafer.position;
  // look almost straight down so walls of the EFEM and chambers do not block the view
  const tgtEye = new THREE.Vector3(wp.x - 160, wp.y - 300, wp.z + 620);
  const k = Math.min(1, dt * 6);
  pipEye.lerp(tgtEye, pipEye.distanceTo(tgtEye) > 2500 ? 1 : k); pipLook.lerp(wp, pipLook.distanceTo(wp) > 2500 ? 1 : k);
  pipCam.position.copy(pipEye); pipCam.lookAt(pipLook); pipCam.aspect = w / h; pipCam.updateProjectionMatrix();
  // hide everything that sits above the wafer
  const hide = [G.panels, G.ffu, G.dims, G.env, ...(G.foupObjs || []), ...coverNodes(), ...lidNodes()].filter(Boolean);
  const was = hide.map(o => o.visible); hide.forEach(o => o.visible = false);
  const topBars = [];
  for (const { o, b } of [...clusterBoxes, ...efemBoxes]) if (o.visible && b.min.z > wp.z + 8 && b.min.x < wp.x + 260 && b.max.x > wp.x - 260 && b.min.y < wp.y + 260 && b.max.y > wp.y - 260) topBars.push(o);
  topBars.forEach(m => m.visible = false);
  const cc = renderer.getClearColor(new THREE.Color()), ca = renderer.getClearAlpha();
  renderer.setScissorTest(true); renderer.setViewport(x, y, w, h); renderer.setScissor(x, y, w, h);
  renderer.setClearColor(0xe9eef5, 1); renderer.clear();
  renderer.render(scene, pipCam);
  renderer.setScissorTest(false); renderer.setViewport(0, 0, vr.width, vr.height); renderer.setClearColor(cc, ca);
  hide.forEach((o, i) => o.visible = was[i]); topBars.forEach(m => m.visible = true);
}

// =====================================================================================  fluid flow in the wafer close-up
// Light particle streams (drawn only in the close-up, layer 1) for the medium around the wafer at each step:
// EFEM = FFU down-flow that spreads out over the wafer (direction as in our EFEM CFD), FOUP on the LPM = N2 purge
// (rear bottom nozzles in -> across the wafers -> front outlet), load lock = pump-down (to the bottom port) /
// N2 vent (from the top diffuser), ISSG = H2/O2 cross-flow over the rotating wafer + lamp radiation from above,
// N2 purge while ramping down, cooling chamber = N2 shower from above. Speeds are shown slowed down for the eye.
const FLOW_N = 900;
const flow = (() => {
  const head = new Float32Array(FLOW_N * 3), seg = new Float32Array(FLOW_N * 6), col = new Float32Array(FLOW_N * 3), col2 = new Float32Array(FLOW_N * 6);
  const gP = new THREE.BufferGeometry(); gP.setAttribute('position', new THREE.BufferAttribute(head, 3)); gP.setAttribute('color', new THREE.BufferAttribute(col, 3));
  const gL = new THREE.BufferGeometry(); gL.setAttribute('position', new THREE.BufferAttribute(seg, 3)); gL.setAttribute('color', new THREE.BufferAttribute(col2, 3));
  const pts = new THREE.Points(gP, new THREE.PointsMaterial({ size: 3.2, sizeAttenuation: false, vertexColors: true, transparent: true, opacity: 0.95, depthWrite: false }));
  const lines = new THREE.LineSegments(gL, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.75, depthWrite: false }));
  for (const o of [pts, lines]) { o.layers.set(1); o.frustumCulled = false; o.renderOrder = 5; scene.add(o); }
  const P = []; for (let i = 0; i < FLOW_N; i++) P.push({ x: 0, y: 0, z: -1e5, vx: 0, vy: 0, vz: 0, life: 0, kind: 0, on: false });
  return { pts, lines, head, seg, col, col2, gP, gL, P, mode: '', acc: 0 };
})();
pipCam.layers.enable(1);
const FCOL = { air: [0.55, 0.78, 1.0], n2: [0.35, 0.92, 0.78], h2: [1.0, 0.45, 0.62], o2: [0.36, 0.6, 1.0], lamp: [1.0, 0.68, 0.22], pump: [0.75, 0.72, 0.95] };
// mode for the current step: {legend, streams:[{share, kind, spawn(), vel(p,rel)}]}
function flowMode(h, ph, tp, wp) {
  const P = (x, y, z) => [x, y, z];
  const rnd = (a, b) => a + Math.random() * (b - a);
  const radial = (rx, ry, z, k) => { const r = Math.hypot(rx, ry) || 1; return [rx / r * k, ry / r * k]; };
  if (h === 'ATM' || h === 'ALIGNER') {
    const st = { kind: 'air', rate: 1, spawn: () => P(rnd(-480, 480), rnd(-480, 480), rnd(60, 520)), life: 4,
      vel: (rx, ry, rz) => {                   // FFU down-flow, stagnates on the wafer and spreads outward over its edge
        const r = Math.hypot(rx, ry); let vz = -330, vr = 0;
        if (r < 175 && rz < 90 && rz > -5) { const f = 1 - rz / 90; vz *= 0.25 + 0.75 * (1 - f); vr = 330 * f; }
        else if (r < 240 && rz < 30 && rz > -60) vr = 120;
        const [vx, vy] = radial(rx, ry, rz, vr); return [vx, vy, vz]; }, dead: (rx, ry, rz) => rz < -420 };
    return { legend: 'FFU 하강기류 (약 0.35 m/s) · 웨이퍼 위에서 바깥으로 퍼짐', streams: [st] };
  }
  if (h === 'FOUP1' || h === 'FOUP2') {
    const b = LAY.robot.base, s = stationPos(h); let ux = b[0] - s[0], uy = b[1] - s[1]; const n = Math.hypot(ux, uy) || 1; ux /= n; uy /= n;
    const wx = -uy, wy = ux;                    // u = towards the EFEM (door side), w = across
    const st = { kind: 'n2', rate: 0.75, life: 5,
      spawn: () => { const u = rnd(-175, -140), w = (Math.random() < 0.5 ? -1 : 1) * rnd(60, 130), z = rnd(-150, -110); return P(u * ux + w * wx, u * uy + w * wy, z); },
      vel: (rx, ry, rz) => { const u = rx * ux + ry * uy; let vu, vz;
        if (u < -120) { vu = 40; vz = 260; } else if (u < 150) { vu = 260; vz = rz > 40 ? -40 : 20; } else { vu = 90; vz = -260; }
        return [vu * ux, vu * uy, vz]; }, dead: (rx, ry, rz) => rz < -190 };
    return { legend: 'FOUP N₂ 퍼지 · 뒤쪽 바닥 노즐로 들어와 웨이퍼 사이를 지나 앞쪽 출구로', streams: [st] };
  }
  if (h === 'LL1' || h === 'LL2') {
    const f = Math.min(1, Math.max(0, (sim.t - ph.t0) / Math.max(1e-6, ph.t1 - ph.t0)));
    if (ph.id === 'LL') return { legend: `로드락 펌프다운 · 아래 배기구로 빠져나감 (${(760 * Math.pow(1 - f, 3) + 0.1).toFixed(1)} Torr)`, streams: [{ kind: 'pump', rate: 0.9 * Math.pow(1 - f, 0.7) + 0.03, life: 3,
      spawn: () => P(rnd(-230, 230), rnd(-230, 230), rnd(-110, 170)),
      vel: (rx, ry, rz) => { const dx = 0 - rx, dy = 0 - ry, dz = -240 - rz, d = Math.hypot(dx, dy, dz) || 1, v = 160 + 9e4 / (d + 60); return [dx / d * v, dy / d * v, dz / d * v]; },
      dead: (rx, ry, rz) => rz < -230 && Math.hypot(rx, ry) < 60 }] };
    if (ph.id === '12') return { legend: `로드락 N₂ 벤트 · 위 디퓨저에서 내려와 대기압으로 (${(0.1 + 760 * f * f).toFixed(0)} Torr)`, streams: [{ kind: 'n2', rate: 0.15 + 0.85 * f, life: 3,
      spawn: () => P(rnd(-170, 170), rnd(-170, 170), rnd(170, 200)),
      vel: (rx, ry, rz) => { const r = Math.hypot(rx, ry); let vz = -230, vr = 30; if (r < 170 && rz < 70 && rz > 0) { vr = 230 * (1 - rz / 70); vz *= rz / 70 + 0.15; } const [vx, vy] = radial(rx, ry, rz, vr); return [vx, vy, vz]; },
      dead: (rx, ry, rz) => rz < -150 || Math.hypot(rx, ry) > 280 }] };
    return { legend: ph.id === 'B' || ph.id === 'A' ? '로드락 대기압' : '로드락 진공 · 흐름 없음', streams: [] };
  }
  if (/^VTM/.test(h)) return { legend: '이송 챔버 진공 · 흐름 없음', streams: [] };
  if (/^ISSG/.test(h) || h === 'COOL') {
    const c = LAY.cluster[h]; let rx0 = c[0], ry0 = c[1]; const n = Math.hypot(rx0, ry0) || 1; rx0 /= n; ry0 /= n;
    const tx = -ry0, ty = rx0;                   // cross-flow direction (side injector -> opposite exhaust)
    const lampOn = h !== 'COOL' && tp.T > 320 && ph.temp;
    const lamp = { kind: 'lamp', rate: lampOn ? Math.min(1, (tp.T - 300) / 800) * 0.8 : 0, life: 0.6,
      spawn: () => { const a = Math.random() * 6.283, r = 160 * Math.sqrt(Math.random()); return P(r * Math.cos(a), r * Math.sin(a), rnd(200, 280)); },
      vel: () => [0, 0, -1400], dead: (rx, ry, rz) => rz < 2 };
    if (h === 'COOL') {
      const on = ph.cool;
      return { legend: on ? `냉각 챔버 N₂ 샤워 · 위에서 내려와 웨이퍼를 식힘 (${tp.T.toFixed(0)} ℃)` : '냉각 챔버', streams: on ? [{ kind: 'n2', rate: 0.9, life: 3,
        spawn: () => P(rnd(-170, 170), rnd(-170, 170), rnd(150, 190)),
        vel: (rx, ry, rz) => { const r = Math.hypot(rx, ry); let vz = -260, vr = 40; if (r < 170 && rz < 70 && rz > 0) { vr = 260 * (1 - rz / 70); vz *= rz / 70 + 0.15; } const [vx, vy] = radial(rx, ry, rz, vr); return [vx, vy, vz]; },
        dead: (rx, ry, rz) => rz < -120 || Math.hypot(rx, ry) > 290 }] : [] };
    }
    const gas = ph.gas || [];
    const cross = kinds => ({ kind: kinds, rate: 0.85, life: 3,
      spawn: () => { const u = rnd(-290, -250), w = rnd(-150, 150); return P(u * tx + w * rx0, u * ty + w * ry0, rnd(6, 55)); },
      vel: (rx, ry, rz) => { const u = rx * tx + ry * ty, w = rx * rx0 + ry * ry0; const sw = 0.35 * (Math.hypot(u, w) < 160 ? 1 : 0);   // wafer rotation adds a swirl
        const vu = 320 - sw * w, vw = sw * u; return [vu * tx + vw * rx0, vu * ty + vw * ry0, 0]; },
      dead: (rx, ry) => rx * tx + ry * ty > 290 });
    const streams = [];
    let legend = 'ISSG 챔버';
    if (gas.includes('H2')) { streams.push(cross('h2o2')); legend = `H₂·O₂ 가로 흐름 (측면 주입 → 반대편 배기)` + (lampOn ? ` · 램프 가열 ${tp.T.toFixed(0)} ℃` : ''); }
    else if (gas.includes('N2')) { streams.push(cross('n2')); legend = `N₂ 퍼지 · 냉각 하강 ${tp.T.toFixed(0)} ℃`; }
    else if (ph.id === '2') { streams.push({ kind: 'pump', rate: 0.6, life: 3, spawn: () => P(rnd(-220, 220), rnd(-220, 220), rnd(0, 120)),
      vel: (rx, ry, rz) => { const ex = 260 * tx, ey = 260 * ty, dx = ex - rx, dy = ey - ry, dz = 20 - rz, d = Math.hypot(dx, dy, dz) || 1, v = 200 + 6e4 / (d + 60); return [dx / d * v, dy / d * v, dz / d * v]; },
      dead: (rx, ry) => rx * tx + ry * ty > 250 }); legend = '챔버 펌프다운 · 배기구로'; }
    else if (lampOn) legend = `램프 예열 · ${tp.T.toFixed(0)} ℃`;
    if (lampOn) streams.push(lamp);
    return { legend, streams };
  }
  return { legend: '', streams: [] };
}
function updateFlow(dt, h, ph, tp) {
  const F = flow, wp = wafer.position;
  const on = $('#tgFlow') && $('#tgFlow').checked && !$('#pip').classList.contains('off');
  F.pts.visible = F.lines.visible = on;
  if (!on) return;
  const M = flowMode(h, ph, tp, wp);
  $('#pipFlow').textContent = M.legend; $('#pipFlow').style.display = M.legend ? '' : 'none';
  const key = h + ph.id;
  if (key !== F.mode) { F.mode = key; F.P.forEach(p => { p.on = false; }); }
  const streams = M.streams;
  // spawn: each stream keeps about rate * FLOW_N / n particles alive
  const tot = streams.reduce((a, s) => a + s.rate, 0) || 1;
  const alive = streams.map(() => 0); F.P.forEach(p => { if (p.on && p.s < streams.length) alive[p.s]++; });
  const free = F.P.filter(p => !p.on);
  streams.forEach((s, si) => {
    const want = Math.round(FLOW_N * 0.95 * s.rate / Math.max(1, tot) * Math.min(1, tot)), n = Math.min(free.length, Math.ceil((want - alive[si]) * Math.min(1, dt * 3)));
    for (let k = 0; k < n; k++) { const p = free.pop(); const q = s.spawn(); p.x = wp.x + q[0]; p.y = wp.y + q[1]; p.z = wp.z + q[2]; p.on = true; p.s = si; p.life = s.life * (0.7 + Math.random() * 0.6);
      p.kind = s.kind === 'h2o2' ? (Math.random() < 0.67 ? 'h2' : 'o2') : s.kind; }
  });
  const sp = 0.55;                                  // shown at about half speed so the eye can follow
  for (let i = 0; i < FLOW_N; i++) {
    const p = F.P[i]; const j = i * 3, j6 = i * 6;
    if (p.on) {
      const s = streams[p.s]; if (!s) { p.on = false; }
      else {
        const rx = p.x - wp.x, ry = p.y - wp.y, rz = p.z - wp.z;
        const v = s.vel(rx, ry, rz); p.vx = v[0]; p.vy = v[1]; p.vz = v[2];
        p.x += v[0] * dt * sp; p.y += v[1] * dt * sp; p.z += v[2] * dt * sp; p.life -= dt;
        if (p.life <= 0 || s.dead(p.x - wp.x, p.y - wp.y, p.z - wp.z)) p.on = false;
      }
    }
    if (!p.on) { F.head[j + 2] = -1e5; F.seg[j6 + 2] = F.seg[j6 + 5] = -1e5; continue; }
    F.head[j] = p.x; F.head[j + 1] = p.y; F.head[j + 2] = p.z;
    const tl = p.kind === 'lamp' ? 0.06 : 0.12;
    F.seg[j6] = p.x; F.seg[j6 + 1] = p.y; F.seg[j6 + 2] = p.z; F.seg[j6 + 3] = p.x - p.vx * tl; F.seg[j6 + 4] = p.y - p.vy * tl; F.seg[j6 + 5] = p.z - p.vz * tl;
    const c = FCOL[p.kind] || FCOL.air, fade = Math.min(1, p.life * 2);
    F.col[j] = c[0] * fade; F.col[j + 1] = c[1] * fade; F.col[j + 2] = c[2] * fade;
    F.col2[j6] = c[0]; F.col2[j6 + 1] = c[1]; F.col2[j6 + 2] = c[2]; F.col2[j6 + 3] = c[0] * 0.15; F.col2[j6 + 4] = c[1] * 0.15; F.col2[j6 + 5] = c[2] * 0.15;
  }
  F.gP.attributes.position.needsUpdate = F.gP.attributes.color.needsUpdate = true;
  F.gL.attributes.position.needsUpdate = F.gL.attributes.color.needsUpdate = true;
}
let lastDeclutter = 0;
function declutter(now) {
  if (now - lastDeclutter < 120) return; lastDeclutter = now;
  const obst = ['#pip', '#vtPanel', '.vt-left', '.watermark'].map(q => $(q)).filter(e => e && !e.classList.contains('off')).map(e => e.getBoundingClientRect());
  const items = [];
  for (const g of [G.dims, G.labels]) {
    if (!g.visible) continue;
    for (const o of g.children) {
      if (!o.isCSS2DObject) continue;
      const el = o.element; if (el.style.display === 'none') continue;
      const r = el.getBoundingClientRect(); if (!r.width) continue;
      const m = parseFloat(el.style.marginTop) || 0;
      items.push({ el, prio: (o.userData.prio || 1) + (/hot|cool/.test(el.className) ? 10 : 0), l: r.left, r: r.right, t: r.top - m, b: r.bottom - m, h: r.height });
    }
  }
  items.sort((a, b) => b.prio - a.prio);
  const placed = [];
  const hit = (l, r, t, b) => placed.some(p => l < p.r + 3 && r > p.l - 3 && t < p.b + 2 && b > p.t - 2) ||
    obst.some(o => l < o.right && r > o.left && t < o.bottom && b > o.top);
  for (const it of items) {
    let ok = false;
    for (const k of [0, -1, 1, -2, 2]) {
      const dy = k * (it.h + 3);
      if (!hit(it.l, it.r, it.t + dy, it.b + dy)) { it.el.style.marginTop = dy + 'px'; it.el.style.visibility = ''; placed.push({ l: it.l, r: it.r, t: it.t + dy, b: it.b + dy }); ok = true; break; }
    }
    if (!ok) { it.el.style.visibility = 'hidden'; it.el.style.marginTop = '0px'; }
  }
}

// =====================================================================================  boot
let last = performance.now();
function loop(now) {
  const dt = Math.min(0.1, (now - last) / 1000); last = now;
  if (tween.t < 1) {
    tween.t = Math.min(1, tween.t + dt * 1.6); const s = tween.t * tween.t * (3 - 2 * tween.t);
    camera.position.lerpVectors(tween.p0, tween.p1, s); controls.target.lerpVectors(tween.t0, tween.t1, s);
  }
  if (LAY && R.groups['210']) updateSim(dt);
  controls.update(); renderer.render(scene, camera); labelR.render(scene, camera);
  renderPip(dt); declutter(now);
  requestAnimationFrame(loop);
}
async function boot() {
  resize();
  try {
    META = await api.get('/api/params');
    $('#engineChip').classList.add('on'); $('#engineText').textContent = 'Python 엔진 연결됨'; $('#verChip').textContent = 'v' + META.version; document.title = 'TriFab EFEM Configurator v' + META.version;
  } catch (e) { $('#engineText').textContent = '엔진 없음 (app.py 실행)'; }
  PROC = await fetch('process.json').then(r => r.json());
  buildParams();
  const keys = ['issg', 'atm', 'lpm', 'foup', 'aligner', 'ffu', 'housing', 'vtm'];
  let n = 0;
  await Promise.all(keys.map(k => loadGLB(k).then(() => { n++; $('#loadText').textContent = `3D 모델 불러오는 중… ${n}/${keys.length}`; })));
  setupCluster(); setupRobot(); setupVTM();
  const lay = await api.post('/api/layout', { params, log: true, recommend: false });
  applyLayout(lay, true); askRecommend(lay, reqNo);
  $('#loading').classList.add('hide');
  $('#btnPlay').textContent = '❚❚';
  goView('iso');
  requestAnimationFrame(loop);
}
boot();
window.__efem = { scene, camera, controls, sim, goView, tween, G, R, THREE, params, recalc, VIS, applyToggles, get LAY() { return LAY; }, get TL() { return TL; }, renderer };
