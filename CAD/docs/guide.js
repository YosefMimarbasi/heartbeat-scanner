// Heartbeat scanner 3D: explore (pull apart / see-through / parts list / power) + the assembly film. three.js r170.
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {MeshoptDecoder} from 'three/addons/libs/meshopt_decoder.module.js';
import {makeRoom} from './room.js?v=11';
import {PRINTED, plaMaterial, liveScreen, isPanelFrame, panelFrameMaterial, whiteHardware, setSeeThrough} from './look.js?v=11';

const V = (x, y, z) => new THREE.Vector3(x, z, -y);            // CAD (x, y, z) -> viewer
const QS = new URLSearchParams(location.search);
const STROKE = 2.3, LATCH = 1.0, LID_UP = 70, SUB_UP = 75;   // lid / board-tray subassembly height on the bench
const GROUP = s => ['btnbezel', 'btncap', 'btnled', 'btnbody'].includes(s) ? 'button' : s;
const INFO = {
  lid: ['Lid / bezel', 'Clamps the screen glass from above (1.5 mm lip) and holds the on/off button and the left thumb rest.'],
  body: ['Body', 'Holds the power bank, the charging slot and the 4 insert posts. A notch in the middle of the top edge takes the radar head.'],
  head: ['Radar head (printed)', 'Holds the HLK-LD2450 upright in two slotted posts. Its 3.85 mm front wall (half a radar wavelength in PETG) sits 6.2 mm in front of the antennas. Prints upright, 100% infill.'],
  tray: ['Board tray (printed)', 'Rests on a foam pad on the power bank. The board screws onto its 4 posts.'],
  board: ['Waveshare ESP32-S3 4.3" board', 'Reads the radar and draws the sweep. Screwed onto the tray by its 4 corner standoffs; the screen fills the face.'],
  bank: ['Anker 313 power bank', '10 000 mAh, centred, drops straight into its pocket.'],
  radar: ['HLK-LD2450 radar', '24 GHz radar, standing upright in the radar head with its ZH1.5 plug underneath. Tracks up to 3 people across ±60° (left/right) × ±35° (up/down).'],
  radartwo: ['HLK-LD2410B radar + SC16IS750 I2C-UART bridge', 'The second radar stands beside the LD2450 and faces out through the same window (6.2 mm gap, 3.85 mm wall); its ±60° beam and the LD2450\'s beam miss each other\'s module. It adds a moving/still distance to the LD2450\'s positions. Its UART goes to an SC16IS750 bridge standing in a slotted cradle in the left grip (4 wires: TX→RX, RX←TX, 5 V, GND); the bridge\'s SDA/SCL go into the I2C plug\'s free pins and its 5 V/GND are spliced onto the radar\'s red/black. Set the LD2410B to 115200 baud first (HLKRadarTool app): the bridge\'s 14.7456 MHz crystal cannot make 256000.'],
  radartwowires: ['LD2410B + bridge wires', 'LD2410B TX→bridge RX (yellow), RX←TX (green), GND (black), VCC→VIN (red); bridge SDA (orange) and SCL (blue) into the I2C plug\'s free pins, its 5 V/GND spliced onto the radar\'s red/black. Soldered on the bench, then laid in two lanes between the tray and the board as they go in.'],
  radarwires: ['Radar wires + PH2.0 plugs', 'Red 5 V and black GND to the I2C header, yellow TX to Sensor AD (GPIO6), green RX through a 10 k<span class="keep">Ω</span> pull-up to its 3V3 pin.'],
  usbcable: ['USB cable', 'Short cable: 90° USB-A plug into the bank, USB-C into the board. Its red 5 V wire runs through the button.'],
  btnwires: ['Button wires + MOSFET switch', 'Both radars bring the load to 0.51–0.56 A, over the button\'s 0.5 A, so the button only drives the gate of an AO3401A P-MOSFET in the cut red 5 V wire (100 k<span class="keep">Ω</span> from gate to the source side, sleeved in heat-shrink). Button C to GND, NO to the gate, LED+ to 5 V and LED− jumpered to NO, so the ring lights when it is on.'],
  button: ['On/off button (YJ-GQ12BF-10EZ)', '12 mm metal latching button with a ring LED. Click it or press P.'],
  btnnut: ['Button nut', 'M12 × 0.75 nut, tightened under the 3.5 mm boss.'],
  insert: ['M3 heat-set inserts (×4)', '4.6 mm OD × 5.7 mm, melted into the 4 posts with a soldering iron.'],
  lidscrew: ['M3×10 countersunk screws (×4)', 'DIN 7991 / ISO 10642. Hold the lid to the inserts; heads end up flush.'],
  bscrew: ['M3×6 socket cap screws (×4)', 'DIN 912. Go up through the tray posts into the board standoffs.'],
};

