"""True-scale cross-section SVGs of the housing + electronics (planes normal to X).

Run: C:/Users/ymima/tools/b3dvenv/Scripts/python.exe make_sections.py
Writes CAD/docs/section-x<pos>.svg
"""

import sys
from pathlib import Path

import numpy as np
from build123d import Plane, import_step, section

CAD = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CAD / "housing"))
import housing as H  # noqa: E402
import button  # noqa: E402
import hardware  # noqa: E402

DOCS = CAD / "docs"
SCALE = 6.0  # px per mm


def classify_board(bb):
    if bb.min.Z > -4.3 and bb.max.Z > 4.0:
        return "screen"
    if abs(bb.min.Z + 3.7) < 0.2 and abs(bb.max.Z + 2.1) < 0.2:
        return "pcb"
    if bb.max.Z < -3.6 and bb.min.Z < -7.0 and bb.size.X < 7 and bb.size.Y < 7:
        return "standoff"
    return "parts"


def harness_kind(bb):
    if bb.size.X > 140:
        return "bank"
    if bb.min.X > 45 and not (bb.min.X > 69 and bb.max.Y > 10):
        return "cable"                       # USB-C plug, cable, right-angle USB-A plug
    r = H.RAD
    if bb.min.Y > r["yback"] - 0.5 and bb.max.Y < r["yfront"] + 0.5 and bb.min.X > r["x0"] - 0.5 and bb.max.X < r["x1"] + 0.5 \
            and bb.min.Z > r["z0"] - 0.5 and bb.max.Z < r["z1"] + 0.5:
        return "radar"
    return "wire"


FONT = "'Segoe UI', system-ui, sans-serif"
INK = "#111111"
RED = "#D7261E"
STYLE = {"button": "#F2F2F2", "screw": "#8C8C8C", "tray": "#E0E0E0", "head": "#D2D2D2", "body": "#EDEDED", "lid": "#C8C8C8", "bank": "#6E6E6E", "radar": RED, "screen": "#2B2B2B",
         "pcb": "#A8A8A8", "standoff": "#B8A16A", "parts": "#BDBDBD", "wire": RED, "cable": "#7A7A7A"}
HATCHED = ("body", "lid", "tray", "head")


def rdp(pts, tol):
    """Ramer-Douglas-Peucker on an open polyline of (x, y); returns the kept points."""
    if len(pts) < 3:
        return pts
    a, b = np.array(pts[0]), np.array(pts[-1])
    P = np.array(pts[1:-1])
    ab = b - a
    L2 = float(ab @ ab)
    if L2 < 1e-12:
        dist = np.hypot(*(P - a).T)
    else:
        t = np.clip(((P - a) @ ab) / L2, 0, 1)
        dist = np.hypot(*(P - (a + t[:, None] * ab)).T)
    i = int(dist.argmax())
    if dist[i] <= tol:
        return [pts[0], pts[-1]]
    return rdp(pts[:i + 2], tol)[:-1] + rdp(pts[i + 1:], tol)


def faces_to_path(faces, tf):
    d = []
    for f in faces:
        for w in [f.outer_wire(), *f.inner_wires()]:
            pts = [tf(p.Y, p.Z) for p in (w.position_at(t) for t in np.linspace(0, 1, 160))][:-1]   # closed: last == first
            k = len(pts) // 2                   # split the loop in two so RDP has a real baseline
            keep = rdp(pts[:k + 1], 0.15)[:-1] + rdp(pts[k:] + [pts[0]], 0.15)[:-1]
            d.append("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in keep) + " Z")
    return " ".join(d)


MARGIN, LFS, LGAP = 250, 21, 30   # label margin each side (px), label font size, min vertical gap


def make(x, parts, marks, labels):
    plane = Plane.YZ.offset(x)
    y0, y1, z0, z1 = H.OUT["y0"] - 6, H.Y_FRONT + 6, H.HEAD["z0"] - 6, H.Z_RIM + H.LID_T + 6
    W, Hh = (y1 - y0) * SCALE, (z1 - z0) * SCALE
    tf = lambda y, z: ((y - y0) * SCALE + MARGIN, (z1 - z) * SCALE)  # noqa: E731
    TW = W + 2 * MARGIN
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {TW:.0f} {Hh + 40:.0f}" font-family="{FONT}">',
           '<defs><pattern id="hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="5" stroke="#999" stroke-width="0.5"/></pattern></defs>',
           '<rect width="100%" height="100%" fill="#fff"/>']
    for kind, shape in parts:
        bb = shape.bounding_box()
        if not (bb.min.X <= x <= bb.max.X):
            continue
        try:
            sec = section(shape, section_by=plane)
        except Exception:
            continue
        fs = sec.faces()
        if fs:
            d = faces_to_path(fs, tf)
            out.append(f'<path d="{d}" fill="{STYLE[kind]}" fill-rule="evenodd" stroke="none"/>')
            if kind in HATCHED:
                out.append(f'<path d="{d}" fill="url(#hatch)" fill-rule="evenodd" stroke="none"/>')
            out.append(f'<path d="{d}" fill="none" fill-rule="evenodd" stroke="{INK}" stroke-width="0.8" stroke-linejoin="round"/>')
    # labels: a leader from each feature point out to a text label in the left or right margin,
    # stacked by height on each side so leaders never cross
    pts = [(tf(*m[:2]), t) for m, t in zip(marks, labels)]
    for side in ("L", "R"):
        grp = sorted([p for p in pts if (p[0][0] < MARGIN + W / 2) == (side == "L")], key=lambda p: p[0][1])
        ys, prev = [], -1e9
        for (ax, ay), _ in grp:
            prev = max(ay, prev + LGAP, 18.0)
            ys.append(prev)
        if ys and ys[-1] > Hh + 10:                    # pack upward if the stack runs off the bottom
            ys[-1] = Hh + 10
            for i in range(len(ys) - 2, -1, -1):
                ys[i] = min(ys[i], ys[i + 1] - LGAP)
        for ((ax, ay), t), ly in zip(grp, ys):
            ex = MARGIN - 12 if side == "L" else MARGIN + W + 12
            tx, anc = (ex - 6, "end") if side == "L" else (ex + 6, "start")
            out.append(f'<line x1="{ax:.1f}" y1="{ay:.1f}" x2="{ex:.1f}" y2="{ly:.1f}" stroke="{INK}" stroke-width="1"/>'
                       f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="2.5" fill="{INK}"/>'
                       f'<text x="{tx:.1f}" y="{ly + LFS * 0.35:.1f}" font-size="{LFS}" fill="{INK}" text-anchor="{anc}">{t}</text>')
    # 10 mm scale bar
    sx, sy = MARGIN + W - 20 - 10 * SCALE, Hh + 28
    out.append(f'<line x1="{sx}" y1="{sy}" x2="{sx + 10 * SCALE}" y2="{sy}" stroke="{INK}" stroke-width="1.5"/>'
               f'<text x="{sx}" y="{sy - 6}" font-size="16" fill="#555">10 mm</text></svg>')
    return "\n".join(out)


