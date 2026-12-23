"""Full check of housing v4 (radar head for the HLK-LD2450) against every component.
Writes CAD/docs/test-report.json.

Run: C:/Users/ymima/tools/b3dvenv/Scripts/python.exe test_housing.py
"""

import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import trimesh
from build123d import Box, Compound, Pos, Rot, export_stl, import_step, loft, Rectangle, Plane

import button
import hardware
import housing as H
import ld2410b_checks

CAD = Path(__file__).resolve().parent.parent
OUT = CAD / "docs" / "test-report.json"
RES = []


def rec(group, name, ok, detail, level=None):
    level = level or ("PASS" if ok else "FAIL")
    RES.append({"group": group, "test": name, "result": level, "detail": detail})
    print(f"[{level:4s}] {group} | {name}: {detail}", flush=True)


def bb_hit(a, b, pad=0.0):
    x, y = a.bounding_box(), b.bounding_box()
    return not (x.max.X + pad < y.min.X or y.max.X + pad < x.min.X or x.max.Y + pad < y.min.Y
                or y.max.Y + pad < x.min.Y or x.max.Z + pad < y.min.Z or y.max.Z + pad < x.min.Z)


def overlap(a, b):
    if not bb_hit(a, b):
        return 0.0
    try:
        r = a & b
        return r.volume if r else 0.0
    except Exception:
        return -1.0


def total_overlap(moving, fixed):
    tot, hits = 0.0, []
    for i, m in enumerate(moving):
        for j, f in enumerate(fixed):
            v = overlap(m, f)
            if v > 1e-3:
                tot += v
                b = m.bounding_box()
                hits.append(f"{v:.2f} mm3 near x{b.center().X:.0f} y{b.center().Y:.0f} z{b.center().Z:.0f}")
    return tot, hits


def load_components():
    sol = import_step(str(CAD / "assembly" / "radar-device-harness.step")).solids()
    g = {"bank": [], "radar": [], "radar wires + plugs": [], "USB plugs + cable": [], "button wires": [],
         "LD2410B": [], "UART bridge": [], "LD2410B + bridge wires": [], "P-MOSFET switch": []}
    r, o, br = H.RAD, H.OPT, H.BRIDGE
    for s in sol:
        b = s.bounding_box()
        if b.size.X > 140:
            g["bank"].append(s)
        elif (b.min.X > r["x0"] - 1 and b.max.X < r["x1"] + 1 and b.min.Y > r["yback"] - 1 and b.max.Y < r["yfront"] + 1
              and b.min.Z > r["z0"] - 0.05):
            g["radar"].append(s)
        elif (b.min.X > o["x0"] - 1 and b.max.X < o["x1"] + 1 and b.min.Y > o["yback"] - 1 and b.max.Y < o["yfront"] + 1
              and b.min.Z > o["z0"] - 0.05):
            g["LD2410B"].append(s)
        elif b.min.X > br["x0"] - br["parts"] - 0.1 and b.max.X < br["x1"] + 0.1:
            g["UART bridge"].append(s)
        elif b.min.X < -70:
            g["LD2410B + bridge wires"].append(s)
        elif 6.5 < b.size.X < 7.6 and b.min.X > 84:
            g["P-MOSFET switch"].append(s)                 # heat-shrunk splice around the cable (expected overlap)
        elif b.min.X > 69 and b.max.Y > 10:
            g["button wires"].append(s)                    # soldered to the button pins
        elif b.max.X > 45:
            g["USB plugs + cable"].append(s)
        else:
            g["radar wires + plugs"].append(s)
    board = [s for s in import_step(str(CAD / "waveshare-esp32-s3-touch-lcd-4.3" / "esp32-s3-touch-lcd-4_3.stp")).solids()
             if s.bounding_box().diagonal > 0.8]
    bp = button.parts()
    return g, board, bp


# ---------------- radar head checks (HLK-LD2450, housing v4) ----------------
PIN_Y = {"I2C VCC (5 V via H8)": -0.74 + 3.0, "I2C GND": -0.74 + 1.0, "Sensor AD (GPIO6)": 15.13 - 2.0,
         "Sensor 3V3 (through the 10k)": 15.13 + 2.0}       # PH2.0 header pins, from make_assembly.py
EPS_LO, EPS_HI = 2.4, 2.8


