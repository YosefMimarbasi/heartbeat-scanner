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
<style>html,body{margin:0;height:100%;overflow:hidden;background:#1e1f24;font-family:sans-serif;color:#ddd}
#k{position:fixed;left:12px;bottom:10px;font-size:13px;line-height:1.6;background:#0009;padding:8px 12px;border-radius:6px}
#t{position:fixed;left:12px;top:10px;display:flex;gap:6px}#t select{background:#2c2f37;color:#ddd;border:1px solid #555;border-radius:5px;padding:5px}#t button{background:#2c2f37;color:#ddd;border:1px solid #555;border-radius:5px;padding:6px 10px;cursor:pointer}#t button.on{background:#3d6fd6;border-color:#3d6fd6}
#s{position:fixed;right:12px;top:10px;font-size:12px;opacity:.7}
i{display:inline-block;width:11px;height:11px;margin-right:6px;border-radius:2px}</style>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js","three/addons/":"https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/"}}</script>
</head><body>
<div id="k"><b>Drag</b> rotate · <b>Scroll</b> zoom · <b>Right-drag</b> pan<br>
<i style="background:#111;border:1px solid #555"></i>Lid, body, radar head, tray (black PETG) &nbsp;<i style="background:#ccc"></i>On/off button<br><i style="background:#0d4099"></i>Screen board &nbsp;<i style="background:#0000cd"></i>HLK-LD2450 radar &nbsp;<i style="background:#333"></i>Power bank<br><i style="background:#00008b"></i>HLK-LD2410B radar + <i style="background:#a020f0"></i>SC16IS750 I2C-UART bridge (left grip)<br>
<i style="background:#eee"></i>PH2.0 plugs &nbsp;<i style="background:#4d4d4d"></i>USB cable &nbsp;<i style="background:red"></i>5V
<i style="background:#000;border:1px solid #888"></i>GND <i style="background:yellow"></i>TX→GPIO6 <i style="background:#0a0"></i>RX→10k→3V3</div>
<div id="t"><button id="bLid" class="on">Lid</button><button id="bBody" class="on">Body</button><button id="bX">See-through</button><button id="bIn" class="on">Electronics</button><button id="bOpt" class="on">LD2410B</button>
<select id="radarSensor" title="Radar sensor shown on the screen" disabled><option value="1">LD2450</option><option value="2">LD2410B</option><option value="3">Both</option></select><select id="radarScn" title="Simulated scenario" disabled></select></div>
<div id="s">loading…</div>
<script type="module">
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {PRINTED, plaMaterial, liveScreen, isPanelFrame, panelFrameMaterial} from '../../docs/look.js';
const r = new THREE.WebGLRenderer({antialias:true, powerPreference:'high-performance'});
r.setPixelRatio(Math.min(devicePixelRatio, 1.5)); r.setSize(innerWidth, innerHeight);
document.body.appendChild(r.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color(0x1e1f24);
const cam = new THREE.PerspectiveCamera(40, innerWidth/innerHeight, 1, 5000);
scene.add(new THREE.HemisphereLight(0xffffff, 0x404050, 2.2));
const d = new THREE.DirectionalLight(0xffffff, 1.6); d.position.set(150, 250, 200); scene.add(d);
const c = new OrbitControls(cam, r.domElement); c.enableDamping = true;
let dirty = true, onFrame = () => {}; c.addEventListener('change', () => dirty = true);
new GLTFLoader().load('device.glb', g => {
  g.scene.traverse(o => { if (o.isMesh) { o.matrixAutoUpdate = false; o.updateMatrix();
    if (PRINTED.has((o.name.match(/^[a-z]+/) || [''])[0])) o.material = plaMaterial();   // black PETG, 0.2 mm layers
    else if (isPanelFrame(o)) o.material = panelFrameMaterial(); } });   // black panel edge
  scene.add(g.scene);
  // live screen: the LVGL display emulator in a hidden iframe (CAD screen face at x 0, y -2.4, z 4.86)
  const live = liveScreen('../../../display/sim/web/index.html?bare=1&sensor=both');
  const screen = new THREE.Mesh(new THREE.PlaneGeometry(95.0, 54.0), new THREE.MeshBasicMaterial({map: live.tex, toneMapped: false}));
  screen.rotation.x = -Math.PI / 2; screen.position.set(0, 4.86, 2.4); screen.visible = false; scene.add(screen);
  onFrame = () => { screen.visible = live.draw(1); if (screen.visible) dirty = true; };
  const b = new THREE.Box3().setFromObject(g.scene), ctr = b.getCenter(new THREE.Vector3());
  const R = b.getSize(new THREE.Vector3()).length();
  const qc = (new URLSearchParams(location.search).get('cam') || '').split(',').map(Number);   // cam=x,y,z,tx,ty,tz (viewer)
  c.target.copy(ctr); cam.position.copy(ctr).add(new THREE.Vector3(-0.55, 0.75, 0.85).multiplyScalar(R*0.8));
  if (qc.length === 6) { cam.position.set(qc[0], qc[1], qc[2]); c.target.set(qc[3], qc[4], qc[5]); }
  c.update(); dirty = true;
  const grp = o => (o.name.match(/^[a-z]+/) || [''])[0], shell = ['lid','body','head'];
  const meshes = []; g.scene.traverse(o => { if (o.isMesh) meshes.push(o); });
  const of = n => meshes.filter(o => grp(o) === n), inner = meshes.filter(o => !shell.includes(grp(o)));
  const tog = (id, f) => { const b = document.getElementById(id); b.onclick = () => { b.classList.toggle('on'); f(b.classList.contains('on')); dirty = true; }; };
  tog('bLid', on => of('lid').forEach(o => o.visible = on));
  tog('bBody', on => [...of('body'), ...of('head')].forEach(o => o.visible = on));
  tog('bIn', on => { inner.forEach(o => o.visible = on); screen.material.visible = on; });
  tog('bOpt', on => [...of('radartwo'), ...of('radartwowires')].forEach(o => o.visible = on));
  tog('bX', on => shell.forEach(n => of(n).forEach(o => { o.material.transparent = on; o.material.opacity = on ? 0.25 : 1; o.material.depthWrite = !on; })));
  let tri = 0; g.scene.traverse(o => { if (o.isMesh) tri += o.geometry.index.count/3; });
  document.getElementById('s').textContent = `${Math.round(tri/1000)}k triangles`;
});
addEventListener('resize', () => { cam.aspect = innerWidth/innerHeight; cam.updateProjectionMatrix();
  r.setSize(innerWidth, innerHeight); dirty = true; });
(function loop(){ requestAnimationFrame(loop); onFrame(); if (c.update()) dirty = true;
  if (dirty) { r.render(scene, cam); dirty = false; } })();
</script></body></html>
"""

if __name__ == "__main__":
    import sys
    OUT.mkdir(parents=True, exist_ok=True)
    if "--html-only" not in sys.argv:
        main()
    write_index()
