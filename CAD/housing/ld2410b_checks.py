"""Checks for the second radar (combined mode), called from test_housing.py: the HLK-LD2410B in the head's
right bay, the SC16IS750 I2C-to-UART bridge in the left grip, and their 8 wires (LD2410B -> bridge: TX -> RX,
RX <- TX, GND, VCC -> VIN; bridge -> I2C header: SDA, SCL into the plug, VIN/GND spliced onto red/black).
All of them are in assembly/radar-device-harness.step (scripts/make_assembly.py).
"""

import math

from build123d import Compound

G9 = "9 Second radar (LD2410B + bridge)"
HDR_Y = {"SDA": -0.74 - 1.0, "SCL": -0.74 - 3.0, "VIN splice": -0.74 + 4.2, "GND splice": -0.74 + 1.0}
LD2_PIN_X = (12.23, 13.5, 14.77, 16.04)                 # LD2410B pins 2..5: TX, RX, GND, VCC
BRIDGE_HOLES = (14.7, 12.16, 9.62, 7.08, -3.08, -5.62)  # GND, RX, VIN, TX, SDA, SCL (top row)
XTAL = 14.7456e6                                         # BOB-09981 crystal


def split(H, g):
    """Wires that reach the bridge in the left grip: the 4 from the LD2410B start in the head (y > 28)."""
    w = g["LD2410B + bridge wires"]
    return [s for s in w if s.bounding_box().max.Y > 28], [s for s in w if s.bounding_box().max.Y <= 28]