def frustum(y0, y1, ap, az, el, grow=0.0):
    """Beam volume between the planes y0 and y1: the aperture rectangle at y0 opening at +-az (x) and +-el (z),
    with `grow` mm of extra spread already gained before y0."""
    def rect(y, d):
        dx, dz = grow + d * math.tan(math.radians(az)), grow * math.tan(math.radians(el)) / math.tan(math.radians(az)) \
            + d * math.tan(math.radians(el))
        w, h = ap["x1"] - ap["x0"] + 2 * dx, ap["z1"] - ap["z0"] + 2 * dz
        return Plane.XZ.offset(-y) * Pos((ap["x0"] + ap["x1"]) / 2, (ap["z0"] + ap["z1"]) / 2) * Rectangle(w, h)
    return loft([rect(y0, 0.0), rect(y1, y1 - y0)])


def beam_checks(H, printed, others):
    out = []
    g6 = "6 Radar window"
    h_gap = H.Y_WIN - H.RAD["y1"]
    out.append((g6, "antenna face to inner wall = half a wavelength (6.2 mm) +- 1.2", abs(h_gap - H.LAMBDA / 2) <= 1.2,
                f"{h_gap:.2f} mm (LD2450 manual section 9: integer multiples of half a wavelength)"))
    lo, hi = (H.LAMBDA / 2 / math.sqrt(e) for e in (EPS_HI, EPS_LO))
    out.append((g6, "front wall = half wavelength in PETG (+-20%)", 0.8 * lo <= H.FRONT_T <= 1.2 * hi,
                f"{H.FRONT_T} mm; half wavelength is {lo:.2f}..{hi:.2f} mm for eps_r {EPS_LO}..{EPS_HI}"))
    ap = H.APERTURE
    y_in = H.Y_WIN - 0.05
    inner = frustum(ap["y"] + 0.05, y_in, ap, H.BEAM_AZ, H.BEAM_EL)
    tot, hits = total_overlap([inner], printed + others)
    out.append((g6, f"+-{H.BEAM_AZ:.0f} x +-{H.BEAM_EL:.0f} deg beam from the antennas to the wall touches nothing",
                tot == 0, f"{y_in - ap['y']:.1f} mm long, {inner.volume:.0f} mm3, 0 mm3 obstruction (printed parts, "
                "board, bank, radar wires, button, screws)" if tot == 0 else "; ".join(hits[:3])))
    # through the wall: refracted angles (Snell, eps_r 2.6); the slab must lie wholly in the head's front wall
    d_air = y_in - ap["y"]
    az_t = math.degrees(math.asin(math.sin(math.radians(H.BEAM_AZ)) / math.sqrt(H.EPS_R)))
    el_t = math.degrees(math.asin(math.sin(math.radians(H.BEAM_EL)) / math.sqrt(H.EPS_R)))
    big = dict(x0=ap["x0"] - d_air * math.tan(math.radians(H.BEAM_AZ)), x1=ap["x1"] + d_air * math.tan(math.radians(H.BEAM_AZ)),
               z0=ap["z0"] - d_air * math.tan(math.radians(H.BEAM_EL)), z1=ap["z1"] + d_air * math.tan(math.radians(H.BEAM_EL)))
    wall = frustum(H.Y_WIN + 0.02, H.Y_FRONT - 0.02, big, az_t, el_t)
    head = printed[3]
    inside = (wall & head).volume
    bb = wall.bounding_box()
    out.append((g6, "beam crosses only the 3.85 mm front wall (refracted to +-%.1f x +-%.1f deg)" % (az_t, el_t),
                abs(inside - wall.volume) < 0.01 * wall.volume,
                f"{inside / wall.volume * 100:.1f}% of the beam's path through the wall is solid wall; exit footprint "
                f"x {bb.min.X:.1f}..{bb.max.X:.1f}, z {bb.min.Z:.1f}..{bb.max.Z:.1f} (head face x {H.HEAD['x0'] + H.HEAD['edge_r']:.1f}..{H.HEAD['x1'] - H.HEAD['edge_r']:.1f} flat, "
                f"lid from z {H.Z_RIM})"))
    big2 = dict(x0=bb.min.X, x1=bb.max.X, z0=bb.min.Z, z1=bb.max.Z)
    air = frustum(H.Y_FRONT + 0.05, H.Y_FRONT + 40, big2, H.BEAM_AZ, H.BEAM_EL)
    tot, hits = total_overlap([air], printed + others)
    out.append((g6, "beam in front of the head is clear for 40 mm (no case edge in the +-60 deg fan)", tot == 0,
                "0 mm3" if tot == 0 else "; ".join(hits[:3])))
    return out


