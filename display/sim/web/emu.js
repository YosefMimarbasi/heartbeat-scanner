// Heartbeat scanner display simulator: runs the LVGL UI (compiled to wasm32-wasi) and shows its
// 800x480 RGB565 framebuffer exactly as the board's 16-bit RGB bus delivers it.
// URL params: wasm=<file> (default sim.wasm)  sensor=2450|2410|both (default both)  scn=<index>  mode=fit|1x|2x|real
//   t=<ms>    run to t deterministically (33 ms steps, sim clock, seeded random), render, pause,
//             then document.title = 'ready'
//   bare=1    only the 800x480 canvas at 1:1 CSS px (for screenshots)
//   press=x,y,ms[,dur][;x,y,ms...]   scripted taps in panel pixels, finger down for dur (100 ms)
import { buildCase, setLed, layout, ACT_W, ACT_H, W_MM, H_MM } from './device.js';

const W = 800, H = 480, STEP = 33, BUDGET_MBS = 25;
const P = new URLSearchParams(location.search);
const BARE = P.get('bare') === '1';
const T_FIXED = P.has('t') ? Math.max(0, Number(P.get('t')) || 0) : null;
const LOAD_HINT = 'Build it with <code>python display/sim/build.py</code> (or <code>SIM_TAG=name</code> for a private build) and reload.';
const CRASH_HINT = 'The C code trapped (abort, failed assert or bad memory access). The LVGL log in the side panel has the last messages.';
const $ = (id) => document.getElementById(id);
const els = { device: $('device'), lcdwrap: $('lcdwrap'), pwr: $('pwr'), lcd: $('lcd'), svg: $('case'), stage: $('stage'), touches: $('touches') };
const sel = $('scn');
if (BARE) document.body.classList.add('bare');

const store = { get: (k, d) => { try { return localStorage.getItem('hbs.' + k) ?? d; } catch { return d; } },
                set: (k, v) => { try { localStorage.setItem('hbs.' + k, v); } catch { /* private mode */ } } };
const opt = {
  mode: P.get('mode') || store.get('mode', 'fit'),
  rep: store.get('rep', '0') === '1',
  touches: store.get('touches', '1') === '1',
  sheen: store.get('sheen', '0') === '1',
};
let pxPerMm = Number(store.get('pxPerMm', 96 / 25.4)) || 96 / 25.4;
const st = { running: T_FIXED === null, powered: true, simT: 0, dead: false, presses: [], boot: 0, sensor: 0 };   // sensor 0 = model default

// ---------------- log + errors ----------------
const logPre = $('log-pre'), logN = $('log-n');
let logCount = 0;
function log(line) {
  if (!line) return;
  logN.textContent = ++logCount;
  logPre.textContent += line + '\n';
  if (logPre.textContent.length > 40000) logPre.textContent = logPre.textContent.slice(-30000);
  logPre.scrollTop = logPre.scrollHeight;
}
function fail(msg, hint = CRASH_HINT) {
  if (st.dead) return;
  st.dead = true;
  $('err-msg').textContent = msg;
  $('err-hint').innerHTML = hint;
  $('err').hidden = false;
  document.title = 'error';
  log('ERROR ' + msg);
  console.error(msg);
}
addEventListener('error', (e) => { if (e.error instanceof WebAssembly.RuntimeError) fail(`The UI crashed: ${e.error.message}`); });
addEventListener('unhandledrejection', (e) => { if (e.reason instanceof WebAssembly.RuntimeError) fail(`The UI crashed: ${e.reason.message}`); });

