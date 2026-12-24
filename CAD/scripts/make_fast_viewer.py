"""Fast viewer: merge the whole device into one mesh per color and write a compact GLB.

Run: C:/Users/ymima/tools/cadvenv/Scripts/python.exe make_fast_viewer.py [--html-only]
Writes CAD/viewer/fast/device.glb + index.html (plain three.js, no shadows). --html-only rewrites just index.html.
In the page the printed parts are drawn as black PETG with 0.2 mm layer lines and the screen runs the live
display emulator (both from CAD/docs/look.js, shared with the build guide).
"""

import json
import struct
from pathlib import Path

import numpy as np


OUT = Path(__file__).resolve().parent.parent / "viewer" / "fast"
TOL, ANG = 0.15, 0.6     # tessellation: chord error (mm) and angle (rad)
HOUSING = {"body": (0.07, 0.07, 0.07), "lid": (0.07, 0.07, 0.07), "tray": (0.07, 0.07, 0.07),
           "head": (0.07, 0.07, 0.07)}   # all black PETG (the viewers replace this with the layered material)
BUTTON = {"btnbezel": (0.78, 0.79, 0.82), "btncap": (0.86, 0.87, 0.9), "btnled": (0.1, 0.9, 0.4),
          "btnbody": (0.6, 0.62, 0.66), "btnnut": (0.7, 0.71, 0.74)}
HARDWARE = {"insert": (0.80, 0.62, 0.25), "lidscrew": (0.55, 0.57, 0.6), "bscrew": (0.45, 0.47, 0.5)}
MIN_DIAG = 1.6           # drop solids smaller than this bounding-box diagonal (0402/0603 passives)


def tag_of(name):
    """Top-level assembly name -> part group used by the viewer and assembly guide."""
    n = name.lower()
    if n.startswith(("hlk-ld2410b", "sc16is750")):
        return "radartwo"                   # second radar and its I2C-UART bridge
    if n.startswith(("ld2_wire", "bridge_wire")):
        return "radartwowires"              # their 8 wires (laid with the tray + board, like the radar wires)
    if n.startswith("zh1.5"):
        return "radar"                      # the ZH1.5 plug goes in with the radar
    if n.startswith(("ph2.0", "wire", "rx_pullup")):
        return "radarwires"
    if n.startswith("usb_switch"):
        return "btnwires"
    if n.startswith("usb"):
        return "usbcable"
    return {"hlk-ld2450": "radar", "anker313": "bank"}.get(n, n)


def collect(asm, out, loc=None, col=None, tag=None):
    """Walk an assembly; append (tag, rgb, shape) with locations applied."""
    import cadquery as cq
    loc = (loc or cq.Location()) * asm.loc
    col = asm.color or col
    if asm.obj is not None:
        shapes = asm.obj.vals() if hasattr(asm.obj, "vals") else [asm.obj]
        for s in shapes:
            out.append((tag, col, s.moved(loc)))
    for ch in asm.children:
        collect(ch, out, loc, col, tag or tag_of(ch.name))


def write_index():
    (OUT / "index.html").write_text(INDEX_HTML, encoding="utf-8", newline="\n")
    print(f"wrote {OUT / 'index.html'}")


