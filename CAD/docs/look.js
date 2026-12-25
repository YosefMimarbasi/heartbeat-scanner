// Shared look for the build guide and the fast viewer:
//  - plaMaterial(): matte black printed plastic with 0.2 mm layer lines (procedural, object-space Z = print Z)
//  - liveScreen(): runs the LVGL display emulator in a hidden same-origin iframe and copies its 800x480
//    canvas into a THREE.CanvasTexture; falls back (ok=false) when it can't load, e.g. over file://
import * as THREE from 'three';

export const PRINTED = new Set(['body', 'lid', 'tray', 'head']);

// The board model's light-grey panel frame (glTF colour ~0.75, 0.75, 0.78, reaching up to the screen face):
// a real 4.3" IPS panel has a black edge in a thin dark metal frame, so draw it near-black.
export function isPanelFrame(o) {
  const c = o.material?.color; if (!c || !/^board/.test(o.name)) return false;
  o.updateWorldMatrix(true, false);   // world box: meshopt-quantized geometry keeps its real size in the node scale
  return Math.abs(c.r - 0.75) < 0.05 && Math.abs(c.b - 0.78) < 0.05 && new THREE.Box3().setFromObject(o).max.y > 4;
}
export const panelFrameMaterial = (opts = {}) => new THREE.MeshStandardMaterial({color: 0x0c0c0c, roughness: 0.4, metalness: 0.3, ...opts});

// All four parts print with their layers in CAD XY planes: body floor-down, lid face-down, tray flat-down,
// head upright chin-down. CAD Z is the glTF/viewer Y axis, so the layer coordinate is object-space y.
export function plaMaterial(opts = {}) {
  const m = new THREE.MeshPhysicalMaterial({
    color: 0x2a2a2c, roughness: 0.55, metalness: 0,
    clearcoat: 0.15, clearcoatRoughness: 0.4,
    sheen: 0.4, sheenRoughness: 0.45, sheenColor: new THREE.Color(0x4a4e56), ...opts,
  });
  m.onBeforeCompile = (sh) => {
    sh.uniforms.uLayer = {value: 0.2};
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vLayerP;\nvarying vec3 vLayerUp;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvLayerP = transformed;\n' +
               'vLayerUp = normalize((modelViewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xyz);');
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', `#include <common>
varying vec3 vLayerP; varying vec3 vLayerUp; uniform float uLayer;
float plaHash(float n) { return fract(sin(n * 12.9898) * 43758.5453); }`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
{ float li = floor(vLayerP.y / uLayer);
  float blot = sin(vLayerP.x * 0.21 + sin(vLayerP.z * 0.13) * 2.3) * sin(vLayerP.z * 0.17 + vLayerP.y * 0.09);
  roughnessFactor = clamp(roughnessFactor + 0.06 * blot + 0.06 * (plaHash(li) - 0.5), 0.0, 1.0); }`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
{ float ly = vLayerP.y / uLayer;
  float fade = 1.0 - smoothstep(0.12, 0.4, fwidth(ly));         // fade out before the lines alias
  vec3 t = vLayerUp - normal * dot(vLayerUp, normal);          // print-Z direction along the surface
  float s = length(t);
  if (s > 0.05 && fade > 0.0) {
    float bead = sin(6.2831853 * ly) + 0.35 * sin(12.566371 * ly + 1.3 * plaHash(floor(ly)));
    normal = normalize(normal + (t / s) * bead * 0.5 * fade * s);
  } }`);
  };
  m.customProgramCacheKey = () => 'pla-layers-2';
  return m;
}

// ---------------- live radar screen ----------------
export function liveScreen(src, {onReady, onFail} = {}) {
  const cv = document.createElement('canvas'); cv.width = 800; cv.height = 480;
  const g = cv.getContext('2d'), tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
  const S = {canvas: cv, ctx: g, tex, ok: false, failed: false, doc: null, lcd: null, emuOn: true, want: null};
  const fail = (why) => { if (S.failed) return; S.ok = false; S.failed = true; S.why = why; frame?.remove(); bindUi(); onFail?.(why); };
  let frame = null;
  if (location.protocol === 'file:') { queueMicrotask(() => fail('opened from file://')); }
  else {
    frame = document.createElement('iframe');
    frame.src = src; frame.title = 'radar display emulator'; frame.tabIndex = -1; frame.setAttribute('aria-hidden', 'true');
    frame.style.cssText = 'position:fixed;left:0;top:0;width:800px;height:480px;border:0;opacity:0;pointer-events:none;z-index:-1';
    document.body.appendChild(frame);
    const t0 = performance.now();
    const poll = setInterval(() => {
      try {
        const d = frame.contentDocument, lcd = d?.getElementById('lcd'), scn = d?.getElementById('scn'), err = d?.getElementById('err');
        if (!d) throw new Error('not same-origin');
        if (err && !err.hidden) throw new Error('emulator stopped');
        if (lcd && scn && scn.options.length) {
          clearInterval(poll); Object.assign(S, {doc: d, lcd, err, ok: true});
          if (S.want !== null) S.power(S.want);
          bindUi(); onReady?.(S); return;
        }
      } catch (e) { clearInterval(poll); fail(e.message); return; }
      if (performance.now() - t0 > 60000) { clearInterval(poll); fail('timed out'); }   // load errors show sooner via #err
    }, 150);
  }
  const $ = (id) => S.doc?.getElementById(id);
  // copy the emulator's canvas (dimmed by lvl) into our texture; false = not available, draw the fallback
  S.draw = (lvl = 1) => {
    if (!S.ok) return false;
    if (S.err && !S.err.hidden) { fail('emulator stopped'); return false; }
    g.globalAlpha = 1; g.fillStyle = '#000'; g.fillRect(0, 0, 800, 480);
    g.globalAlpha = lvl; g.drawImage(S.lcd, 0, 0, 800, 480); g.globalAlpha = 1;
    tex.needsUpdate = true; return true;
  };
  // follow the device's on/off button: off, then a cold boot on the next power-on
  S.power = (on) => {
    S.want = on; if (!S.ok || on === S.emuOn) return;
    S.emuOn = on; $('pwr')?.click();
  };
  S.scenarios = () => S.ok ? [...$('scn').options].map(o => [o.value, o.textContent]) : [];
  S.scenario = () => S.ok ? $('scn').value : '';
  S.setScenario = (v) => { const s = $('scn'); if (!s) return; s.value = String(v); s.dispatchEvent(new S.doc.defaultView.Event('change')); };
  S.sensor = () => S.ok ? (S.doc.querySelector('#sensor button[aria-pressed="true"]')?.dataset.sensor || '3') : '3';
  S.setSensor = (k) => { S.doc?.querySelector(`#sensor button[data-sensor="${k}"]`)?.click(); setTimeout(bindUi, 60); };
  // fill #radarScn / #radarSensor / #radarState in the host page, if present (called again after re-renders)
  function bindUi() {
    const sc = document.getElementById('radarScn'), se = document.getElementById('radarSensor'), stt = document.getElementById('radarState');
    if (stt) stt.textContent = S.ok ? 'Live: the real LVGL screen code, running in your browser.'
      : S.failed ? `Emulator not available (${S.why}); showing a still picture. Open the guide through the local server.` : 'Starting the display emulator…';
    for (const el of [sc, se]) if (el) el.disabled = !S.ok;
    if (sc) {
      sc.replaceChildren(...S.scenarios().map(([v, t]) => new Option(t, v)));
      sc.value = S.scenario(); sc.onchange = () => S.setScenario(sc.value);
    }
    if (se) { se.value = S.sensor(); se.onchange = () => S.setSensor(se.value); }
  }
  S.bindUi = bindUi;
  return S;
}