// ---------------- WASI shim: stdout -> log, sim clock, seeded random ----------------
let mem = null, ex = null, wasmMod = null;
const td = new TextDecoder();
let lineBuf = '';
const dv = () => new DataView(mem.buffer);
let wasiMs = 0;                                      // the C code only ever sees the sim clock
let seed = 0x2545f491;                               // repeatable randomness for t= runs
const xorshift = () => { seed ^= seed << 13; seed ^= seed >>> 17; seed ^= seed << 5; return seed >>> 0; };
const wasi = {
  fd_write(fd, iovs, n, nw) {
    const v = dv();
    let total = 0;
    for (let i = 0; i < n; i++) {
      const p = v.getUint32(iovs + i * 8, true), l = v.getUint32(iovs + i * 8 + 4, true);
      lineBuf += td.decode(new Uint8Array(mem.buffer, p, l));
      total += l;
    }
    const lines = lineBuf.split('\n');
    lineBuf = lines.pop();
    for (const ln of lines) { log(ln.trimEnd()); console.log('[lvgl]', ln); }
    v.setUint32(nw, total, true);
    return 0;
  },
  clock_time_get(id, prec, out) { dv().setBigUint64(out, BigInt(Math.round(wasiMs * 1e6)), true); return 0; },
  random_get(p, l) {
    const u = new Uint8Array(mem.buffer, p, l);
    if (T_FIXED === null) crypto.getRandomValues(u); else for (let i = 0; i < l; i++) u[i] = xorshift() & 255;
    return 0;
  },
  environ_sizes_get(c, s) { const v = dv(); v.setUint32(c, 0, true); v.setUint32(s, 0, true); return 0; },
  args_sizes_get(c, s) { const v = dv(); v.setUint32(c, 0, true); v.setUint32(s, 0, true); return 0; },
  fd_fdstat_get() { return 0; },
  proc_exit(code) { throw new Error('wasm exited with code ' + code); },
};
const imports = { wasi_snapshot_preview1: new Proxy(wasi, { get: (t, k) => t[k] || (() => 52 /* ENOSYS */) }) };

// ---------------- framebuffer -> canvas ----------------
const lutZero = new Uint32Array(65536), lutRep = new Uint32Array(65536);
for (let c = 0; c < 65536; c++) {
  const r = c >> 11, g = (c >> 5) & 63, b = c & 31;
  lutZero[c] = 0xff000000 | (b << 19) | (g << 10) | (r << 3);                 // low bits tied off on the panel
  lutRep[c] = 0xff000000 | (((b << 3) | (b >> 2)) << 16) | (((g << 2) | (g >> 4)) << 8) | ((r << 3) | (r >> 2));
}
const ctx = els.lcd.getContext('2d', { alpha: false });
const img = ctx.createImageData(W, H);
const out = new Uint32Array(img.data.buffer);
let fbView = null;
function fb() {
  if (!fbView || fbView.buffer !== mem.buffer) fbView = new Uint16Array(mem.buffer, ex.sim_fb(), W * H);
  return fbView;
}
function blit(y0 = 0, y1 = H - 1) {                  // convert only rows y0..y1 (inclusive)
  const src = fb(), lut = opt.rep ? lutRep : lutZero;
  for (let i = y0 * W, e = (y1 + 1) * W; i < e; i++) out[i] = lut[src[i]];
  ctx.putImageData(img, 0, 0, 0, y0, W, y1 - y0 + 1);
}