// ---------------- assembly timeline (seconds; CAD offsets dx, dy, dz in mm) ----------------
const K = (t, dz) => ({t, d: [0, 0, dz]});
const TL = {
  body: [K(0, 0)],
  insert: [K(0.6, 28), K(2.4, 0)],
  head: [K(3.0, 55), K(5.0, 0)],
  radartwo: [K(3.0, 55), K(5.0, 0)],              // LD2410B + bridge go in with the head (wired on the bench)
  radartwowires: [K(17.4, SUB_UP)],               // their 8 wires are dressed into their lanes with the tray + board
  radar: [K(5.6, 60), K(7.6, 0)],
  bank: [K(8.2, 45), K(10.2, 0)],
  usbcable: [K(10.8, 24), K(12.4, 0)],
  tray: [K(13.0, SUB_UP)],
  board: [K(13.6, SUB_UP + 40), K(15.4, SUB_UP)],
  bscrew: [K(15.6, SUB_UP - 20), K(17.0, SUB_UP)],
  radarwires: [K(17.4, SUB_UP)],
  lid: [K(21.6, LID_UP)],
  button: [K(22.2, LID_UP + 30), K(23.8, LID_UP)],
  btnnut: [K(24.0, LID_UP - 22), K(25.4, LID_UP)],
  btnwires: [K(25.8, LID_UP)],
  lidscrew: [K(30.0, 26), K(31.6, 0)],
};
for (const g of ['tray', 'radarwires', 'radartwowires', 'board', 'bscrew']) TL[g].push(K(17.8, SUB_UP), K(20.4, 0));
for (const g of ['lid', 'button', 'btnnut', 'btnwires']) TL[g].push(K(26.8, LID_UP), K(29.6, 0));
const T_END = 35.6, T_POWER = 32.4;
const FILM_SECS = 7.2, RATE = T_END / FILM_SECS, FILM_LEAD = 800;   // 0.8 s hold on the first frame + 7.2 s of assembly = 8 s   // the story timeline (35.6) plays back in 3.6 s
const CAPTIONS = [
  [0, '1 · The printed body (black PETG)'], [0.6, '2 · Melt 4 M3 heat-set inserts into the posts'],
  [3.0, '3 · Radar head drops into the notch in the top edge'], [5.6, '4 · HLK-LD2450 (plug + 4 wires on) slides down into the head\'s slots'],
  [8.2, '5 · Power bank drops into its pocket, onto the head\'s shelf'], [10.8, '6 · USB cable: 90° USB-A plug into the bank'],
  [13.0, '7 · On the bench: the printed board tray'], [13.6, '7 · Screen board onto the tray posts'], [15.6, '7 · 4 × M3×6 screws up through the tray posts'],
  [17.4, '8 · Radar wires into the board headers (10 k<span class="keep">Ω</span> inline on RX)'], [17.8, '8 · Foam pad on the bank, then lower the tray + board, wires in their lane'],
  [20.4, '9 · USB-C end into the board; bench check: 2 people, 2 dots'],
  [21.6, '10 · Lid (upside down in real life): push the button in from the top'], [24.0, '10 · …and tighten its nut underneath'],
  [25.8, '11 · Button wires spliced into the cable\'s red 5 V wire'], [26.8, '12 · Lower the lid: it clamps the glass and the radar head'],
  [30.0, '13 · 4 × M3×10 countersunk screws'], [T_POWER, '14 · Thumb on the button: ON'],
];
const SHOTS = [[0, [-0.55, 0.75, 0.9], [0, 0, -8], 1.0], [2.8, [0.5, 0.55, -0.9], [0, 34, -15], 0.6],
               [5.4, [0.6, 0.7, -0.6], [0, 34, -15], 0.5], [8.0, [-0.6, 0.65, 0.8], [0, 0, -12], 0.9],
               [10.6, [0.7, 0.55, 0.6], [80, -10, -14], 0.5], [12.8, [-0.55, 0.6, 0.9], [0, 0, 66], 0.95],
               [15.4, [-0.6, 0.34, 0.85], [0, 0, 60], 0.95], [17.2, [-0.55, 0.7, 0.9], [0, 0, 20], 1.1],
               [20.2, [0.75, 0.5, 0.5], [60, -2, -5], 0.5], [21.4, [-0.6, 0.55, 0.95], [40, 5, 50], 1.2],
               [25.6, [0.7, 0.4, 0.7], [80, 0, 55], 0.6], [26.6, [-0.55, 0.75, 0.9], [0, 0, 0], 1.05],
               [32.0, [0.15, 0.95, 0.7], [0, 0, 0], 0.95]];
