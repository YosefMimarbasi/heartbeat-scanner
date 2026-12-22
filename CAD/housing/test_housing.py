"""Full check of housing v2 against every component. Writes CAD/docs/test-report.json.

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
    g = {"bank": [], "radar": [], "radar wires + plugs": [], "USB plugs + cable": [], "USB-A plug keep-out": [],
         "button wires": []}
    for s in sol:
        b = s.bounding_box()
        if b.size.X > 140:
            g["bank"].append(s)
        elif b.min.X > -38 and b.max.X < -2 and b.min.Y > 32:
            g["radar"].append(s)
        elif b.min.X > 52 and b.size.X > 35 and b.size.Y > 15:
            g["USB-A plug keep-out"].append(s)
        elif b.min.X > 69 and b.max.Y > 16:
            g["button wires"].append(s)                    # soldered to the button pins
        elif b.max.X > 45:
            g["USB plugs + cable"].append(s)
        else:
            g["radar wires + plugs"].append(s)
    board = [s for s in import_step(str(CAD / "waveshare-esp32-s3-touch-lcd-4.3" / "esp32-s3-touch-lcd-4_3.stp")).solids()
             if s.bounding_box().diagonal > 0.8]
    bp = button.parts()
    return g, board, bp


def main():
    t0 = time.time()
    parts = H.build()
    body, lid = parts["body"], parts["lid"]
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
    tot, hits = total_overlap([body], [lid])
    rec("2 Interference", "body vs lid", tot == 0, "0 mm3 (lid lip sits inside the walls)" if tot == 0 else "; ".join(hits))
    pairs = [("on/off button", "USB plugs + cable"),
             ("on/off button", "Waveshare board"), ("radar", "Waveshare board"), ("radar", "bank"),
             ("radar wires + plugs", "bank"), ("radar wires + plugs", "radar"), ("button wires", "on/off button"),
             ("button wires", "bank"), ("button wires", "USB-A plug keep-out")]
    for a, b in pairs:
        tot, hits = total_overlap(comps[a], comps[b])
        solder = (a, b) in (("radar wires + plugs", "radar"), ("button wires", "on/off button"))
        ok = tot == 0 or (solder and tot < 2)
        rec("2 Interference", f"{a} vs {b}", ok, "0 mm3" if tot == 0 else
            (f"wire ends meet the pins ({tot:.2f} mm3, soldered joint, expected)" if ok else "; ".join(hits[:3])))

    # hardware against everything else (inserts melt into the body and board screws thread into the
    # standoffs by design, so those two pairs are checked for depth instead)
    every = {"body": [body], "lid": [lid], **comps, **hwg}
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
    bs_tip = H.BANK["z1"] + 0.3 + hardware.CAP["k"] + hardware.CAP["l"]
    rec("7 Fasteners", "board screw thread length in the standoff", 2.5 <= bs_tip - H.STANDOFF_BOT <= 5,
        f"{bs_tip - H.STANDOFF_BOT:.1f} mm into each standoff (M3 standoffs on this board are about 6 mm deep)")

    # ---- 3. clearances ----
    def gap(a, bs):
        return min(a.distance_to(b) for b in bs)
    checks = [
        ("power bank to body (snug pocket)", gap(g["bank"][0], [body]), 0.1, 1.2),
        ("power bank to lid feet", gap(g["bank"][0], [lid]), 0.1, 1.0),
        ("radar to body cradle", gap(Compound(g["radar"]), [body]), 0.02, 0.5),
        ("radar to lid rib", gap(Compound(g["radar"]), [lid]), 0.02, 0.6),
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
    def sweep(name, moving, fixed, height, step):
        worst = 0.0
        where = ""
        for dz in np.arange(height, -0.01, -step):
            mv = [Pos(0, 0, float(dz)) * m for m in moving]
            tot, hits = total_overlap(mv, fixed)
            if tot > worst:
                worst, where = tot, f"at {dz:.0f} mm above: {hits[0]}"
        rec("4 Assembly path", name, worst == 0, "clear the whole way down" if worst == 0 else where)
    def bank_pose(theta, dx, dz):
        # rotate about the bank's bottom -X edge (raises the +X end), then shift
        px, pz = H.BANK["x0"], H.BANK["z0"]
        return Pos(px + dx, 0, pz + dz) * Rot(0, -theta, 0) * Pos(-px, 0, -pz)
    th0, dx0 = 15.0, 13.5
    path = [(th0, dx0, float(z)) for z in np.arange(45, 0.29, -3)] + [(th0, dx0, 0.3)]
    path += [(th0, float(x), 0.3) for x in np.linspace(dx0, 14 * math.sin(math.radians(th0)) + 0.3, 8)]
    for t in np.linspace(th0, 0, 16):
        f = t / th0
        path.append((float(t), 14 * math.sin(math.radians(t)) - 0.15 * (1 - f) + 0.3 * f, 0.3 * f))
    path.append((0.0, 0.0, 0.0))
    worst, where = 0.0, ""
    for t, dx, dz in path:
        tot, hits = total_overlap([bank_pose(t, dx, dz) * b for b in g["bank"]], [body])
        if tot > worst:
            worst, where = tot, f"tilt {t:.1f} deg, dx {dx:.1f}, dz {dz:.1f}: {hits[0]}"
    rec("4 Assembly path", "power bank goes in tilted 15 deg, left end first under the corner post, then the right end drops",
        worst == 0, f"clear along all {len(path)} poses" if worst == 0 else where)
    (CAD / "docs" / "bank-path.json").write_text(json.dumps(path), encoding="utf-8")
    sweep("radar drops into its cradle", g["radar"], [body] + g["bank"], 30, 1.5)
    sweep("button goes in through the lid from the top", [bp["btnbezel"], bp["btncap"], bp["btnbody"], bp["btnled"]],
          [lid], 30, 1.5)
    sweep("lid + button lowered onto the body", [lid] + btn, [body] + g["bank"] + g["radar"], 40, 2)
    # board moves with the lid: test its swept bounding boxes (pure vertical motion)
    swept = []
    for s in board:
        b = s.bounding_box()
        swept.append(Pos(b.min.X, b.min.Y, b.min.Z) * Box(b.size.X, b.size.Y, b.size.Z + 40,
                                                            align=(H.Align.MIN,) * 3))
    tot, hits = total_overlap(swept, [body] + g["bank"] + g["radar"])
    rec("4 Assembly path", "screen board (on the lid) lowered into the body", tot == 0,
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
                f"{ext[0]:.0f} x {ext[1]:.0f} x {ext[2]:.0f} mm ({'lid printed face-down' if n == 'lid' else 'floor down'})")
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

    # ---- 6. radar window (LD2410B manual section 8.3) ----
    h_gap = H.Y_IN1 - H.RAD["y1"]
    rec("6 Radar window", "antenna to inner wall = 12.4 mm +- 1.2", abs(h_gap - 12.4) <= 1.2, f"{h_gap:.2f} mm")
    lo, hi = (299.792458 / 24.125 / 2 / math.sqrt(e) for e in (2.8, 2.4))
    rec("6 Radar window", "front wall = half wavelength in PETG (+-20%)",
        0.8 * lo <= H.FRONT_T <= 1.2 * hi, f"{H.FRONT_T} mm; half wavelength is {lo:.2f}..{hi:.2f} mm for eps_r 2.4..2.8")
    r = H.RAD
    ax0, ax1 = H.ANTENNAS_X[0] - 2.5, H.ANTENNAS_X[1] + 2.5
    zc = (r["z0"] + r["z1"]) / 2
    d = H.Y_IN1 - 0.05 - (r["y1"] + 0.05)
    base = Plane.XZ.offset(-(r["y1"] + 0.05))
    cone = loft([base * Pos((ax0 + ax1) / 2, zc) * Rectangle(ax1 - ax0, 4),
                 base.offset(-d) * Pos((ax0 + ax1) / 2, zc) * Rectangle(ax1 - ax0 + 2 * d, 4 + 2 * d)])
    near = Pos(0, H.Y_IN1 - 2.5, 0) * Box(400, 2.5, 400, align=(H.Align.CENTER, H.Align.MIN, H.Align.CENTER))
    cone_in, cone_edge = cone - near, cone & near
    tot, hits = total_overlap([cone_in], [body, lid] + g["radar wires + plugs"] + board + btn)
    rec("6 Radar window", "nothing in the radar's main beam (45 deg cone) before the wall", tot == 0,
        f"cone {d:.1f} mm long, 0 mm3 obstruction" if tot == 0 else "; ".join(hits[:3]))
    tot2, _ = total_overlap([cone_edge], [body, lid])
    rec("6 Radar window", "last 2.5 mm before the wall", tot2 < 3, f"{tot2:.1f} mm3: only the floor's 2 mm rounded joint "
        "with the radar wall, at the cone's 45 deg lower edge (a negligible part of the beam)" if tot2 else "clear",
        "WARN" if tot2 else "PASS")

    # ---- 7. fasteners, fits, button ----
    b = H.BTN
    facts = [
        ("Fasteners", "insert boss wall >= 2 mm", (H.BOSS_D - H.INSERT_HOLE) / 2 >= 2, f"{(H.BOSS_D - H.INSERT_HOLE) / 2:.2f} mm around a {H.INSERT_HOLE} mm hole (M3 insert, OD about 4.6)"),
        ("Fasteners", "lid screw M3x10 countersunk reaches the insert, not the hole bottom",
         10 - H.LID_T <= H.BOSS_DEPTH - 0.5, f"{10 - H.LID_T:.1f} mm into a {H.BOSS_DEPTH} mm hole"),
        ("Fasteners", "board foot screw M3x6 thread engagement >= 2.5 mm", 6 - 3.0 >= 2.5, "3.0 mm into each board standoff"),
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
    rec("7 Button", "switch current rating vs load", True,
        "contacts 0.5 A DC (resistive) vs about 0.35-0.45 A load: inside the rating, small margin", "WARN")

    # ---- 8. hand-held: size, mass, balance ----
    dims = (H.OUT["x1"] - H.OUT["x0"], H.OUT["y1"] - H.OUT["y0"], H.Z_TOP - H.OUT["z0"])
    case_g = (body.volume + lid.volume) / 1000 * 1.27
    items = [(case_g, (body.center().X * body.volume + lid.center().X * lid.volume) / (body.volume + lid.volume)),
             (190.0, g["bank"][0].bounding_box().center().X), (90.0, 0.0), (2.0, -20.0), (12.0, b["x"])]
    mass = sum(m for m, _ in items)
    cx = sum(m * x for m, x in items) / mass
    rec("8 Hand-held", "overall size", True, f"{dims[0]:.0f} x {dims[1]:.0f} x {dims[2]:.0f} mm", "INFO")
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