// ---------------- boot + stepping ----------------
async function boot() {                              // cold start with fresh memory, like closing the power switch
  const my = ++st.boot;
  ex = null;
  let inst;
  try { inst = await WebAssembly.instantiate(wasmMod, imports); } catch (e) { fail(`Could not start ${wasmName}: ${e.message}`, LOAD_HINT); return false; }
  if (my !== st.boot) return false;                  // a newer power-on superseded this one
  const x = inst.exports;
  mem = x.memory; fbView = null; lineBuf = ''; wasiMs = 0; st.simT = 0; seed = 0x2545f491;
  try {
    if (x._initialize) x._initialize();
    x.sim_init(0);
    if (st.sensor && x.sim_sensor) x.sim_sensor(st.sensor);   // the attached sensor and the scene survive a power cycle
    if (sel.options.length) x.sim_scenario(Number(sel.value));
  } catch (e) { fail(`The UI crashed while starting: ${e.message}`); return false; }
  ex = x;
  for (const p of st.presses) p.down = p.done = false;
  return true;
}
const stats = { calls: 0, ms: 0, renders: 0, px: 0, t0: performance.now() };
function parsePresses() {
  const list = [];
  for (const v of P.getAll('press')) {
    for (const item of v.split(';')) {
      const [x, y, t, d = 100] = item.split(',').map(Number);
      if ([x, y, t, d].every(Number.isFinite)) list.push({ x, y, t, d: Math.max(1, d), down: false, done: false });
    }
  }
  return list.sort((a, b) => a.t - b.t);
}
function touchAt(p, what) { const k = cssPerPx(); touchFx((p.x + 0.5) * k.x, (p.y + 0.5) * k.y, what); }
function applyPresses(t, fx) {                       // a press is held for at least one step
  for (const p of st.presses) {
    if (!p.down && !p.done && t >= p.t) { ex.sim_pointer(p.x, p.y, 1); p.down = true; if (fx) touchAt(p, 'down'); }
    else if (p.down && t >= p.t + p.d) { ex.sim_pointer(p.x, p.y, 0); p.down = false; p.done = true; if (fx) touchFx(0, 0, 'up'); }
  }
}
function step(t, draw) {
  if (st.dead || !ex) return 0;
  wasiMs = t;
  applyPresses(t, draw);
  const t0 = performance.now();
  let px;
  try { px = ex.sim_frame(t >>> 0); } catch (e) { fail(`The UI crashed at t = ${(t / 1000).toFixed(2)} s: ${e.message}`); return 0; }
  stats.ms += performance.now() - t0;
  stats.calls++;
  if (px) {
    stats.renders++; stats.px += px;
    if (draw) { const y0 = ex.sim_dirty_y0(), y1 = ex.sim_dirty_y1(); if (y0 >= 0) blit(y0, y1); }
  }
  return px;
}

// ---------------- view / scale ----------------
const sheen = document.createElement('div');
sheen.style.cssText = 'position:absolute;inset:0;pointer-events:none;background:linear-gradient(135deg,rgba(255,255,255,.065),rgba(255,255,255,0) 40%,rgba(255,255,255,.022) 64%,rgba(255,255,255,0) 80%)';
els.lcdwrap.appendChild(sheen);
const exact = () => opt.mode === '1x' || opt.mode === '2x';
function cssPerPx() { const r = els.lcd.getBoundingClientRect(); return { x: r.width / W, y: r.height / H }; }
function applyScale() {
  if (BARE) return;
  const dpr = window.devicePixelRatio || 1;
  let kx, ky;
  if (exact()) {                                     // square pixels: case drawn 5% taller
    const n = opt.mode === '2x' ? 2 : 1;
    kx = (n * W / dpr) / ACT_W;
    ky = (n * H / dpr) / ACT_H;
  } else if (opt.mode === 'real') {
    kx = ky = pxPerMm;
  } else {
    const sw = els.stage.clientWidth - 96, sh = els.stage.clientHeight - 150;
    kx = ky = Math.max(1.5, Math.min(sw / W_MM, sh / H_MM));
  }
  document.body.dataset.mode = opt.mode;
  els.device.style.translate = '';
  layout(els, kx, ky);
  if (exact()) {                                     // centre the screen, then land it on whole device pixels
    requestAnimationFrame(() => {
      const r = els.lcdwrap.getBoundingClientRect(), sr = els.stage.getBoundingClientRect();
      els.stage.scrollLeft += r.left + r.width / 2 - (sr.left + sr.width / 2);
      els.stage.scrollTop += r.top + r.height / 2 - (sr.top + sr.height / 2);
      const q = els.lcd.getBoundingClientRect(), fx = q.left * dpr, fy = q.top * dpr;
      els.device.style.translate = `${(Math.round(fx) - fx) / dpr}px ${(Math.round(fy) - fy) / dpr}px`;
    });
  }
  els.lcd.classList.toggle('pixelated', exact() || (ACT_W * kx * dpr) / W >= 2);
  const calibrated = store.get('pxPerMm', '') !== '';
  $('scalehint').textContent = {
    fit: 'True panel shape: pixels are 5% wider than tall.',
    '1x': 'Pixel-exact: 1 panel px = 1 screen px.',
    '2x': 'Pixel-exact: 1 panel px = 2 × 2 screen px.',
    real: `${pxPerMm.toFixed(2)} px/mm · ${calibrated ? 'calibrated' : '96 dpi guess'}.`,
  }[opt.mode] || '';
  $('calib-open').hidden = opt.mode !== 'real';
  for (const b of document.querySelectorAll('#scale button')) b.setAttribute('aria-pressed', String(b.dataset.mode === opt.mode));
}