const ease = x => x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
function poseAt(g, t, v) {                         // film pose of group g at time t -> v (viewer coords); returns opacity
  const k = TL[g]; if (!k) { v.set(0, 0, 0); return 1; }
  if (t < k[0].t) { v.set(k[0].d[0], k[0].d[2], -k[0].d[1]); return 0; }
  const a = Math.min(1, (t - k[0].t) / 0.35);
  for (let i = 0; i < k.length - 1; i++) if (t < k[i + 1].t) {
    const u = ease((t - k[i].t) / (k[i + 1].t - k[i].t)), p = k[i].d, q = k[i + 1].d;
    v.set(p[0] + (q[0] - p[0]) * u, p[2] + (q[2] - p[2]) * u, -(p[1] + (q[1] - p[1]) * u)); return a;
  }
  const e = k[k.length - 1].d; v.set(e[0], e[2], -e[1]); return a;
}

// ---------------- renderer ----------------
const stage = document.getElementById('stage');
const r = new THREE.WebGLRenderer({antialias: true, powerPreference: 'high-performance'});
r.setPixelRatio(Math.min(devicePixelRatio, 1.75));
r.toneMapping = THREE.NeutralToneMapping; r.localClippingEnabled = true;
stage.appendChild(r.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color(0xecebe8);
const cam = new THREE.PerspectiveCamera(36, 1, 1, 6000);
let room = null, modelRoot = null, lift = 0, liftT = 0;   // lift: the device floats up for the Underside view so the camera can look at its bottom
const ctl = new OrbitControls(cam, r.domElement); ctl.enableDamping = true;
let dirty = true; ctl.addEventListener('change', () => dirty = true);
const resize = () => { const w = stage.clientWidth, h = stage.clientHeight; if (!w || !h) return;
  r.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix(); dirty = true; };
addEventListener('resize', resize); new ResizeObserver(resize).observe(stage);
const clip = new THREE.Plane(new THREE.Vector3(-1, 0, 0), 1e4);
const groups = {}, subs = {};
let R = 250, center = new THREE.Vector3();

// ---------------- extras: live screen, beam, thumb zones ----------------
const sc = document.createElement('canvas'); sc.width = 800; sc.height = 480;
const sctx = sc.getContext('2d'), stex = new THREE.CanvasTexture(sc); stex.colorSpace = THREE.SRGBColorSpace;
// live screen: the LVGL display emulator (same C code as the firmware) in a hidden iframe; static picture if it can't load
let liveDone; const liveReady = new Promise(res => { liveDone = res; setTimeout(res, 10000); });   // emulator up (or failed / 10 s cap)
const live = liveScreen('../../display/sim/web/index.html?bare=1&sensor=both', {onReady: () => { dirty = true; live.bindUi(); liveDone(); }, onFail: () => { live.bindUi(); liveDone(); }});
const screen = new THREE.Mesh(new THREE.PlaneGeometry(95.0, 54.0),
  new THREE.MeshBasicMaterial({map: stex, toneMapped: false}));
screen.rotation.x = -Math.PI / 2; scene.add(screen);
function drawScreen(t, lvl = 1) {
  const g = sctx, cx = 400, cy = 460;
  if (lvl < 0.02) { g.fillStyle = '#07090c'; g.fillRect(0, 0, 800, 480); stex.needsUpdate = true; return; }
  if (live.ok) { if (screen.material.map !== live.tex) { screen.material.map = live.tex; screen.material.needsUpdate = true; }
    live.draw(lvl); return; }
  if (screen.material.map !== stex) { screen.material.map = stex; screen.material.needsUpdate = true; }
  g.globalAlpha = lvl;
  g.fillStyle = '#020a04'; g.fillRect(0, 0, 800, 480); g.strokeStyle = 'rgba(60,255,120,.35)'; g.lineWidth = 2;
  for (const k of [0.25, 0.5, 0.75, 1]) { g.beginPath(); g.arc(cx, cy, 440 * k, Math.PI, 2 * Math.PI); g.stroke(); }
  for (const a of [-60, -30, 0, 30, 60]) { const q = (a - 90) * Math.PI / 180;
    g.beginPath(); g.moveTo(cx, cy); g.lineTo(cx + 440 * Math.cos(q), cy + 440 * Math.sin(q)); g.stroke(); }
  const sw = ((t / 1600) % 1) * 2 - 1, q = (sw * 60 - 90) * Math.PI / 180;
  g.strokeStyle = 'rgba(90,255,150,.95)'; g.lineWidth = 5; g.beginPath(); g.moveTo(cx, cy);
  g.lineTo(cx + 440 * Math.cos(q), cy + 440 * Math.sin(q)); g.stroke();
  for (const [d, a] of [[0.35, -0.25], [0.62, 0.18]]) {
    const ang = (a * 60 - 90) * Math.PI / 180, al = Math.max(0, 1 - (((sw - a + 2) % 2) / 2) * 2.2);
    g.fillStyle = `rgba(255,60,60,${0.25 + 0.75 * al})`;
    g.beginPath(); g.arc(cx + 440 * d * Math.cos(ang), cy + 440 * d * Math.sin(ang), 14 + 8 * al, 0, 7); g.fill();
  }
  g.fillStyle = 'rgba(120,255,160,.9)'; g.font = 'bold 26px monospace'; g.fillText('heartbeat', 24, 42);
  g.font = '20px monospace'; g.fillText('2 targets  1.4 m / 3.1 m', 24, 72); g.globalAlpha = 1; stex.needsUpdate = true;
}
// LD2450 beam: +-60 deg across the module (left/right when held), +-35 deg along it (up/down); apex at the
// antenna face (x 0.6, y 34.65, z -19.25), opening toward +y through the radar head's front wall
const beamGeo = new THREE.BufferGeometry(); {
  const L = 6000, hx = L * Math.tan(Math.PI / 3), hz = L * Math.tan(35 * Math.PI / 180), A = V(0.6, 34.65, -19.25);
  const C = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([i, j]) => V(0.6 + i * hx, 34.65 + L, -19.25 + j * hz));
  const pts = []; for (let k = 0; k < 4; k++) pts.push(A, C[k], C[(k + 1) % 4]);
  beamGeo.setFromPoints(pts); beamGeo.computeVertexNormals(); }