def main():
    DOCS.mkdir(exist_ok=True)
    hp = H.build()
    parts = [(k, hp[k]) for k in ("body", "lid", "tray", "head")]
    parts += [("button", p) for k, p in button.parts().items()]
    parts += [("screw", p) for k, p in hardware.parts().items() if not k.startswith("insert")]
    parts += [("standoff", p) for k, p in hardware.parts().items() if k.startswith("insert")]
    for s in import_step(str(CAD / "assembly" / "radar-device-harness.step")).solids():
        parts.append((harness_kind(s.bounding_box()), s))
    board = import_step(str(CAD / "waveshare-esp32-s3-touch-lcd-4.3" / "esp32-s3-touch-lcd-4_3.stp"))
    for s in board.solids():
        bb = s.bounding_box()
        if bb.size.X < 0.8 and bb.size.Y < 0.8:
            continue
        parts.append((classify_board(bb), s))
    # feature points (y, z) that get a label; in a 4-tuple the old label position is unused
    by = H.BTN["y"]
    yr = (H.RAD["y0"] + H.RAD["y1"]) / 2                  # radar PCB (upright, in the head)
    zt = (H.TRAY["z0"] + H.TRAY["z1"]) / 2                # tray plate
    zb = (H.BANK["z0"] + H.BANK["z1"]) / 2                # bank
    zh = H.TRAY["z0"] + H.TRAY["head_dz"] + 1.5           # board screw head
    cuts = [(H.RAD_XC, [(40.0, 6.3), (-10, 4.2), (0, -2.9), (yr, -8.0, 26.0, -8.0),
                        ((H.RAD["y1"] + H.Y_WIN) / 2, -17.7), ((H.Y_WIN + H.Y_FRONT) / 2, -17.7, 48.3, -9.0),
                        (31.45, -37.4, 22.0, -36.0), (28.5, -30.0, 18.0, -32.5), (31.4, -42.5, 22.0, -44.0),
                        (-33.2, zt, -26, zt + 3.4), (-2.5, zb), (0, H.Z_FLOOR - 1.0)]),
            (49.0, [(33.0, 6.3), (-32.47, -5.7, -42, -4.5), (-32.47, zh, -42, zh + 0.5), (27.53, zh + 2, 21, zh + 1.5),
                    (8.0, H.BANK["z1"] + 0.25, 8.0, -9.5), (-2.5, zb), (33.9, -17)]),
            (H.BTN["x"], [(by + 10.0, 7.3, by + 13.5, 11.0), (by, 6.2), (by + 8.5, 3.0, by + 14.0, 0.5),
                          (by + 7.0, 0.0, by + 14.0, -5), (by, -9), (by + 0.5, -20.6, by + 7.5, -24), (1.53, H.CHARGE["z"]),
                          (-18.5, H.BANK["z0"] + 7.0), (-37.7, -10)])]
    labels = [["lid / bezel", "screen glass", "board PCB", "HLK-LD2450, upright", "6.2 mm air gap (λ/2)",
               "3.85 mm wall (λ/2)", "ZH1.5 plug", "head shelf", "radar wires", "board tray on foam",
               "power bank", "body, 2 mm walls"],
              ["lid", "board standoff", "tray post, M3×6 screw", "tray post (4 in all)", "foam pad", "power bank", "top wall"],
              ["thumb dish, 28 mm", "button head", "3.5 mm boss (Ø20)", "button nut", "button body, 23 mm", "pins + wire space",
               "USB-C charging tunnel", "USB cable, 90° plug", "body"]]
    for (x, marks), labs in zip(cuts, labels):
        assert len(marks) == len(labs)
        (DOCS / f"section-x{int(x)}.svg").write_text(make(x, parts, marks, labs), encoding="utf-8")
        print("wrote", f"section-x{int(x)}.svg")


if __name__ == "__main__":
    main()