// ---------------- touch input + overlay ----------------
let dot = null, pressed = false;
function touchFx(x, y, what) {                       // what: down | move | hold | up
  if (what === 'up' || !opt.touches || BARE) { if (dot) { dot.remove(); dot = null; } return; }
  if (what === 'down') {
    const rp = Object.assign(document.createElement('span'), { className: 'touch-ripple' });
    rp.style.left = x + 'px'; rp.style.top = y + 'px';
    els.touches.appendChild(rp);
    setTimeout(() => rp.remove(), 520);
  }
  if (!dot) dot = els.touches.appendChild(Object.assign(document.createElement('span'), { className: 'touch-dot' }));
  dot.style.left = x + 'px'; dot.style.top = y + 'px';
}
function lcdPos(e) {
  const r = els.lcd.getBoundingClientRect();
  const cx = e.clientX - r.left, cy = e.clientY - r.top;
  return { x: Math.floor(cx * W / r.width), y: Math.floor(cy * H / r.height), cx, cy };
}
els.lcd.addEventListener('pointerdown', (e) => {
  if (!st.powered || !ex) return;
  els.lcd.setPointerCapture(e.pointerId);
  pressed = true;
  const p = lcdPos(e);
  ex.sim_pointer(p.x, p.y, 1);
  touchFx(p.cx, p.cy, 'down');
  e.preventDefault();
});
els.lcd.addEventListener('pointermove', (e) => {
  if (!pressed || !ex) return;
  const p = lcdPos(e);
  ex.sim_pointer(p.x, p.y, 1);
  touchFx(p.cx, p.cy, 'move');
});
for (const ev of ['pointerup', 'pointercancel']) {
  els.lcd.addEventListener(ev, (e) => {
    if (!pressed) return;
    pressed = false;
    touchFx(0, 0, 'up');
    if (!ex) return;
    const p = lcdPos(e);
    ex.sim_pointer(p.x, p.y, 0);
  });
}
els.lcd.style.touchAction = 'none';