const beam = new THREE.Mesh(beamGeo,
  new THREE.MeshBasicMaterial({color: 0x2fbf5f, transparent: true, opacity: 0.06, side: THREE.DoubleSide, depthWrite: false}));
beam.add(new THREE.LineSegments(new THREE.EdgesGeometry(beamGeo), new THREE.LineBasicMaterial({color: 0x2fbf5f, transparent: true, opacity: 0.55})));
beam.visible = false; scene.add(beam);   // shown whenever the device is on
const ZW = 206, ZH = 76, ZCY = -1.4;               // overlay covers the 205 x 74.6 case top (y -38.7..35.9), not the head
const zc = document.createElement('canvas'); zc.width = 1024; zc.height = Math.round(1024 * ZH / ZW); {
  const k = 1024 / ZW, g = zc.getContext('2d'), sx = X => (X + ZW / 2) * k, sy = Y => (ZCY + ZH / 2 - Y) * k;
  for (const s of [-1, 1]) {                       // button at (+81, 16), thumb rest at (-81, 16)
    g.fillStyle = 'rgba(255,200,40,.22)'; g.beginPath(); g.arc(sx(s * 81), sy(16), 34 * k, 0, 7); g.fill();
    g.fillStyle = 'rgba(60,230,120,.38)'; g.beginPath(); g.arc(sx(s * 81), sy(16), 20 * k, 0, 7); g.fill();
  }
}
const zones = new THREE.Mesh(new THREE.PlaneGeometry(ZW, ZH), new THREE.MeshBasicMaterial({
  map: new THREE.CanvasTexture(zc), transparent: true, depthWrite: false, toneMapped: false}));
zones.rotation.x = -Math.PI / 2; zones.visible = false; scene.add(zones);

// ---------------- state ----------------
let mode = 'explore', tl = T_END, playing = false, onTime = () => {}, filmIn = null, filmClock = null;
let power = false, capPos = 0, capTgt = 0, ledI = 0, scrO = 0, explode = 0, xray = false, lastShot = -1;
const SEE_SUBS = [...PRINTED, 'btncap', 'lidscrew', 'bscrew'];   // see-through: printed parts, button cap and screws; electronics stay solid
const ZERO = new THREE.Vector3(), hidden = {}, eoff = {}, eop = {}, _p = new THREE.Vector3(), SCR = V(0, -2.4, 4.86), ZON = V(0, ZCY, 8.1);
let ver = 0, eInit = false, gNames = [], pickable = [];   // ver: bumped when materials change behind apply()'s back
const EXPLODE = Object.fromEntries(Object.entries({lid: [0, 95, 0], button: [0, 95, 0], btnnut: [0, 78, 0], btnwires: [0, 95, 0], lidscrew: [0, 130, 0],
  board: [0, 58, 0], radar: [0, 62, -26], radarwires: [0, 45, 0], radartwowires: [0, 45, 0], head: [0, 14, -26], radartwo: [0, 14, -26],
  tray: [0, 32, 0], bscrew: [0, 22, 0], usbcable: [0, 20, 0], bank: [0, 12, 0], insert: [0, 24, 0]}).map(([g, d]) => [g, new THREE.Vector3(...d)]));   // viewer space (y up), NOT CAD: don't pass through V()
