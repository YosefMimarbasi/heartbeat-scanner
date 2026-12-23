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


STYLE = {"button": "#c9ccd2", "screw": "#9aa0a8", "tray": "#4b8f8c", "head": "#7a5c3a", "body": "#3b4250", "lid": "#5d6676", "bank": "#20242b", "radar": "#2230c8", "screen": "#111827",
         "pcb": "#1f7a3a", "standoff": "#c9a227", "parts": "#8a8f99", "wire": "#d33", "cable": "#6b7280"}


def faces_to_path(faces, tf):
    d = []
    for f in faces:
        for w in [f.outer_wire(), *f.inner_wires()]:
            pts = [w.position_at(t) for t in np.linspace(0, 1, 160)]
            d.append("M" + " L".join(f"{tf(p.Y, p.Z)[0]:.1f},{tf(p.Y, p.Z)[1]:.1f}" for p in pts) + " Z")
    return " ".join(d)


def make(x, parts, marks):
    plane = Plane.YZ.offset(x)
    y0, y1, z0, z1 = H.OUT["y0"] - 6, H.Y_FRONT + 6, H.HEAD["z0"] - 6, H.Z_RIM + H.LID_T + 6
    W, Hh = (y1 - y0) * SCALE, (z1 - z0) * SCALE
    tf = lambda y, z: ((y - y0) * SCALE, (z1 - z) * SCALE)  # noqa: E731
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.0f} {Hh + 40:.0f}" font-family="sans-serif">',
           f'<rect width="100%" height="100%" fill="#fafafa"/>']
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
            out.append(f'<path d="{faces_to_path(fs, tf)}" fill="{STYLE[kind]}" fill-rule="evenodd" '
                       f'stroke="#000" stroke-width="0.6"/>')
    # callouts: (y, z) puts the number on the feature; (y, z, ly, lz) puts it at (ly, lz) with a leader
    for n, m in enumerate(marks, 1):
        px, pz = m[:2]
        ly, lz = m[2:] if len(m) == 4 else m[:2]
        cx, cy = tf(ly, lz)
        if len(m) == 4:
            ax, ay = tf(px, pz)
            out.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{ax:.1f}" y2="{ay:.1f}" stroke="#f28c28" stroke-width="2"/>'
                       f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="3" fill="#f28c28" stroke="#fff" stroke-width="1"/>')
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="10" fill="#f28c28" stroke="#fff" stroke-width="2"/>'
                   f'<text x="{cx:.1f}" y="{cy + 4.5:.1f}" font-size="13" font-weight="bold" fill="#fff" '
                   f'text-anchor="middle">{n}</text>')
    # 10 mm scale bar
    sx, sy = W - 20 - 10 * SCALE, Hh + 28
    out.append(f'<line x1="{sx}" y1="{sy}" x2="{sx + 10 * SCALE}" y2="{sy}" stroke="#000" stroke-width="2"/>'
               f'<text x="{sx}" y="{sy - 6}" font-size="11">10 mm</text></svg>')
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
    # callout positions (y, z); their meanings are listed in docs/guide.html
    # numbering matches the legends in docs/guide.html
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
    for x, marks in cuts:
        (DOCS / f"section-x{int(x)}.svg").write_text(make(x, parts, marks), encoding="utf-8")
        print("wrote", f"section-x{int(x)}.svg")


if __name__ == "__main__":
    main()