// ---------------- controls ----------------
async function setPower(on) {
  if (on === st.powered || st.dead) return;
  st.powered = on;
  els.device.classList.toggle('off', !on);
  setLed(els.svg, on);
  if (pressed) { pressed = false; touchFx(0, 0, 'up'); }
  log(on ? '-- power on: cold boot --' : '-- power off --');
  if (on && await boot() && st.powered) { step(0, true); blit(); showClock(); }
}
function setRunning(run) {
  st.running = run;
  $('b-pause').textContent = run ? 'Pause' : 'Play';
  $('b-step').disabled = run;
}
function stepOnce() {
  if (st.running || !st.powered || !ex) return;
  st.simT += STEP;
  step(Math.round(st.simT), true);
  showClock();
}
function screenshot() {
  if (!ex || !st.powered) return;
  const scn = readStr(ex.sim_scenario_name(ex.sim_get_scenario())) || 'sim';
  const sensor = { 1: 'ld2450', 2: 'ld2410b', 3: 'both' }[ex.sim_get_sensor ? ex.sim_get_sensor() : 0] || 'sensor';
  const name = `radar-${scn.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-${sensor}-${(st.simT / 1000).toFixed(1)}s.png`;
  els.lcd.toBlob((b) => {
    const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(b), download: name });
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }, 'image/png');
}
function readStr(ptr) {
  const u8 = new Uint8Array(mem.buffer, ptr);
  let n = 0;
  while (u8[n] && n < 256) n++;
  return td.decode(u8.subarray(0, n));
}
function showClock() {
  const s = st.simT / 1000;
  $('clock').textContent = `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`;
}
const fmt = (n) => Math.round(n).toLocaleString('en-US');
function updateStats(now) {
  const secs = (now - stats.t0) / 1000;
  if (secs < 0.5) return;
  const live = st.running && st.powered && !st.dead && !!ex;
  $('s-fps').textContent = live ? `${(stats.renders / secs).toFixed(0)} fps` : st.dead ? 'stopped' : !st.powered ? 'off' : 'paused';
  if (stats.calls) $('s-ms').textContent = `${(stats.ms / stats.calls).toFixed(2)} ms`;
  if (stats.renders || live) {
    const px = stats.renders ? stats.px / stats.renders : 0;
    const mbs = px * 30 * 2 / 1e6, load = mbs / BUDGET_MBS * 100;
    $('s-px').textContent = `${fmt(px)} px`;
    $('s-px').style.color = px > 60000 ? 'var(--warn)' : '';   // spec budget: <= 60k px per refresh on average
    $('s-pct').textContent = `${(px / (W * H) * 100).toFixed(1)} %`;
    $('s-mb').textContent = `${mbs.toFixed(1)} MB/s · ${load.toFixed(0)} %`;
    const bar = $('s-bar');
    bar.style.width = `${Math.min(100, load)}%`;
    bar.style.background = load < 50 ? 'var(--ok)' : load < 100 ? 'var(--warn)' : 'var(--bad)';
    $('s-note').textContent = `${load < 50 ? 'Comfortable' : load < 100 ? 'Tight' : 'Over budget'} · rough estimate: px per refresh × 30 fps × 2 B vs ~${BUDGET_MBS} MB/s practical PSRAM.`;
  }
  stats.calls = stats.ms = stats.renders = stats.px = 0;
  stats.t0 = now;
}
function fillScenarios() {                           // names come from the model, so the list grows with it
  if (!ex) return;
  const n = ex.sim_scenario_count(), cur = ex.sim_get_scenario();
  sel.replaceChildren(...Array.from({ length: n }, (_, i) => new Option(readStr(ex.sim_scenario_name(i)), String(i))));
  sel.value = String(cur);
}
function markSensor() {
  const k = ex && ex.sim_get_sensor ? ex.sim_get_sensor() : st.sensor;
  for (const b of document.querySelectorAll('#sensor button')) b.setAttribute('aria-pressed', String(Number(b.dataset.sensor) === k));
}
function setSensor(k) {                              // 1 = LD2450 (positions), 2 = LD2410B (range only), 3 = both
  st.sensor = k;
  if (ex && ex.sim_sensor) { ex.sim_sensor(k); fillScenarios(); }
  markSensor();
}
function bindUi() {
  for (const b of document.querySelectorAll('#scale button')) {
    b.addEventListener('click', () => { opt.mode = b.dataset.mode; store.set('mode', opt.mode); applyScale(); });
  }
  const chk = (id, key, fn) => { const el = $(id); el.checked = opt[key]; el.addEventListener('change', () => { opt[key] = el.checked; store.set(key, el.checked ? '1' : '0'); fn && fn(); }); };
  chk('opt-touch', 'touches', () => touchFx(0, 0, 'up'));
  chk('opt-rep', 'rep', () => ex && blit());
  chk('opt-sheen', 'sheen', () => { sheen.hidden = !opt.sheen; });
  sheen.hidden = !opt.sheen;
  for (const b of document.querySelectorAll('#sensor button')) b.addEventListener('click', () => setSensor(Number(b.dataset.sensor)));
  sel.addEventListener('change', () => ex && ex.sim_scenario(Number(sel.value)));
  $('b-pause').addEventListener('click', () => setRunning(!st.running));
  $('b-step').addEventListener('click', stepOnce);
  $('b-shot').addEventListener('click', screenshot);
  els.pwr.addEventListener('click', () => setPower(!st.powered));
  addEventListener('resize', applyScale);
  addEventListener('keydown', (e) => {
    if (['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName) || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === ' ' && e.target.tagName === 'BUTTON') e.target.blur();   // Space pauses, never re-clicks
    if (e.key === 'p' || e.key === 'P') setPower(!st.powered);
    else if (e.key === ' ') { e.preventDefault(); setRunning(!st.running); }
    else if (e.key === 's' || e.key === 'S') screenshot();
    else if (e.key === '.') stepOnce();
  });
  // real-size calibration against a bank card (ISO/IEC 7810 ID-1: 85.60 x 53.98 mm)
  const cal = $('calib'), cc = $('cc'), k = $('calib-k');
  const draw = () => { cc.style.width = `${85.6 * k.value}px`; cc.style.height = `${53.98 * k.value}px`; $('calib-v').textContent = `${Number(k.value).toFixed(3)} px/mm`; };
  $('calib-open').addEventListener('click', () => { k.value = pxPerMm; draw(); cal.hidden = false; });
  k.addEventListener('input', draw);
  $('calib-cancel').addEventListener('click', () => { cal.hidden = true; });
  $('calib-reset').addEventListener('click', () => { k.value = 96 / 25.4; draw(); });
  $('calib-save').addEventListener('click', () => {
    pxPerMm = Number(k.value); store.set('pxPerMm', pxPerMm); cal.hidden = true;
    opt.mode = 'real'; store.set('mode', 'real'); applyScale();
  });
}

// ---------------- start ----------------
buildCase(els.svg);
bindUi();
applyScale();
const wasmName = (P.get('wasm') || 'sim.wasm').replace(/[^\w.\-]/g, '');
try {
  const t0 = performance.now();
  const dev = /^(localhost|127\.|\[::1\])/.test(location.hostname);   // local dev: never a stale build; hosted: normal HTTP caching
  const resp = await fetch(dev ? `${wasmName}?v=${Date.now()}` : wasmName, dev ? { cache: 'no-store' } : {});
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  const bytes = await resp.arrayBuffer();
  wasmMod = await WebAssembly.compile(bytes);
  log(`loaded ${wasmName}: ${fmt(bytes.byteLength / 1024)} KB, compiled in ${fmt(performance.now() - t0)} ms`);
} catch (e) {
  fail(`Could not load ${wasmName}: ${e.message}`, LOAD_HINT);
  throw e;
}
st.presses = parsePresses();
if (await boot()) {
  setSensor({ 2450: 1, 2410: 2, both: 3 }[(P.get('sensor') || 'both').toLowerCase()] || 3);   // the demo shows both sensors
  if (P.has('scn')) ex.sim_scenario(Math.max(0, Number(P.get('scn')) | 0));   // out-of-range is ignored in C
  sel.value = String(ex.sim_get_scenario());
  if (T_FIXED !== null) {                            // as fast as possible, fixed steps, ending exactly at t
    for (let t = 0; !st.dead; t = Math.min(t + STEP, T_FIXED)) { step(t, false); if (t >= T_FIXED) break; }
    st.simT = T_FIXED;
    setRunning(false);
    showClock();
    if (!st.dead) {
      blit();
      const held = st.presses.find((p) => p.down);
      if (held) touchAt(held, 'hold');               // a finger still down at t shows as a dot
      document.title = 'ready';
    }
  } else {
    setRunning(true);
    step(0, true);
    blit();
  }
}
let last = performance.now(), syncT = 0;
function loop(now) {
  const dt = Math.min(now - last, 100);
  last = now;
  if (st.running && st.powered && !st.dead && ex) {
    st.simT += dt;
    step(Math.round(st.simT), true);
    showClock();
  }
  updateStats(now);
  if (ex && now - syncT > 500 && document.activeElement !== sel) { syncT = now; sel.value = String(ex.sim_get_scenario()); markSensor(); }
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