let seeOn = false;   // see-through case: the toggle, or any explode
// shadows: assembled, the case casts its full shadow (solid or see-through alike); pulled apart, only the components do
let caseCast = true;
function setCaseCast(on) { if (on === caseCast) return; caseCast = on; SEE_SUBS.forEach(s => (subs[s] || []).forEach(o => (o.castShadow = on))); shadowMove = true; }
function seeUpd() { const on = xray || explode > 0.001; if (on === seeOn) return; seeOn = on; ver++; setSeeThrough(SEE_SUBS.flatMap(s => subs[s] || []), on); }
function setPower(on) {
  power = on; beam.visible = on; live.power(on); capTgt = -STROKE; setTimeout(() => { capTgt = on ? -LATCH : 0; }, 160);
  document.querySelectorAll('[data-power]').forEach(b => { b.setAttribute('aria-pressed', on); });
}
addEventListener('keydown', e => { if ((e.key === 'p' || e.key === 'P') && !e.ctrlKey && !e.metaKey && !e.target.matches('textarea,select,input[type=text],input[type=search]')) setPower(!power); });
function apply(g, off, a) {                        // every part moves by pure translation (no tilted paths in v4)
  const G = groups[g];
  if (G.a === a && G.cap === capPos && G.ver === ver && G.off.equals(off)) return;
  G.a = a; G.cap = capPos; G.ver = ver; G.off.copy(off); shadowMove = true;
  for (const m of G) {
    m.position.copy(m.userData.p0).add(off); m.quaternion.copy(m.userData.q0);
    if (m.userData.sub === 'btncap') m.position.y += capPos;
    const aa = a * (m.userData._st ? 0.12 : 1);                  // see-through parts stay ghosted (setSeeThrough owns the 0.12)
    m.visible = a > 0.01; const tr = aa < 0.99;
    if (m.material.transparent !== tr) { m.material.transparent = tr; m.material.needsUpdate = true; }
    m.material.opacity = aa; m.material.depthWrite = !tr;
  }
}

// highlight(group | null): lift one group's emissive (and darken its see-through outlines) so it stands out; null restores exactly
let hl = null; const hlSaved = new Map();
function highlight(g) {
  if (g === hl || (g && !groups[g])) return;
  for (const [o, s] of hlSaved) { if (s.mat) { s.mat.emissive.setHex(s.c); s.mat.emissiveIntensity = s.i; } if (s.ln) { s.ln.material.color.setHex(s.lc); s.ln.material.opacity = s.lo; } }
  hlSaved.clear(); hl = g || null;
  for (const m of g ? groups[g] : []) {
    const s = {}, ln = m.children.find(c => c.userData.edge);
    if (m.userData.sub !== 'btnled' && m.material.emissive) { s.mat = m.material; s.c = m.material.emissive.getHex(); s.i = m.material.emissiveIntensity;
      m.material.emissive.setHex(0xffffff); m.material.emissiveIntensity = 0.3; }
    if (ln) { s.ln = ln; s.lc = ln.material.color.getHex(); s.lo = ln.material.opacity; ln.material.color.setHex(0x111111); ln.material.opacity = 1; }
    hlSaved.set(m, s);
  }
  dirty = true;
}