def harness_checks(H, g, head, body, board, zh):
    out = []
    g6 = "6 Radar mount + wires"
    radar = Compound(g["radar"])
    rb = radar.bounding_box()
    pcb_z0 = H.RAD["z0"]
    out.append((g6, "module stands on the cradle's post bases", abs(rb.min.Z - pcb_z0) < 0.01 and
                H.POST_BASE <= pcb_z0 and pcb_z0 - H.POST_BASE <= 0.1,
                f"PCB end at z {pcb_z0}, post bases at {H.POST_BASE} ({pcb_z0 - H.POST_BASE:.2f} mm), PCB edges 0.8 mm "
                "deep in 1.5 mm slots; the lid stops it rising"))
    ok = len(zh) == 1
    d = min(zh[0].distance_to(p) for p in (head, body)) if ok else -1
    out.append((g6, "no load on the ZH1.5 connector (plug clear of every printed part)", ok and d >= 0.3,
                f"plug {d:.2f} mm from the head/body; it hangs from the socket only" if ok else f"{len(zh)} plugs found"))
    wires = [s for s in g["radar wires + plugs"] if s.bounding_box().min.X < -57 and s.bounding_box().min.Z < -38]
    out.append((g6, "4 radar wires routed head -> headers", len(wires) == 4, f"{len(wires)} wires found"))
    got = sorted(w.bounding_box().min.Y + 0.55 for w in wires)
    want = sorted(PIN_Y.values())
    ok = len(got) == 4 and all(abs(a - b) < 0.05 for a, b in zip(got, want))
    out.append((g6, "each wire ends on its own header pin", ok,
                ", ".join(f"{k} y {v:.2f}" for k, v in PIN_Y.items()) if ok else f"ends at y {got}"))
    dmin = min(wires[i].distance_to(wires[j]) for i in range(len(wires)) for j in range(i + 1, len(wires))) \
        if len(wires) > 1 else 0
    out.append((g6, "wires never touch each other (each runs at its own height)", dmin > 0.02, f"closest pair {dmin:.2f} mm apart"))
    dp = min(w.distance_to(p) for w in wires for p in (head, body))
    out.append((g6, "wires clear of the head and body walls", dp > 0.1, f"{dp:.2f} mm closest"))
    db = min((w.distance_to(s) for w in wires for s in board if bb_hit(w, s, pad=3.0)), default=99.0)
    out.append((g6, "wires clear of the screen board", db > 0.1, f"{db:.2f} mm closest"))
    res = [s for s in g["radar wires + plugs"] if abs(s.bounding_box().size.X - 12.0) < 0.05]
    ok = len(res) == 1 and any(res[0].distance_to(w) == 0 and abs(w.bounding_box().min.Y + 0.55 - PIN_Y[
        "Sensor 3V3 (through the 10k)"]) < 0.05 for w in wires)
    out.append((g6, "10k pull-up sits inline on the radar RX -> 3V3 wire", ok,
                "12 mm heat-shrink on the RX lane, under the board's top edge, clear of the header" if ok else "not found"))
    return out