def main():
    import cadquery as cq
    import make_assembly
    from make_viewer import board_colored
    asm = make_assembly.build()
    asm.add(board_colored(), name="board")
    hous = Path(__file__).resolve().parent.parent / "housing"
    for nm, rgb in HOUSING.items():
        asm.add(cq.importers.importStep(str(hous / f"{nm}.step")), name=nm, color=cq.Color(*rgb))
    # YJ-GQ12BF-10EZ latching button (separate parts so the viewer can animate the press + LED)
    for nm, rgb in BUTTON.items():
        asm.add(cq.importers.importStep(str(hous / "button" / f"{nm}.step")), name=nm, color=cq.Color(*rgb))
    for nm, rgb in HARDWARE.items():
        asm.add(cq.importers.importStep(str(hous / "hardware" / f"{nm}.step")), name=nm, color=cq.Color(*rgb))
    items = []
    collect(asm, items)

    groups = {}
    kept = dropped = 0
    for tag, col, shape in items:
        rgb = tuple(round(c, 3) for c in (col.toTuple()[:3] if col else (0.5, 0.5, 0.5)))
        for s in (shape.Solids() or [shape]):
            if s.BoundingBox().DiagonalLength < MIN_DIAG:
                dropped += 1
                continue
            v, t = s.tessellate(TOL, ANG)
            if not t:
                continue
            kept += 1
            g = groups.setdefault((tag, rgb), ([], []))
            base = sum(len(a) for a in g[0])
            g[0].append(np.array([p.toTuple() for p in v], np.float32))
            g[1].append(np.array(t, np.uint32) + base)

    meshes, bin_ = [], bytearray()
    accessors, views = [], []

    def add_view(arr, target):
        nonlocal bin_
        while len(bin_) % 4:
            bin_ += b"\0"
        views.append({"buffer": 0, "byteOffset": len(bin_), "byteLength": arr.nbytes, "target": target})
        bin_ += arr.tobytes()
        return len(views) - 1

    materials, tris_total = [], 0
    order = list(groups.keys())
    for i, ((tag, rgb), (vs, ts)) in enumerate(groups.items()):
        V = np.vstack(vs)
        T = np.vstack(ts)
        # Z-up (CAD) -> Y-up (glTF)
        V = V[:, [0, 2, 1]] * np.array([1, 1, -1], np.float32)
        T = T[:, [0, 2, 1]]
        n = np.zeros_like(V)
        fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
        for k in range(3):
            np.add.at(n, T[:, k], fn)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        idx = T.astype(np.uint32).ravel()
        pv = add_view(V, 34962)
        nv = add_view(n.astype(np.float32), 34962)
        iv = add_view(idx, 34963)
        accessors += [
            {"bufferView": pv, "componentType": 5126, "count": len(V), "type": "VEC3",
             "min": V.min(0).tolist(), "max": V.max(0).tolist()},
            {"bufferView": nv, "componentType": 5126, "count": len(V), "type": "VEC3"},
            {"bufferView": iv, "componentType": 5125, "count": len(idx), "type": "SCALAR"},
        ]
        a = len(accessors)
        mat = {"pbrMetallicRoughness": {"baseColorFactor": [*rgb, 1.0],
                                        "metallicFactor": 0.1, "roughnessFactor": 0.6}}
        materials.append(mat)
        meshes.append({"primitives": [{"attributes": {"POSITION": a - 3, "NORMAL": a - 2},
                                       "indices": a - 1, "material": i}]})
        tris_total += len(T)

    gltf = {"asset": {"version": "2.0"}, "scene": 0,
            "scenes": [{"nodes": list(range(len(meshes)))}],
            "nodes": [{"mesh": i, "name": f"{tag}:{i}"} for i, (tag, _) in enumerate(order)],
            "meshes": meshes, "materials": materials, "accessors": accessors,
            "bufferViews": views, "buffers": [{"byteLength": len(bin_)}]}
    j = json.dumps(gltf, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    bin_ += b"\0" * (-len(bin_) % 4)
    glb = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(bin_))
    glb += struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(bin_), 0x004E4942) + bin_
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "device.glb").write_bytes(glb)
    print(f"solids kept {kept} dropped {dropped} | meshes {len(meshes)} | triangles {tris_total:,} "
          f"| {len(glb) / 1e6:.1f} MB")


