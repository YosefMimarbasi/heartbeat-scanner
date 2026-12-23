"""Checks for the optional HLK-LD2410B bay in the radar head (housing v4), called from test_housing.py.

The optional set (assembly/optional-ld2410b.step, from scripts/make_assembly.py): the LD2410B module, a
15 x 12 x 3 I2C-to-UART adapter in the chin pocket, 4 short stubs between them and 4 wires from the adapter
to the board's I2C header (SDA/SCL into the plug's free pins, VCC/GND spliced onto the radar's red/black).
"""

import math
from pathlib import Path

from build123d import Box, Compound, Pos, import_step

CAD = Path(__file__).resolve().parent.parent
G9 = "9 Optional LD2410B"
# header pins (from make_assembly.py): SDA / SCL in the I2C plug; VCC / GND splice beside the red / black
OPT_PIN_Y = {"SDA": -0.74 - 1.0, "SCL": -0.74 - 3.0, "VCC splice": -0.74 + 4.2, "GND splice": -0.74 + 1.0}


def load(H):
    """Split the optional STEP into module, adapter, stubs and long wires."""
    sol = import_step(str(CAD / "assembly" / "optional-ld2410b.step")).solids()
    o, a = H.OPT, H.ADAPTER
    g = {"module": [], "adapter": [], "stubs": [], "wires": []}
    for s in sol:
        b = s.bounding_box()
        if b.min.X < -57:
            g["wires"].append(s)
        elif abs(b.size.X - (a["x1"] - a["x0"])) < 0.05 and abs(b.size.Z - (a["z1"] - a["z0"])) < 0.05:
            g["adapter"].append(s)
        elif b.max.Y < o["y0"] and b.min.Y > a["y1"] - 0.5 and b.size.Z < 1.5:
            g["stubs"].append(s)
        else:
            g["module"].append(s)
    return g


def beam(H, ap, az, el, y_face, label, printed, others, frustum, total_overlap):
    """Half-wave gap, clear inner beam, refracted beam wholly inside the head's front wall, clear air in front."""
    out = []
    gap = H.Y_WIN - y_face
    out.append((G9, f"{label}: antenna face to inner wall = half a wavelength (6.2 mm) +- 1.2",
                abs(gap - H.LAMBDA / 2) <= 1.2, f"{gap:.2f} mm, same 3.85 mm wall as the LD2450"))
    y_in = H.Y_WIN - 0.05
    inner = frustum(ap["y"] + 0.05, y_in, ap, az, el)
    tot, hits = total_overlap([inner], printed + others)
    out.append((G9, f"{label}: +-{az:.0f} x +-{el:.0f} deg beam from the antennas to the wall touches nothing", tot == 0,
                f"{inner.volume:.0f} mm3, 0 mm3 obstruction (case, LD2450, posts, adapter, wires)" if tot == 0
                else "; ".join(hits[:3])))
    d = y_in - ap["y"]
    t = [math.degrees(math.asin(math.sin(math.radians(a)) / math.sqrt(H.EPS_R))) for a in (az, el)]
    big = dict(x0=ap["x0"] - d * math.tan(math.radians(az)), x1=ap["x1"] + d * math.tan(math.radians(az)),
               z0=ap["z0"] - d * math.tan(math.radians(el)), z1=ap["z1"] + d * math.tan(math.radians(el)))
    wall = frustum(H.Y_WIN + 0.02, H.Y_FRONT - 0.02, big, *t)
    frac = (wall & printed[3]).volume / wall.volume
    bb = wall.bounding_box()
    out.append((G9, f"{label}: beam crosses only the front wall (refracted to +-{t[0]:.1f} x +-{t[1]:.1f} deg)",
                frac > 0.99, f"{frac * 100:.1f}% of its path through the wall is solid wall; exit x {bb.min.X:.1f}.."
                f"{bb.max.X:.1f}, z {bb.min.Z:.1f}..{bb.max.Z:.1f} (head face x {H.HEAD['x0'] + H.HEAD['edge_r']:.1f}.."
                f"{H.HEAD['x1'] - H.HEAD['edge_r']:.1f} flat)"))
    air = frustum(H.Y_FRONT + 0.05, H.Y_FRONT + 40, dict(x0=bb.min.X, x1=bb.max.X, z0=bb.min.Z, z1=bb.max.Z), az, el)
    tot, hits = total_overlap([air], printed + others)
    out.append((G9, f"{label}: beam in front of the head is clear for 40 mm", tot == 0,
                "0 mm3" if tot == 0 else "; ".join(hits[:3])))
    return out