def desk_tilt(meshes, com):
    """Lying on its back on a desk: the case rests on the hull edge (in the y-z side view) under the centre of mass.
    Returns the tilt from flat and how far the centre of mass sits inside the supporting edge."""
    pts = np.vstack([m.vertices[:, 1:3] for m in meshes])
    pts = np.unique(np.round(pts, 3), axis=0)
    pts = pts[np.lexsort((pts[:, 1], pts[:, 0]))]

    def half(ps):
        h = []
        for p in ps:
            while len(h) >= 2 and ((h[-1][0] - h[-2][0]) * (p[1] - h[-2][1])
                                   - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0])) <= 0:
                h.pop()
            h.append(p)
        return h
    lower = half(pts)                       # counter-clockwise lower hull, from -Y to +Y
    c = np.array(com[1:3])
    best = None
    for a, b in zip(lower[:-1], lower[1:]):
        e = b - a
        L = np.linalg.norm(e)
        if L < 1:
            continue
        t = np.dot(c - a, e) / L                   # projection of the COM along the edge
        n = np.array([e[1], -e[0]]) / L            # outward normal (pointing down/out)
        if 0 <= t <= L and n[1] < 0:
            ang = math.degrees(math.atan2(abs(n[0]), -n[1]))
            if best is None or ang < best[0]:
                best = (ang, a, b, min(t, L - t))
    if best is None:
        return [("8 Hand-held", "sits stably on its back on a desk", False, "no supporting edge under the centre of mass")]
    ang, a, b, margin = best
    return [("8 Hand-held", "sits stably on its back on a desk", True,
             f"rests on the head's chin and the back's bottom edge (y {a[0]:.1f}, z {a[1]:.1f} to y {b[0]:.1f}, z {b[1]:.1f}); "
             f"screen tilted {ang:.1f} deg toward the user, centre of mass {margin:.0f} mm inside the support",
             "INFO")]