INDEX_HTML = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Radar device: 3D view</title>
<style>html{text-transform:lowercase}:root{--text:#111;--muted:#555;--font:"Segoe UI",system-ui,sans-serif}
html,body{margin:0;height:100%;overflow:hidden;background:#ecebe8;font-family:var(--font);color:var(--text)}
#nav{position:fixed;left:0;right:0;top:0;z-index:2;box-sizing:border-box;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:6px 28px;padding:12px 24px;background:#fff;border-bottom:1px solid #e5e5e5;font-size:14px;line-height:1.5}
#nav a{color:var(--muted);text-decoration:underline var(--muted);text-decoration-thickness:1px;text-underline-offset:.25em;cursor:pointer}
#nav a:hover{color:var(--text);text-decoration-color:var(--text)}
#nav a.wm{color:var(--text);text-decoration:none;font-weight:400;cursor:default}
#nav .links{display:flex;flex-wrap:wrap;gap:4px 20px}
#nav a[aria-pressed="true"]{color:var(--text);text-decoration-color:var(--text);font-weight:600}
#nav a:focus-visible{outline:2px solid;outline-offset:4px}
canvas{position:fixed;left:0;display:block}
#h{position:fixed;left:0;top:0;display:none;pointer-events:none;background:#20232ae6;color:#fff;font-size:12.5px;padding:4px 9px;border-radius:5px;white-space:nowrap;z-index:3}</style>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js","three/addons/":"https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/"}}</script>
</head><body>
<header id="nav"><a class="wm" tabindex="-1">heartbeat scanner</a><nav class="links">
<a id="bLid" role="button" tabindex="0" aria-pressed="true">lid</a><a id="bBody" role="button" tabindex="0" aria-pressed="true">body</a><a id="bX" role="button" tabindex="0" aria-pressed="false">see-through</a><a id="bIn" role="button" tabindex="0" aria-pressed="true">electronics</a><a id="bOpt" role="button" tabindex="0" aria-pressed="true">ld2410b</a><a href="../../docs/guide.html#build-0">build tutorial</a></nav></header>
<div id="h"></div>
<script type="module">
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {PRINTED, plaMaterial, liveScreen, isPanelFrame, panelFrameMaterial, whiteHardware, setSeeThrough} from '../../docs/look.js?v=7';
import {makeRoom} from '../../docs/room.js?v=7';
const nav = document.getElementById('nav'), navH = () => nav.offsetHeight, vh = () => innerHeight - navH();
const r = new THREE.WebGLRenderer({antialias:true, powerPreference:'high-performance'});
r.setPixelRatio(Math.min(devicePixelRatio, 1.5)); r.setSize(innerWidth, vh());
r.domElement.style.top = navH() + 'px';
document.body.appendChild(r.domElement);
const scene = new THREE.Scene();   // room, lights and shadows come from room.js once the model size is known
const cam = new THREE.PerspectiveCamera(40, innerWidth/vh(), 1, 8000);
const c = new OrbitControls(cam, r.domElement); c.enableDamping = true; 
let dirty = true, onFrame = () => {}, room = null; c.addEventListener('change', () => dirty = true);
// friendly names for the hover label (mesh names are "tag:index"; wires and merged groups are told apart by colour)
const WIRE = (r, g, b) => r > .8 && g > .8 && b > .8 ? 'Connector plug' : r > .8 && g < .3 ? '5V wire' : g > .8 && r < .3 && b < .3 ? 'RX wire' : r > .8 && g > .8 ? 'TX wire'
  : r < .15 && g < .15 && b < .15 ? 'GND wire' : r > .8 && g > .5 && b < .3 ? 'SDA wire' : b > .8 && r < .3 ? 'SCL wire' : 'Wire';
const NAMES = {lid:'Lid', body:'Body', head:'Radar head', tray:'Board tray', btncap:'On/off button', btnbezel:'On/off button', btnbody:'On/off button',
  btnnut:'On/off button', btnled:'On/off button', insert:'Heat-set insert', lidscrew:'Screw', bscrew:'Screw', bank:'Power bank', usbcable:'USB cable',
  board:'Screen board (Waveshare ESP32-S3 4.3")', radar:'HLK-LD2450 radar'};
function friendly(o) {
  const t = (o.name.match(/^[a-z]+/) || [''])[0], col = o.material.color;
  if (t === 'radartwo') return col.b > .5 && col.r < .3 ? 'HLK-LD2410B radar' : 'SC16IS750 I2C-UART bridge';
  if (t === 'radarwires' || t === 'radartwowires') return WIRE(col.r, col.g, col.b);
  if (t === 'btnwires') return col.r > .9 && col.g > .9 ? 'Button wire' : col.r > .5 && col.g > .5 ? 'AO3401A power switch' : WIRE(col.r, col.g, col.b);
  return NAMES[t] || '';
}
new GLTFLoader().load('device.glb', g => {
  g.scene.traverse(o => { if (o.isMesh) { o.matrixAutoUpdate = false; o.updateMatrix();
    if (PRINTED.has((o.name.match(/^[a-z]+/) || [''])[0])) { o.material = plaMaterial(); o.castShadow = true; o.receiveShadow = true; }   // black PETG, 0.2 mm layers
    else { if (isPanelFrame(o)) o.material = panelFrameMaterial(); else whiteHardware(o); o.castShadow = true; } } });   // black panel edge; white button cap / screws
  scene.add(g.scene);
  // live screen: the LVGL display emulator in a hidden iframe (CAD screen face at x 0, y -2.4, z 4.86)
  const live = liveScreen('../../../display/sim/web/index.html?bare=1&sensor=both');
  const screen = new THREE.Mesh(new THREE.PlaneGeometry(95.0, 54.0), new THREE.MeshBasicMaterial({map: live.tex, toneMapped: false}));
  screen.rotation.x = -Math.PI / 2; screen.position.set(0, 4.86, 2.4); screen.visible = false; scene.add(screen);
  onFrame = () => { screen.visible = live.draw(1); if (screen.visible) dirty = true; };
  const b = new THREE.Box3().setFromObject(g.scene), ctr = b.getCenter(new THREE.Vector3());
  const R = b.getSize(new THREE.Vector3()).length();
  room = makeRoom(THREE, scene, r, {center: ctr, size: R, floorY: b.min.y, dims: [b.max.x - b.min.x, b.max.z - b.min.z]});
  g.scene.traverse(o => { if (o.isMesh) o.castShadow = true; });
  const qc = (new URLSearchParams(location.search).get('cam') || '').split(',').map(Number);   // cam=x,y,z,tx,ty,tz (viewer)
  c.target.copy(ctr); cam.position.copy(ctr).add(new THREE.Vector3(-0.55, 0.75, 0.85).multiplyScalar(R*0.8));
  if (qc.length === 6) { cam.position.set(qc[0], qc[1], qc[2]); c.target.set(qc[3], qc[4], qc[5]); }
  c.update(); dirty = true;
  const grp = o => (o.name.match(/^[a-z]+/) || [''])[0], shell = ['lid','body','head'];
  const meshes = []; g.scene.traverse(o => { if (o.isMesh) meshes.push(o); });
  const of = n => meshes.filter(o => grp(o) === n), inner = meshes.filter(o => !shell.includes(grp(o)));
  const tog = (id, f) => { const b = document.getElementById(id), flip = () => { const on = b.getAttribute('aria-pressed') !== 'true'; b.setAttribute('aria-pressed', on); f(on); dirty = true; };
    b.onclick = flip; b.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); flip(); } }; };
  tog('bLid', on => of('lid').forEach(o => o.visible = on));
  tog('bBody', on => [...of('body'), ...of('head')].forEach(o => o.visible = on));
  tog('bIn', on => { inner.forEach(o => o.visible = on); screen.material.visible = on; });
  tog('bOpt', on => [...of('radartwo'), ...of('radartwowires')].forEach(o => o.visible = on));
  const GHOST = new Set([...shell, 'tray', 'btncap', 'btnbezel', 'btnbody', 'btnnut', 'lidscrew', 'bscrew', 'insert']);
  tog('bX', on => setSeeThrough(meshes.filter(o => GHOST.has(grp(o))), on));   // only the electronics stay solid
  if (new URLSearchParams(location.search).has('see')) document.getElementById('bX').click();
  // hover label: name of the part under the cursor (?hover=x,y simulates the pointer for screenshots)
  const tip = document.getElementById('h'), ray = new THREE.Raycaster(), pt = new THREE.Vector2();
  const hover = (x, y) => {
    cam.updateMatrixWorld(); scene.updateMatrixWorld(true);
    pt.set(x / innerWidth * 2 - 1, -((y - navH()) / vh()) * 2 + 1); ray.setFromCamera(pt, cam);
    const hits = ray.intersectObjects([...meshes.filter(o => o.visible && o.material.opacity > 0.5), ...(screen.visible ? [screen] : [])], false);
    // flush parts (screw heads, button cap) sit within ~2 mm of the lid surface: prefer them over the shell
    const hit = hits.find(h => h.distance < (hits[0]?.distance ?? 0) + 1.5 && !shell.includes(grp(h.object)) && h.object !== screen) || hits[0];
    const nm = hit ? (hit.object === screen ? 'Screen board (Waveshare ESP32-S3 4.3")' : friendly(hit.object)) : '';
    if (!nm) { tip.style.display = 'none'; return; }
    tip.textContent = nm; tip.style.display = 'block';
    tip.style.left = Math.min(x + 14, innerWidth - tip.offsetWidth - 8) + 'px'; tip.style.top = Math.min(y + 18, innerHeight - 30) + 'px';
  };
  r.domElement.addEventListener('pointermove', e => hover(e.clientX, e.clientY));
  r.domElement.addEventListener('pointerleave', () => tip.style.display = 'none');
  const hq = (new URLSearchParams(location.search).get('hover') || '').split(',').map(Number);
  const hp = new URLSearchParams(location.search).get('hoverpart');   // debug: hover points on a part group until its label shows
  if (hp) setTimeout(() => { const m = of(hp)[0]; if (!m) return; const P = m.geometry.attributes.position; let top = -1e9;
    for (let i = 0; i < P.count; i++) top = Math.max(top, P.getY(i));
    cam.updateMatrixWorld(); const v = new THREE.Vector3();
    for (let i = 0; i < P.count; i += 3) { if (P.getY(i) < top - 1.5) continue;
      v.fromBufferAttribute(P, i).applyMatrix4(m.matrixWorld).project(cam);
      hover((v.x + 1) / 2 * innerWidth, navH() + (1 - v.y) / 2 * vh()); if (tip.style.display === 'block' && tip.textContent === friendly(m)) break; } }, 500);
  if (hq.length === 2 && hq.every(Number.isFinite)) setTimeout(() => hover(hq[0], hq[1]), 400);
});
addEventListener('resize', () => { cam.aspect = innerWidth/vh(); cam.updateProjectionMatrix();
  r.setSize(innerWidth, vh()); r.domElement.style.top = navH() + 'px'; dirty = true; });
(function loop(){ requestAnimationFrame(loop); onFrame(); if (c.update()) dirty = true;
  if (room) { room.clampCamera(cam, c); room.update(cam); }
  if (dirty) { r.render(scene, cam); dirty = false; } })();
</script></body></html>
"""

if __name__ == "__main__":
    import sys
    OUT.mkdir(parents=True, exist_ok=True)
    if "--html-only" not in sys.argv:
        main()
    write_index()