// ---------------- public API (used by guide.html) ----------------
window.G3D = {
  setPower, togglePower: () => setPower(!power), get power() { return power; }, T_END, CAPTIONS, INFO, highlight,
  setExplode(v) { explode = v; seeUpd(); dirty = true; }, setXray(v) { xray = v; seeUpd(); dirty = true; },
  setHidden(k, v) { hidden[k] = v; dirty = true; },
  setBeam(v) { beam.visible = v; dirty = true; }, setZones(v) { zones.visible = v; dirty = true; },
  setClip(axis, v) {                               // keeps everything with CAD coordinate <= the returned value
    if (axis === 'none') { clip.constant = 1e4; dirty = true; return 0; }
    const b = new THREE.Box3(); pickable.forEach(m => b.expandByObject(m));
    clip.normal.set(...{x: [-1, 0, 0], y: [0, 0, 1], z: [0, -1, 0]}[axis]);
    const lo = {x: b.min.x, y: -b.max.z, z: b.min.y}[axis], hi = {x: b.max.x, y: -b.min.z, z: b.max.y}[axis];
    const val = lo + (hi - lo) * v; clip.constant = val; dirty = true; return val;
  },
  explore() { mode = 'explore'; playing = false; liftT = 0; dirty = true; },
  film(t) { liftT = 0; mode = 'film'; lastShot = -1; if (power) setPower(false); tl = t ?? 0; playing = true; dirty = true;
    anim = null; filmIn = {t0: performance.now(), p0: cam.position.clone(), q0: ctl.target.clone()}; filmClock = {t0: performance.now() + FILM_LEAD, tl0: tl}; },
  seek(t) { tl = t; lastShot = -1; if (filmClock) filmClock = {t0: performance.now(), tl0: t}; if (t < T_POWER && power) setPower(false); dirty = true; onTime(tl, playing); },
  onTime(f) { onTime = f; }, get time() { return tl; }, get playing() { return playing; },
  view: k => setView(k), radar: live,
};
function fitDist(rad) { return rad * 0.5 / Math.tan(cam.fov * Math.PI / 360) / Math.min(1, cam.aspect / 1.3); }
function setView(k, instant) {
  const dirs = {iso: [-0.55, 0.72, 0.9], top: [0, 1, 0.02], front: [0, 0.35, -1], hand: [0, 0.95, 0.8], right: [1, 0.45, 0.3], under: [-0.45, -0.55, 0.7]};
  const d = new THREE.Vector3(...dirs[k]).normalize().multiplyScalar(fitDist(R)), minY = room ? room.floorY + room.margin + 30 : -1e9;
  liftT = k === 'under' ? Math.max(0, minY - (center.y + d.y)) : 0;           // raise the device so the camera stays above the floor
  if (instant) lift = liftT;
  go(center.clone().add(d).add(new THREE.Vector3(0, liftT, 0)), center.clone().add(new THREE.Vector3(0, liftT, 0)), instant ? 0 : 850);
}
// film camera: each shot frames the parts that move during it (sampled across the shot so nothing leaves the frame),
// plus the body for context; small parts (inserts, screws, nut) get a close-up with a minimum frame size
const shotCache = {};
function shotCam(i) {
  if (shotCache[i]) return shotCache[i];
  const t0 = SHOTS[i][0], t1 = SHOTS[i + 1] ? SHOTS[i + 1][0] : T_END, dir = new THREE.Vector3(...SHOTS[i][1]).normalize();
  const act = Object.keys(TL).filter(g => groups[g] && TL[g].some(k => k.t >= t0 - 0.01 && k.t < t1));
  const box = new THREE.Box3();
  for (const g of act) for (const u of [0.15, 0.5, 0.85, 1]) { const t = t0 + (t1 - t0) * u; if (t < TL[g][0].t) continue;
    { poseAt(g, t, _p); box.union(groups[g].box.clone().translate(_p)); } }
  if (box.isEmpty()) for (const g in groups) box.union(groups[g].box);            // last shot: the whole device
  const small = box.getSize(new THREE.Vector3()).length() < 90;
  const solo = t0 === 15.4;                                                       // bench step: board + tray only
  if (small) box.expandByScalar(Math.max(0, 75 - box.getSize(new THREE.Vector3()).length() / 2));
  else if (act.length && !solo) box.union(groups.body.box);                               // context: the body the parts go into
  const tgt = box.getCenter(new THREE.Vector3()), rad = Math.max(box.getSize(new THREE.Vector3()).length(), 95);
  return (shotCache[i] = {tgt, pos: tgt.clone().add(dir.multiplyScalar(fitDist(rad) * 0.98))});
}
// playback (7.2 s): one frame that holds every part through the whole film (no cuts), with a slow swing from 3/4 to top
let filmFrame = null;
function filmCam(t) {
  if (!filmFrame) {
    const box = new THREE.Box3();
    for (const g in groups) box.union(groups[g].box);
    for (const g of Object.keys(TL)) if (groups[g]) for (let t2 = TL[g][0].t; t2 <= T_END; t2 += 0.4) { poseAt(g, t2, _p); box.union(groups[g].box.clone().translate(_p)); }
    filmFrame = {tgt: box.getCenter(new THREE.Vector3()), dist: fitDist(box.getSize(new THREE.Vector3()).length()) * 0.92,
      d0: new THREE.Vector3(...SHOTS[0][1]).normalize(), d1: new THREE.Vector3(...SHOTS[SHOTS.length - 1][1]).normalize()};
  }
  const f = filmFrame, d = f.d0.clone().lerp(f.d1, ease(Math.min(1, t / T_END))).normalize();
  return {tgt: f.tgt, pos: f.tgt.clone().add(d.multiplyScalar(f.dist))};
}
let anim = null;
function go(pos, tgt, ms) {
  if (!ms) { cam.position.copy(pos); ctl.target.copy(tgt); ctl.update(); dirty = true; return; }
  anim = {t0: performance.now(), ms, p0: cam.position.clone(), p1: pos, q0: ctl.target.clone(), q1: tgt};
}

