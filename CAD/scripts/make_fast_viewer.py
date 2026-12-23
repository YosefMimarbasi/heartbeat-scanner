"""Fast viewer: merge the whole device into one mesh per color and write a compact GLB.

Run: C:/Users/ymima/tools/cadvenv/Scripts/python.exe make_fast_viewer.py
Writes CAD/viewer/fast/device.glb + index.html (plain three.js, no shadows).
"""

import json
import struct
from pathlib import Path

import numpy as np

from make_assembly import build, build_optional
from make_viewer import board_colored

OUT = Path(__file__).resolve().parent.parent / "viewer" / "fast"
TOL, ANG = 0.15, 0.6     # tessellation: chord error (mm) and angle (rad)
HOUSING = {"body": (0.16, 0.18, 0.21), "lid": (0.30, 0.33, 0.38), "tray": (0.93, 0.55, 0.18),
           "head": (0.22, 0.24, 0.28)}   # radar head: same PETG as the body, a shade lighter to tell them apart
BUTTON = {"btnbezel": (0.78, 0.79, 0.82), "btncap": (0.86, 0.87, 0.9), "btnled": (0.1, 0.9, 0.4),
          "btnbody": (0.6, 0.62, 0.66), "btnnut": (0.7, 0.71, 0.74)}
HARDWARE = {"insert": (0.80, 0.62, 0.25), "lidscrew": (0.55, 0.57, 0.6), "bscrew": (0.45, 0.47, 0.5)}
MIN_DIAG = 1.6           # drop solids smaller than this bounding-box diagonal (0402/0603 passives)


def tag_of(name):
    """Top-level assembly name -> part group used by the viewer and assembly guide."""
    n = name.lower()
    if n.startswith("opt"):
        return "opt"                        # optional LD2410B set, drawn see-through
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


def main():
    import cadquery as cq
    asm = build()
    asm.add(board_colored(), name="board")
    asm.add(build_optional(), name="opt")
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
        mat = {"pbrMetallicRoughness": {"baseColorFactor": [*rgb, 0.35 if tag == "opt" else 1.0],
                                        "metallicFactor": 0.1, "roughnessFactor": 0.6}}
        if tag == "opt":
            mat["alphaMode"] = "BLEND"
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


if __name__ == "__main__":
    main()