def checks(H, parts, comps, extra, frustum, total_overlap, sweep_fn):
    """parts: body, lid, tray, head. comps: component groups from test_housing.load_components plus board,
    button and hardware. extra: the LD2450 harness groups (radar, wires + plugs). Returns result tuples."""
    o = load(H)
    out = []
    body, lid, tray, head = parts["body"], parts["lid"], parts["tray"], parts["head"]
    printed = [body, lid, tray, head]
    mod, ada, stubs, wires = o["module"], o["adapter"], o["stubs"], o["wires"]
    out.append((G9, "optional set found (module, adapter, 4 stubs, 4 wires)",
                len(ada) == 1 and len(stubs) == 4 and len(wires) == 4 and len(mod) > 0,
                f"{len(mod)} module solids, {len(ada)} adapter, {len(stubs)} stubs, {len(wires)} wires"))
    allopt = mod + ada + stubs + wires

    # interference: every optional solid against the case and every component (the SDA/SCL ends sit 0.6 mm
    # in the I2C plug's back by design, like the radar wires)
    plug = [s for s in extra["radar wires + plugs"] if abs(s.bounding_box().size.Y - 9.9) < 0.05]
    others = {"body": [body], "lid": [lid], "tray": [tray], "head": [head], **comps,
              "HLK-LD2450": extra["radar"],
              "radar wires + plugs": [s for s in extra["radar wires + plugs"] if s not in plug]}
    bad = []
    for name, sols in others.items():
        tot, hits = total_overlap(allopt, sols)
        if tot:
            bad.append(f"{name}: {hits[0]}")
    tot, hits = total_overlap(mod + ada + stubs, plug)
    if tot:
        bad.append(f"I2C plug: {hits[0]}")
    tot_p, _ = total_overlap(wires, plug)
    out.append((G9, "optional set vs the case and every other part", not bad,
                f"0 mm3 against {len(others) + 1} groups (SDA/SCL ends {tot_p:.2f} mm3 inside the I2C plug: crimped, "
                "expected)" if not bad else "; ".join(bad[:3])))
    tot, hits = total_overlap(mod + ada, stubs + wires)
    out.append((G9, "module, adapter and wires clear of each other", tot == 0,
                "0 mm3 (the 4 stubs end 0.05 mm short of the module's back and the adapter's face)" if tot == 0
                else "; ".join(hits[:3])))

    # fit in the cradle
    mb = Compound(mod).bounding_box()
    out.append((G9, "LD2410B stands on its post bases, antenna face in the LD2450's plane",
                abs(mb.min.Z - H.OPT["z0"]) < 0.01 and 0 < H.OPT["z0"] - H.OPT_BASE <= 0.1 and
                abs(H.OPT["y1"] - H.RAD["y1"]) < 0.01,
                f"PCB end at z {H.OPT['z0']}, bases at {H.OPT_BASE}; PCB edges 0.8 mm in front of and 0.3 mm behind "
                f"(rear relief for its back parts) in 1.2 mm slots; face y {H.OPT['y1']} like the LD2450"))
    d_head = Compound(mod).distance_to(head)
    d_lid = Compound(mod).distance_to(lid)
    out.append((G9, "LD2410B to cradle (slots, bases)", 0.02 <= d_head <= 0.5, f"{d_head:.2f} mm (target 0.02..0.5)"))
    out.append((G9, "LD2410B top to the lid's keeper rib", 0.2 <= d_lid <= 1.0, f"{d_lid:.2f} mm (target 0.2..1.0)"))

    # beams: its own, and the LD2450's beam against the optional parts
    every = sum(comps.values(), []) + extra["radar"] + extra["radar wires + plugs"]
    ap = H.OPT_APERTURE
    out += beam(H, ap, H.OPT_BEAM, H.OPT_BEAM, H.OPT["y1"], "LD2410B", printed,
                every + ada + stubs + wires, frustum, total_overlap)
    inner = frustum(H.APERTURE["y"] + 0.05, H.Y_WIN - 0.05, H.APERTURE, H.BEAM_AZ, H.BEAM_EL)
    tot, hits = total_overlap([inner], allopt)
    out.append((G9, "LD2410B and its adapter/wires sit outside the LD2450's +-60 x +-35 deg beam", tot == 0,
                "0 mm3 (the LD2410B's nearest front part is 3.8 mm outside the LD2450's beam edge)" if tot == 0
                else "; ".join(hits[:3])))
    inner2 = frustum(ap["y"] + 0.05, H.Y_WIN - 0.05, ap, H.OPT_BEAM, H.OPT_BEAM)
    tot, hits = total_overlap([inner2], extra["radar"])
    out.append((G9, "LD2450 sits outside the LD2410B's beam", tot == 0, "0 mm3" if tot == 0 else "; ".join(hits[:3])))

    # adapter pocket and wires
    a_head = Compound(ada).distance_to(head)
    a_bank = min(Compound(ada).distance_to(s) for s in comps["bank"])
    out.append((G9, "I2C-to-UART adapter (15 x 12 x 3) fits its chin pocket", a_head >= 0.1 and a_bank >= 0.2,
                f"{a_head:.2f} mm to the head, {a_bank:.2f} mm under the power bank; reached through a gap in the shelf"))
    ends = sorted(w.bounding_box().min.Y + 0.55 for w in wires)
    want = sorted(OPT_PIN_Y.values())
    ok = len(ends) == 4 and all(abs(a - b) < 0.05 for a, b in zip(ends, want))
    out.append((G9, "adapter wires end on the I2C header (SDA, SCL) and at the red/black splices (VCC, GND)", ok,
                ", ".join(f"{k} y {v:.2f}" for k, v in OPT_PIN_Y.items()) if ok else f"ends at y {ends}"))
    radar_w = [s for s in extra["radar wires + plugs"] if s.bounding_box().min.X < -57 and s.bounding_box().min.Z < -38]
    ww = wires + radar_w
    dmin = min(ww[i].distance_to(ww[j]) for i in range(len(ww)) for j in range(i + 1, len(ww)))
    out.append((G9, "adapter wires never touch each other or the radar wires", dmin > 0.02,
                f"closest pair {dmin:.2f} mm apart (each at its own height or lane)"))
    dp = min(w.distance_to(p) for w in wires for p in (head, body))
    db = min((w.distance_to(s) for w in wires for s in comps["Waveshare board"]), default=99.0)
    out.append((G9, "adapter wires clear of the head, body and screen board", dp > 0.1 and db > 0.1,
                f"{dp:.2f} mm to the case, {db:.2f} mm to the board"))

    # assembly: on the bench, the LD2410B + stubs + adapter go into the head from above (the adapter behind the
    # posts, down through the shelf gap); then the head, so loaded, goes into the body
    out.append(sweep_fn("LD2410B + adapter slid down into the head (on the bench)", mod + stubs + ada, [head], 50, 2))
    out.append(sweep_fn("head with the LD2410B set lowered into the body", [head] + mod + stubs + ada, [body], 50, 2))
    return out, allopt
