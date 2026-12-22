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

DOCS = CAD / "docs"
SCALE = 4.0  # px per mm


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
    if bb.min.X > 52 and bb.size.X > 35 and bb.size.Y > 15:
        return "keep"
    r = H.RAD
    if bb.min.Y > r["y0"] - 1.5 and bb.min.X > r["x0"] - 0.5 and bb.max.X < r["x1"] + 0.5 \
            and bb.min.Z > r["z0"] - 0.5 and bb.max.Z < r["z1"] + 0.5:
        return "radar"
    return "wire"


STYLE = {"button": "#c9ccd2", "keep": "#f5d0d0", "body": "#3b4250", "lid": "#5d6676", "bank": "#20242b", "radar": "#2230c8", "screen": "#111827",
         "pcb": "#1f7a3a", "standoff": "#c9a227", "parts": "#8a8f99", "wire": "#d33"}


def faces_to_path(faces, tf):
    d = []
    for f in faces:
        for w in [f.outer_wire(), *f.inner_wires()]:
            pts = [w.position_at(t) for t in np.linspace(0, 1, 160)]
            d.append("M" + " L".join(f"{tf(p.Y, p.Z)[0]:.1f},{tf(p.Y, p.Z)[1]:.1f}" for p in pts) + " Z")
    return " ".join(d)


def make(x, parts, marks):
    plane = Plane.YZ.offset(x)
    y0, y1, z0, z1 = H.OUT["y0"] - 6, H.OUT["y1"] + 6, H.OUT["z0"] - 6, H.Z_RIM + H.LID_T + 6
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
    for n, (my, mz) in enumerate(marks, 1):
        cx, cy = tf(my, mz)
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
    parts = [("body", H.make_body()), ("lid", H.make_lid())]
    parts += [("button", p) for k, p in button.parts().items()]
    for s in import_step(str(CAD / "assembly" / "radar-device-harness.step")).solids():
        parts.append((harness_kind(s.bounding_box()), s))
    board = import_step(str(CAD / "waveshare-esp32-s3-touch-lcd-4.3" / "esp32-s3-touch-lcd-4_3.stp"))
    for s in board.solids():
        bb = s.bounding_box()
        if bb.size.X < 0.8 and bb.size.Y < 0.8:
            continue
        parts.append((classify_board(bb), s))
    # callout positions (y, z); their meanings are listed in docs/guide.html
    cuts = [(-20.0, [(-30, 6.3), (0, 1.0), (-20, -2.9), (0, -21), (-38.5, -18), (34.5, -6.5), (41.2, -14),
                     (49.3, -14), (34.5, -23.5), (30.0, 0.5), (44.0, 2.0)]),
            (49.0, [(-20, 6.3), (-32.47, -5.7), (-32.47, -11), (27.53, -11), (-1.4, -9), (-20, -21), (49.3, -18)]),
            (75.0, [(28.5, 7.3), (16, 9.3), (4, 3.0), (25.5, -0.5), (16, -8), (16, -21), (1.5, -21),
                    (-10, -5), (-38.5, -18)])]
    for x, marks in cuts:
        (DOCS / f"section-x{int(x)}.svg").write_text(make(x, parts, marks), encoding="utf-8")
        print("wrote", f"section-x{int(x)}.svg")


if __name__ == "__main__":
    main()