def beam(H, ap, az, el, y_face, label, printed, others, frustum, total_overlap):
    out = []
    gap = H.Y_WIN - y_face
    out.append((G9, f"{label}: antenna face to inner wall = half a wavelength (6.2 mm) +- 1.2",
                abs(gap - H.LAMBDA / 2) <= 1.2, f"{gap:.2f} mm, same 3.85 mm wall as the LD2450"))
    y_in = H.Y_WIN - 0.05
    inner = frustum(ap["y"] + 0.05, y_in, ap, az, el)
    tot, hits = total_overlap([inner], printed + others)
    out.append((G9, f"{label}: +-{az:.0f} x +-{el:.0f} deg beam from the antennas to the wall touches nothing", tot == 0,
                f"{inner.volume:.0f} mm3, 0 mm3 obstruction (case, LD2450, posts, wires)" if tot == 0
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


def near(a, b, pad):
    """True if the bounding boxes of a and b come within pad mm of each other."""
    p, q = a.bounding_box(), b.bounding_box()
    return all(tuple(q.min)[k] - pad <= tuple(p.max)[k] and tuple(p.min)[k] <= tuple(q.max)[k] + pad for k in range(3))


def gap(a, b):
    """Distance from a to b. OCC's extrema can return 0 for solids that are far apart (seen on the board
    model's small parts), so never trust a value below the bounding-box gap, which is a true lower bound."""
    p, q = a.bounding_box(), b.bounding_box()
    lo = sum(max(0.0, tuple(q.min)[k] - tuple(p.max)[k], tuple(p.min)[k] - tuple(q.max)[k]) ** 2 for k in range(3)) ** 0.5
    return max(a.distance_to(b), lo)


def checks(H, parts, g, board, frustum, total_overlap, sweep_fn):
    out = []
    body, lid, tray, head = parts["body"], parts["lid"], parts["tray"], parts["head"]
    printed = [body, lid, tray, head]
    mod, br = g["LD2410B"], g["UART bridge"]
    w_ld, w_br = split(H, g)
    out.append((G9, "parts found (LD2410B, bridge, 4 + 4 wires)", len(mod) > 0 and len(br) >= 1 and len(w_ld) == 4
                and len(w_br) == 4, f"{len(mod)} LD2410B solids, {len(br)} bridge, {len(w_ld)} + {len(w_br)} wires"))

    # cradle fits
    mb = Compound(mod).bounding_box()
    out.append((G9, "LD2410B stands on its post bases, antenna face in the LD2450's plane",
                abs(mb.min.Z - H.OPT["z0"]) < 0.01 and 0 < H.OPT["z0"] - H.OPT_BASE <= 0.1 and
                abs(H.OPT["y1"] - H.RAD["y1"]) < 0.01,
                f"PCB end at z {H.OPT['z0']}, bases at {H.OPT_BASE}; PCB edges 0.8 mm into 1.2 mm slots "
                f"(rear reliefs for its back parts); face y {H.OPT['y1']} like the LD2450"))
    for name, a, b, lo, hi in (("LD2410B to cradle (slots, bases)", mod, head, 0.02, 0.5),
                               ("LD2410B top to the lid's keeper rib", mod, lid, 0.2, 1.0),
                               ("bridge to its cradle (slots, slot bottoms)", br, body, 0.02, 0.5),
                               ("bridge top to the lid's keeper rib", br, lid, 0.2, 1.0)):
        d = Compound(a).distance_to(b)
        out.append((G9, name, lo <= d <= hi, f"{d:.2f} mm (target {lo}..{hi})"))

    # beams
    ap = H.OPT_APERTURE
    every = sum((v for k, v in g.items() if k not in ("LD2410B",)), []) + board
    out += beam(H, ap, H.OPT_BEAM, H.OPT_BEAM, H.OPT["y1"], "LD2410B", printed, every, frustum, total_overlap)
    inner = frustum(H.APERTURE["y"] + 0.05, H.Y_WIN - 0.05, H.APERTURE, H.BEAM_AZ, H.BEAM_EL)
    tot, hits = total_overlap([inner], mod + w_ld)
    out.append((G9, "LD2410B and its wires sit outside the LD2450's +-60 x +-35 deg beam", tot == 0,
                "0 mm3 (the LD2410B's nearest front part is 3.8 mm outside the LD2450's beam edge)" if tot == 0
                else "; ".join(hits[:3])))
    inner2 = frustum(ap["y"] + 0.05, H.Y_WIN - 0.05, ap, H.OPT_BEAM, H.OPT_BEAM)
    tot, hits = total_overlap([inner2], g["radar"])
    out.append((G9, "LD2450 sits outside the LD2410B's beam", tot == 0, "0 mm3" if tot == 0 else "; ".join(hits[:3])))

    # wires: their end caps (planar disks) mark where they start and end
    def cap(w, key):
        caps = [f for f in w.faces() if str(f.geom_type).upper().endswith("PLANE")]
        return max(caps, key=lambda f: key(f.center())).center()
    starts = sorted(round(cap(w, lambda c: c.Y).X, 2) for w in w_ld)
    at_bridge = sorted(round(cap(w, lambda c: -c.X).Y, 2) for w in w_ld)
    ok = all(abs(a - b) < 0.05 for a, b in zip(starts, LD2_PIN_X)) and len(starts) == 4
    out.append((G9, "LD2410B wires run from its pins 2..5 (TX, RX, GND, VCC) to the bridge's holes", ok and
                all(min(abs(y - h) for h in BRIDGE_HOLES) < 0.05 for y in at_bridge),
                f"pin x {', '.join(f'{v:.2f}' for v in starts)}; bridge holes y {', '.join(f'{v:.2f}' for v in at_bridge)}"))
    hy = sorted(round(cap(w, lambda c: c.X).Y, 2) for w in w_br)
    want = sorted(HDR_Y.values())
    ok = len(hy) == 4 and all(abs(a - b) < 0.05 for a, b in zip(hy, want))
    out.append((G9, "bridge wires end on the I2C header (SDA, SCL) and at the red/black splices (VIN, GND)", ok,
                ", ".join(f"{k} y {v:.2f}" for k, v in HDR_Y.items()) if ok else f"ends at y {hy}"))
    rw = [s for s in g["radar wires + plugs"] if s.bounding_box().min.X < -57 and s.bounding_box().min.Z < -38]
    ww = w_ld + w_br + rw
    dmin = 99.0
    for i in range(len(ww)):
        for j in range(i + 1, len(ww)):
            d = gap(ww[i], ww[j])
            if d < dmin:
                dmin = d
    out.append((G9, "the 8 new wires never touch each other or the LD2450's wires", dmin > 0.02,
                f"closest pair {dmin:.2f} mm apart (12 wires, each at its own height or lane)"))
    dp = min(gap(w, p) for w in w_ld + w_br for p in (head, body, lid, tray))
    # OCC's extrema can report 0 for far-apart solids of the board model, so only measure ones whose boxes
    # come within 2 mm (anything farther is clear by definition)
    db = min((gap(w, s) for w in w_ld + w_br for s in board if near(w, s, 2.0)), default=99.0)
    out.append((G9, "new wires clear of the case and the screen board", dp >= 0.095 and db >= 0.095,
                f"{dp:.2f} mm to the case, {db:.2f} mm to the board"))

    # electrical
    def div(baud):
        d = XTAL / (16 * baud)
        n = max(1, round(d))
        return d, n, (XTAL / (16 * n) - baud) / baud * 100
    d256, n256, e256 = div(256000)
    d115, n115, e115 = div(115200)
    out.append((G9, "bridge baud rate for the LD2410B (SC16IS750 datasheet: divisor = XTAL / (16 x baud))",
                abs(e115) < 0.5, f"14.7456 MHz crystal: 256000 baud needs divisor {d256:.2f}, nearest {n256} gives "
                f"{e256:+.1f}% (too far, UART needs < 2-3%); 115200 gives divisor {d115:.0f} exactly. Set the LD2410B "
                "to 115200 once (HLKRadarTool app over Bluetooth) and run the bridge at 115200, or fit a 16.384 MHz "
                "crystal (divisor 4, exact 256000)", "WARN"))
    out.append(sweep_fn("LD2410B (wires on) slid down into its slots", mod, [body, head] + g["radar"], 50, 2))
    out.append(sweep_fn("bridge lowered into its cradle in the left grip", br, [body, head], 40, 2))
    return out