// ---------------- model ----------------
new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).load('../viewer/fast/device.glb', async gl => {
  gl.scene.traverse(o => { if (!o.isMesh) return;
    const sub = (o.name.match(/^[a-z]+/) || ['other'])[0], grp = GROUP(sub), metal = /^(btn(?!led|wires)|lidscrew|bscrew|insert)/.test(sub);
    const m = PRINTED.has(sub) ? plaMaterial({side: THREE.DoubleSide, clippingPlanes: [clip]})   // black PETG, 0.2 mm layers
      : isPanelFrame(o) ? panelFrameMaterial({side: THREE.DoubleSide, clippingPlanes: [clip]})   // black panel edge
      : new THREE.MeshStandardMaterial({color: o.material.color.clone().convertSRGBToLinear(), metalness: metal ? 0.85 : 0.08,
        roughness: metal ? 0.32 : 0.55, side: THREE.DoubleSide, clippingPlanes: [clip]});
    if (sub === 'btnled') { m.emissive = new THREE.Color(0x22ff77); m.emissiveIntensity = 0; m.color.set(0x335544); }
    o.castShadow = true; o.material = m; whiteHardware(o); o.userData = {grp, sub, p0: o.position.clone(), q0: o.quaternion.clone()};   // p0/q0: node base pose (meshopt quantization lives here)
    (groups[grp] ||= []).push(o); (subs[sub] ||= []).push(o);
  });
  scene.add(gl.scene); modelRoot = gl.scene;
  const b = new THREE.Box3().setFromObject(gl.scene);
  center = b.getCenter(new THREE.Vector3()); R = b.getSize(new THREE.Vector3()).length();
  const bs = b.getSize(new THREE.Vector3());
  room = makeRoom(THREE, scene, r, {center, size: R, floorY: b.min.y, dims: [bs.x, bs.z]});
  for (const k in groups) { const bx = new THREE.Box3(); groups[k].forEach(m => bx.expandByObject(m)); groups[k].box = bx; groups[k].off = new THREE.Vector3(); }
  gNames = Object.keys(groups); pickable = gNames.flatMap(k => groups[k]);
  setView('iso', true); drawScreen(0, 0);
  // start only once everything is in: live screen, compiled shaders, the whole page; then two drawn frames
  const pageLoaded = document.readyState === 'complete' ? Promise.resolve() : new Promise(res => addEventListener('load', res, {once: true}));
  await Promise.all([liveReady, pageLoaded, r.compileAsync(scene, cam).catch(() => {})]);
  dirty = true; await new Promise(res => requestAnimationFrame(() => requestAnimationFrame(res)));
  document.getElementById('loading')?.remove();
  dispatchEvent(new Event('model-ready'));
  const qt = QS.get('t');
  if (qt !== null) { window.G3D.film(+qt); playing = false; lastShot = -1; const s = SHOTS.reduce((a, x, i) => x[0] <= +qt ? i : a, 0);
    const c = shotCam(s); go(c.pos, c.tgt, 0);
    if (+qt >= T_POWER) setPower(true); onTime(+qt, false); }
  const qc = QS.get('cam');   // cam=x,y,z,tx,ty,tz in CAD mm (for screenshots)
  if (qc) { const c = qc.split(',').map(Number); if (c.length === 6) go(V(c[0], c[1], c[2]), V(c[3], c[4], c[5]), 0); }
  if (QS.get('power') === '1') setPower(true);
  if (QS.get('view')) setView(QS.get('view'), true);
});

// ---------------- picking ----------------
const ray = new THREE.Raycaster(), mouse = new THREE.Vector2(), hov = document.getElementById('hov'), capEl = document.getElementById('cap');
let downAt = null, hovG = null;
const setHov = g => { if (g === hovG) return; hovG = g; dispatchEvent(new CustomEvent('g3d-hover', {detail: g})); };
r.domElement.addEventListener('pointerdown', e => downAt = [e.clientX, e.clientY]);
function pick(e) {
  const rc = r.domElement.getBoundingClientRect();
  mouse.set(((e.clientX - rc.left) / rc.width) * 2 - 1, -((e.clientY - rc.top) / rc.height) * 2 + 1);
  ray.setFromCamera(mouse, cam);
  return ray.intersectObjects(pickable, false)
    .filter(h => h.object.visible && h.object.material.opacity > 0.5 && clip.distanceToPoint(h.point) >= 0)[0];
}
r.domElement.addEventListener('pointermove', e => {
  const h = pick(e);
  if (!h || capEl.style.opacity === '1') { hov.style.opacity = 0; r.domElement.style.cursor = ''; setHov(null); return; }
  const g = h.object.userData.grp, inf = INFO[g] || [g];   // part name + what it does, centred over the 3D view
  hov.innerHTML = `<b>${inf[0]}</b><br><span>${inf[1] || ''}</span>`; hov.style.opacity = 1; setHov(g);
  r.domElement.style.cursor = g === 'button' ? 'pointer' : '';
});
r.domElement.addEventListener('pointerleave', () => { hov.style.opacity = 0; setHov(null); });
r.domElement.addEventListener('pointerup', e => {
  if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 4) return;
  if (pick(e)?.object.userData.grp === 'button') setPower(!power);
});