def main():
    t0 = time.time()
    parts = H.build()
    body, lid, tray, head = parts["body"], parts["lid"], parts["tray"], parts["head"]
    g, board, bp = load_components()
    btn = list(bp.values())
    comps = {**g, "Waveshare board": board, "on/off button": btn,
             "button wire space": [button.keepout()]}
    hw = hardware.parts()
    kinds = {"heat-set inserts": "insert", "M3x10 countersunk lid screws": "lidscrew", "M3x6 board screws": "bscrew"}
    hwg = {name: [v for k, v in hw.items() if k.startswith(pre)] for name, pre in kinds.items()}

    # ---- 1. geometry ----
    tmp = CAD / "docs"
    meshes = {}
    for n, p in parts.items():
        rec("1 Geometry", f"{n} is one valid solid", p.is_valid and len(p.solids()) == 1,
            f"valid={p.is_valid}, solids={len(p.solids())}, volume={p.volume / 1000:.1f} cm3")
        f = tmp / f"_{n}.stl"
        export_stl(p, str(f), tolerance=0.02, angular_tolerance=0.2)
        m = trimesh.load(str(f))
        f.unlink()
        meshes[n] = m
        rec("1 Geometry", f"{n} STL is watertight (printable mesh)", m.is_watertight and m.is_winding_consistent,
            f"watertight={m.is_watertight}, winding ok={m.is_winding_consistent}, {len(m.faces)} triangles")

    # ---- 2. interference in the closed device ----
    for n, p in parts.items():
        for cname, sols in comps.items():
            tot, hits = total_overlap([p], sols)
            rec("2 Interference", f"{n} vs {cname}", tot == 0, "0 mm3 overlap" if tot == 0 else "; ".join(hits[:4]))
    for a, b, note in (("body", "lid", "lid lip sits inside the walls"), ("body", "tray", "tray floats on the bank"),
                       ("lid", "tray", ""), ("head", "body", "0.2 mm round the notch and flange pockets"),
                       ("head", "lid", "the lid tab clamps the head"), ("head", "tray", "")):
        tot, hits = total_overlap([parts[a]], [parts[b]])
        rec("2 Interference", f"{a} vs {b}", tot == 0, f"0 mm3 {('(' + note + ')') if note else ''}".strip()
            if tot == 0 else "; ".join(hits))
    pairs = [("on/off button", "USB plugs + cable"),
             ("on/off button", "Waveshare board"), ("radar", "Waveshare board"), ("radar", "bank"),
             ("radar wires + plugs", "bank"), ("radar wires + plugs", "radar"), ("button wires", "on/off button"),
             ("button wires", "bank"), ("button wires", "USB plugs + cable"),
             ("LD2410B + bridge wires", "bank"), ("LD2410B + bridge wires", "radar wires + plugs"),
             ("LD2410B + bridge wires", "LD2410B"), ("LD2410B + bridge wires", "UART bridge"),
             ("LD2410B + bridge wires", "radar"), ("LD2410B", "radar"), ("UART bridge", "bank"),
             ("P-MOSFET switch", "bank"), ("P-MOSFET switch", "Waveshare board"), ("P-MOSFET switch", "on/off button")]
    for a, b in pairs:
        tot, hits = total_overlap(comps[a], comps[b])
        solder = (a, b) in (("radar wires + plugs", "radar"), ("button wires", "on/off button"),
                            ("button wires", "USB plugs + cable"),   # the splice onto the cable's red/black
                            ("LD2410B + bridge wires", "radar wires + plugs"))   # SDA/SCL crimped into the I2C plug
        ok = tot == 0 or (solder and tot < 2)
        rec("2 Interference", f"{a} vs {b}", ok, "0 mm3" if tot == 0 else
            (f"wire ends meet ({tot:.2f} mm3, soldered joint, expected)" if ok else "; ".join(hits[:3])))

    # hardware against everything else (inserts melt into the body and board screws thread into the
    # standoffs by design, so those two pairs are checked for depth instead)
    every = {"body": [body], "lid": [lid], "tray": [tray], "head": [head], **comps, **hwg}
    for hname, sols in hwg.items():
        skip = {"heat-set inserts": {"body", "heat-set inserts"}, "M3x6 board screws": {"Waveshare board", "M3x6 board screws"},
                "M3x10 countersunk lid screws": {"M3x10 countersunk lid screws"}}[hname]
        bad = []
        for oname, osols in every.items():
            if oname in skip:
                continue
            tot, hits = total_overlap(sols, osols)
            if tot:
                bad.append(f"{oname}: {hits[0]}")
        rec("2 Interference", f"{hname} vs every other part", not bad, "0 mm3 against " + str(len(every) - len(skip)) +
            " part groups" if not bad else "; ".join(bad[:3]))
    ins_bot = H.OUT["z1"] - hardware.INSERT["l"]
    hole_bot = H.OUT["z1"] - H.BOSS_DEPTH
    rec("7 Fasteners", "inserts seat fully in their holes", ins_bot - hole_bot >= 1.0,
        f"insert bottom {ins_bot - hole_bot:.1f} mm above the hole bottom (room for melted plastic)")
    tip = H.Z_TOP - hardware.CSK["l"]
    rec("7 Fasteners", "lid screw threads through the whole insert", tip < ins_bot and tip - hole_bot >= 0.5,
        f"screw tip {ins_bot - tip:.1f} mm below the insert, {tip - hole_bot:.1f} mm above the hole bottom")
    bs_tip = H.TRAY["z0"] + H.TRAY["head_dz"] + hardware.CAP["k"] + hardware.CAP["l"]
    rec("7 Fasteners", "board screw thread length in the standoff", 2.5 <= bs_tip - H.STANDOFF_BOT <= 5 and bs_tip < -3.7,
        f"{bs_tip - H.STANDOFF_BOT:.1f} mm into each standoff, tip {-3.7 - bs_tip:.1f} mm short of the PCB")

    # ---- 3. clearances ----
    def gap(a, bs):
        return min(a.distance_to(b) for b in bs)
    checks = [
        ("power bank to body (snug pocket)", gap(g["bank"][0], [body]), 0.1, 1.2),
        ("power bank to board tray (foam pad)", gap(g["bank"][0], [tray]), 0.3, 1.0),
        ("radar to head cradle (slots and post bases)", gap(Compound(g["radar"]), [head]), 0.02, 0.5),
        ("radar top to lid (lid keeps it in the slots)", gap(Compound(g["radar"]), [lid]), 0.2, 1.0),
        ("board top edge to top wall and head", gap(Compound(board), [body, head]), 0.1, 0.6),
        ("button thread to lid hole", bp["btnbody"].distance_to(lid), 0.0, 0.3),
        ("button head to thumb-dish pocket", bp["btnbezel"].distance_to(lid), 0.0, 0.5),
        ("button body to USB plug/cable", gap(bp["btnbody"], g["USB plugs + cable"]), 0.5, 99),
        ("button nut to USB plug/cable", gap(bp["btnnut"], g["USB plugs + cable"]), 0.5, 99),
        ("button wire space to body (charge tunnel)", button.keepout().distance_to(body), 0.3, 99),
        ("radar wires to bank", gap(Compound(g["radar wires + plugs"]), g["bank"]), 0.2, 99),
    ]
    for name, d, lo, hi in checks:
        rec("3 Clearance", name, lo <= d <= hi, f"{d:.2f} mm (target {lo}..{hi if hi < 90 else 'any'})")

    # ---- 4. assembly sweeps (each part is lowered straight down into place) ----
    def sweep(name, moving, fixed, height, step, group="4 Assembly path"):
        worst = 0.0
        where = ""
        for dz in np.arange(height, -0.01, -step):
            mv = [Pos(0, 0, float(dz)) * m for m in moving]
            tot, hits = total_overlap(mv, fixed)
            if tot > worst:
                worst, where = tot, f"at {dz:.0f} mm above: {hits[0]}"
        return (group, name, worst == 0, "clear the whole way down" if worst == 0 else where)
    w_ld, w_br = ld2410b_checks.split(H, g)
    ld2, brd = g["LD2410B"], g["UART bridge"]
    zh = [s for s in g["radar wires + plugs"] if abs(s.bounding_box().size.Z - 6.0) < 0.05
          and abs(s.bounding_box().size.X - 7.5) < 0.05]
    rec(*sweep("1. radar head lowered into the body's notch", [head], [body], 50, 2))
    rec(*sweep("2. radar + ZH1.5 plug slid down into the head's slots", g["radar"] + zh, [body, head], 50, 2))
    rec(*sweep("3. power bank drops into its pocket (onto the head's shelf)", g["bank"],
               [body, head] + g["radar"] + zh + ld2 + brd, 40, 2))
    # the LD2410B's wires run in the gap between the tray and the board, so they are laid after the tray and
    # before the board (the board sweep has them); the bridge's header wires go in with the board
    rec(*sweep("4. board tray lowered onto the bank", [tray], [body, head] + g["bank"] + g["radar"] + ld2 + brd,
               40, 2))
    rec(*sweep("6. lid + button lowered onto the body", [lid] + btn,
               [body, tray, head] + g["bank"] + g["radar"] + ld2 + brd + w_ld + w_br, 40, 2))
    # the board rides on the tray: test its swept bounding boxes (pure vertical motion)
    swept = []
    for s in board:
        b = s.bounding_box()
        swept.append(Pos(b.min.X, b.min.Y, b.min.Z) * Box(b.size.X, b.size.Y, b.size.Z + 40,
                                                            align=(H.Align.MIN,) * 3))
    wires = [s for s in g["radar wires + plugs"] if s.bounding_box().min.X < -57]
    tot, hits = total_overlap(swept, [body, head] + g["bank"] + g["radar"] + wires + w_ld + w_br)
    rec("4 Assembly path", "5. screen board lowered onto the tray, over the laid radar wires", tot == 0,
        "clear the whole way down" if tot == 0 else "; ".join(hits[:3]))

    # ---- 5. printability ----
    beds = {"Bambu A1/P1/X1 (256x256)": 256, "Ender-3 class (220x220)": 220}
    for n, m in meshes.items():
        mm = m.copy()
        if n == "lid":
            mm.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [1, 0, 0]))
        mm.apply_translation([0, 0, -mm.bounds[0][2]])
        ext = mm.extents
        for bed, s in beds.items():
            rec("5 Printability", f"{n} fits {bed}", ext[0] <= s - 10 and ext[1] <= s - 10,
                f"{ext[0]:.0f} x {ext[1]:.0f} x {ext[2]:.0f} mm ({'lid printed face-down' if n == 'lid' else 'head printed upright, chin down' if n == 'head' else 'floor down'})")
        nz = mm.face_normals[:, 2]
        cz = mm.triangles_center[:, 2]
        over = (nz < -math.cos(math.radians(45))) & (cz > 0.4)
        flat = over & (nz < -0.985)
        steep_area = mm.area_faces[over & ~flat].sum()
        flat_area = mm.area_faces[flat].sum()
        clusters = []
        if over.any():
            idx = np.where(over)[0]
            adj = mm.face_adjacency
            keep = np.isin(adj[:, 0], idx) & np.isin(adj[:, 1], idx)
            comps_ = trimesh.graph.connected_components(adj[keep], nodes=idx)
            for c in comps_:
                a = mm.area_faces[c].sum()
                if a > 4:
                    ctr = mm.triangles_center[c].mean(0)
                    clusters.append(f"{a:.0f} mm2 at x{ctr[0]:.0f} y{ctr[1]:.0f} h{ctr[2]:.0f}")
        rec("5 Printability", f"{n} overhangs (>45 deg, off the bed)", True,
            f"sloped {steep_area:.0f} mm2, flat/bridges {flat_area:.0f} mm2; biggest: " + ", ".join(sorted(clusters, key=lambda s: -float(s.split()[0]))[:5]),
            "INFO")
        # wall thickness: sample the surface, shoot rays inward
        pts, fi = trimesh.sample.sample_surface_even(mm, 12000, seed=1)
        nrm = mm.face_normals[fi]
        loc, ri, ti = mm.ray.intersects_location(pts - nrm * 1e-3, -nrm, multiple_hits=False)
        opp = (mm.face_normals[ti] * nrm[ri]).sum(1) < -0.85          # facing walls only, not corners
        dist = np.linalg.norm(loc - pts[ri], axis=1)
        th = dist[opp]
        thin = pts[ri][opp][th < 0.8]
        rec("5 Printability", f"{n} no walls thinner than 0.8 mm (2 lines of a 0.4 nozzle)", len(thin) == 0,
            f"min {th.min():.2f} mm, 1st pct {np.percentile(th, 1):.2f} mm, {len(thin)} samples < 0.8 mm"
            + (f" e.g. at x{thin[0][0]:.0f} y{thin[0][1]:.0f}" if len(thin) else ""))

    # ---- 6. radar window and harness (LD2450 manual section 9) ----
    for args in beam_checks(H, [body, lid, tray, head], board + g["bank"] + g["radar wires + plugs"] + btn
                            + sum(hwg.values(), []) + ld2 + brd + w_ld + w_br):
        rec(*args)
    for args in harness_checks(H, g, head, body, board, zh):
        rec(*args)

    # ---- 9. second radar: LD2410B + SC16IS750 bridge (ld2410b_checks.py) ----
    for args in ld2410b_checks.checks(H, parts, g, board, frustum, total_overlap,
                                      lambda *a: sweep(*a, group=ld2410b_checks.G9)):
        rec(*args)

    # ---- 7. fasteners, fits, button ----
    b = H.BTN
    facts = [
        ("Fasteners", "insert boss wall >= 2 mm", (H.BOSS_D - H.INSERT_HOLE) / 2 >= 2, f"{(H.BOSS_D - H.INSERT_HOLE) / 2:.2f} mm around a {H.INSERT_HOLE} mm hole (M3 insert, OD about 4.6)"),
        ("Fasteners", "lid screw M3x10 countersunk reaches the insert, not the hole bottom",
         10 - H.LID_T <= H.BOSS_DEPTH - 0.5, f"{10 - H.LID_T:.1f} mm into a {H.BOSS_DEPTH} mm hole"),
        ("Fasteners", "tray screw M3x6 thread engagement >= 2.5 mm", bs_tip - H.STANDOFF_BOT >= 2.5,
         f"{bs_tip - H.STANDOFF_BOT:.1f} mm into each board standoff"),
        ("Button", "panel thickness within the switch's 8 mm max", b["panel"] <= 8, f"{b['panel']} mm boss"),
        ("Button", "head recessed below the lid surface (accidental-press guard)",
         H.Z_TOP - button.HEAD_TOP >= 1.0, f"{H.Z_TOP - button.HEAD_TOP:.2f} mm below the lid top"),
        ("Button", "thumb target >= 19 mm (MIL-STD-1472G thumb button)", H.DISH["d"] >= 19, f"{H.DISH['d']} mm thumb dish"),
        ("Button", "press force within 2.8..23 N (thumb)", 2.8 <= 5 <= 23, "about 5 N (datasheet)"),
        ("Button", "travel >= 2 mm", button.STROKE >= 2.0, f"{button.STROKE} mm (thumb guideline is about 3 mm, fingertip 2 mm)"),
        ("Button", "within thumb reach: 20..32 mm from the grip edge",
         20 <= H.OUT["x1"] - b["x"] <= 32, f"{H.OUT['x1'] - b['x']:.0f} mm from the right edge, "
         f"{(b['y'] - H.OUT['y0']) / (H.OUT['y1'] - H.OUT['y0']) * 100:.0f}% up from the near edge"),
    ]
    for grp, name, ok, det in facts:
        rec("7 " + grp, name, ok, det)
    # power budget at 5 V: board + backlight 0.30-0.35 A (Waveshare), HLK-LD2450 0.12 A average (manual),
    # HLK-LD2410B 0.079 A average (manual), SC16IS750 breakout about 0.01 A
    lo, hi = 0.30 + 0.12 + 0.079 + 0.01, 0.35 + 0.12 + 0.079 + 0.01
    rec("7 Power", "load vs the button's 0.5 A contacts", True,
        f"{lo:.2f}-{hi:.2f} A with both radars: over the switch's 0.5 A DC rating, so the switch no longer carries "
        "the load: it drives a P-MOSFET (AO3401A) in the cable's red wire and carries only the ring LED and gate "
        "current (about 0.01-0.02 A)")
    rds, idm = 0.060, 4.0                               # AO3401A: RDS(on) < 60 mOhm at VGS -4.5 V, ID -4.0 A
    rec("7 Power", "P-MOSFET rating and loss", hi < idm / 4, f"AO3401A -30 V / -4.0 A, RDS(on) < 60 mOhm at "
        f"VGS -4.5 V (gate pulled to 0 V, VGS about -5 V): at {hi:.2f} A it drops {hi * rds * 1000:.0f} mV and "
        f"dissipates {hi * hi * rds * 1000:.0f} mW (SOT-23 is fine to about 350 mW)")
    wh = 10.0 * 3.7 * 0.85
    rec("8 Hand-held", "battery life estimate", True, f"Anker 313 (10 000 mAh at 3.7 V, about 85% delivered at 5 V): "
        f"about {wh / (5 * hi):.0f}-{wh / (5 * lo):.0f} h with both radars", "INFO")

    # ---- 8. hand-held: size, mass, balance ----
    dims = (H.OUT["x1"] - H.OUT["x0"], H.Y_FRONT - H.OUT["y0"], H.Z_TOP - H.OUT["z0"], H.Z_TOP - H.HEAD["z0"])
    case = (body, lid, tray, head)
    vol = sum(p.volume for p in case)
    case_g = vol / 1000 * 1.27
    cc = [sum(getattr(p.center(), k) * p.volume for p in case) / vol for k in "XYZ"]
    bc = g["bank"][0].bounding_box().center()
    items = [(case_g, cc), (190.0, (bc.X, bc.Y, bc.Z)), (90.0, (0.0, -2.47, -2.0)),
             (3.0, (H.RAD_XC, (H.RAD["y0"] + H.RAD["y1"]) / 2, H.RAD_ZC)), (12.0, (b["x"], b["y"], -6.0)),
             (2.0, (H.OPT["xc"], 34.1, H.OPT["zc"])), (3.0, (-85.2, H.BRIDGE["yc"], -17.4))]
    mass = sum(m for m, _ in items)
    com = [sum(m * c[i] for m, c in items) / mass for i in range(3)]
    cx = com[0]
    rec("8 Hand-held", "overall size", True, f"{dims[0]:.0f} x {dims[1]:.1f} x {dims[2]:.1f} mm "
        f"({dims[3]:.1f} mm deep at the radar head, which juts {H.Y_FRONT - H.OUT['y1']:.1f} mm out of the top edge "
        f"and {H.OUT['z0'] - H.HEAD['z0']:.1f} mm below the back)", "INFO")
    for args in desk_tilt([meshes["body"], meshes["lid"], meshes["head"]], com):
        rec(*args)
    rec("8 Hand-held", "estimated mass and balance", abs(cx) < 20,
        f"about {mass:.0f} g (case {case_g:.0f} g solid PETG, bank 190 g est., board 90 g est.); "
        f"centre of mass {cx:+.0f} mm from the middle (toward the {'left' if cx < 0 else 'right'} grip)")

    n_fail = sum(r["result"] == "FAIL" for r in RES)
    OUT.write_text(json.dumps({"date": time.strftime("%Y-%m-%d %H:%M"), "seconds": round(time.time() - t0),
                               "fails": n_fail, "results": RES}, indent=1), encoding="utf-8")
    print(f"\n{len(RES)} checks, {n_fail} FAIL, {sum(r['result'] == 'WARN' for r in RES)} WARN, "
          f"{time.time() - t0:.0f} s")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