// Dark polished metal (gunmetal) for the on/off button (cap, bezel, body, nut) and the screws. Call on a mesh whose name starts with the
// part tag (btncap / lidscrew / bscrew) after its material is set; returns true when it restyled it.
export const WHITE_PARTS = new Set(['btncap', 'btnbezel', 'btnbody', 'btnnut', 'lidscrew', 'bscrew']);
export function whiteHardware(o) {
  const sub = (o.name.match(/^[a-z]+/) || [''])[0];
  if (!WHITE_PARTS.has(sub) || !o.material?.color) return false;
  o.material.side = THREE.DoubleSide;   // these STEP solids tessellate inside-out in the GLB
  o.material.color.set(0x5a5e63); o.material.metalness = 1.0; o.material.roughness = 0.12;   // dark polished gunmetal; reflects the room environment
  if ('clearcoat' in o.material) o.material.clearcoat = 0;
  o.material.envMapIntensity = 1.7;
  o.material.needsUpdate = true; return true;
}

// See-through: every given mesh (printed parts, button cap, screws) goes ghostly (opacity 0.12, no depth write,
// no shadow) with a faint edge outline so the shape still reads; off restores exactly. Electronics stay untouched.
const _edges = new WeakMap();
export function setSeeThrough(meshes, on) {
  for (const o of meshes) {
    const m = o.material; if (!m) continue;
    if (on) {
      if (!o.userData._st) o.userData._st = {transparent: m.transparent, opacity: m.opacity, depthWrite: m.depthWrite, cast: o.castShadow};
      m.transparent = true; m.opacity = 0.12; m.depthWrite = false; o.castShadow = false;
      let ln = _edges.get(o);
      if (!ln) {
        ln = new THREE.LineSegments(new THREE.EdgesGeometry(o.geometry, 35),
          new THREE.LineBasicMaterial({color: 0x888888, transparent: true, opacity: 0.35, depthWrite: false}));
        ln.raycast = () => {}; ln.userData.edge = true; o.add(ln); _edges.set(o, ln);
      }
      ln.material.clippingPlanes = m.clippingPlanes; ln.visible = true;
    } else {
      const st = o.userData._st;
      if (st) { m.transparent = st.transparent; m.opacity = st.opacity; m.depthWrite = st.depthWrite; o.castShadow = st.cast; delete o.userData._st; }
      const ln = _edges.get(o); if (ln) ln.visible = false;
    }
    m.needsUpdate = true;
  }
}