// ---------------- loop ----------------
let last = performance.now(), shadowMove = true, liftShadow = 0;   // shadowMove: a caster moved, re-render the shadow map once
(function loop(now) {
  requestAnimationFrame(loop);
  const last0 = last, dt = Math.min(0.05, (now - last) / 1000); last = now;
  if (!groups.body) return;
  let moving = false;
  if (playing) {
    if (filmClock && now - last0 > 250) filmClock.t0 += now - last0 - 250;   // a long hitch (warm-up, tab switch) pauses the film instead of skipping ahead
    tl = Math.min(T_END, mode === 'film' && filmClock ? filmClock.tl0 + Math.max(0, now - filmClock.t0) / 1000 * RATE : tl + dt);   // film runs on the wall clock: 3.6 s on any machine
    moving = true;
    if (tl >= T_END) playing = false;
    if (mode === 'film') {
      const c = filmCam(tl), w = filmIn ? ease(Math.min(1, (now - filmIn.t0) / 450)) : 1;   // 0.45 s glide into the film frame
      if (filmIn) { cam.position.lerpVectors(filmIn.p0, c.pos, w); ctl.target.lerpVectors(filmIn.q0, c.tgt, w); if (w >= 1) filmIn = null; }
      else { cam.position.copy(c.pos); ctl.target.copy(c.tgt); }
      if (tl >= T_POWER && !power) setPower(true);
    }
    onTime(tl, playing);
  }
  const k = 1 - Math.exp(-dt * 9);
  if (Math.abs(lift - liftT) > 0.05) { lift += (liftT - lift) * k; moving = true; } else lift = liftT;
  if (modelRoot) modelRoot.position.y = lift; beam.position.y = lift;
  if (mode === 'explore') {
    if (!eInit) { eInit = true; for (const g of gNames) { (eoff[g] ||= new THREE.Vector3()).copy(groups[g].off); eop[g] = groups[g].a ?? 1; } }
    for (const g of gNames) {
      const to = _p.copy(EXPLODE[g] || ZERO).multiplyScalar(explode), ta = hidden[g] ? 0 : 1;
      if (eoff[g].distanceTo(to) > 0.02 || Math.abs(eop[g] - ta) > 0.004) { eoff[g].lerp(to, k); eop[g] += (ta - eop[g]) * k; moving = true; }
      apply(g, eoff[g], eop[g]);
    }
    setCaseCast(!gNames.some(g => eoff[g].lengthSq() > 9));   // apart by more than 3 mm: drop the case's shadow
  } else {
    eInit = false; setCaseCast(true);
    for (const g of gNames) apply(g, _p, poseAt(g, tl, _p));
  }
  if (Math.abs(capPos - capTgt) > 0.005) { capPos += (capTgt - capPos) * (1 - Math.exp(-dt * 30)); moving = true; }
  const li = power ? 1.6 : 0;
  if (Math.abs(ledI - li) > 0.01) { ledI += (li - ledI) * k; moving = true; (subs.btnled || []).forEach(m => m.material.emissiveIntensity = ledI); }
  const so = power ? 1 : 0;
  if (Math.abs(scrO - so) > 0.005) { scrO += (so - scrO) * (1 - Math.exp(-dt * 4)); moving = true; if (scrO < 0.02) drawScreen(now, 0); }
  screen.position.copy(SCR).add(groups.board.off); screen.position.y += lift;
  screen.visible = (groups.board.a ?? 1) > 0.5;
  zones.position.copy(ZON).add(groups.lid.off); zones.position.y += lift;
  if (scrO > 0.02) { drawScreen(now, scrO); moving = true; }   // live screen: redrawn and rendered every frame
  if (anim) { const t = Math.min(1, (now - anim.t0) / anim.ms), e = ease(t);
    cam.position.lerpVectors(anim.p0, anim.p1, e); ctl.target.lerpVectors(anim.q0, anim.q1, e); moving = true; if (t >= 1) anim = null; }
  if (lift !== liftShadow) { liftShadow = lift; shadowMove = true; }
  if (shadowMove && room) { room.shadowsDirty(); shadowMove = false; dirty = true; }
  room?.update(cam);
  if (ctl.update() || moving) dirty = true;
  room?.clampCamera(cam, ctl);
  if (dirty && stage.clientWidth) { r.render(scene, cam); dirty = false; }
})(performance.now());
