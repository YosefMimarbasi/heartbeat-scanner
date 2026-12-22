"""Interference check: housing parts vs every component, plug, wire and cable.

Run: C:/Users/ymima/tools/b3dvenv/Scripts/python.exe check.py
"""

from pathlib import Path

from build123d import Align, Cylinder, Pos, Rot, import_step

import housing as H

CAD = Path(__file__).resolve().parent.parent


def solids_of(path):
    return list(import_step(str(path)).solids())


def switch_envelope():
    s = H.SWITCH
    body = Pos(H.X_IN1 - 30, s["y"], s["z"]) * Rot(0, 90, 0) * Cylinder(7.0, 30, align=(Align.CENTER, Align.CENTER, Align.MIN))
    nut = Pos(H.X_IN1 - 3, s["y"], s["z"]) * Rot(0, 90, 0) * Cylinder(9.0, 3, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return [body + nut]


def overlap(a, b):
    ba, bb = a.bounding_box(), b.bounding_box()
    if (ba.max.X < bb.min.X or bb.max.X < ba.min.X or ba.max.Y < bb.min.Y or bb.max.Y < ba.min.Y
            or ba.max.Z < bb.min.Z or bb.max.Z < ba.min.Z):
        return 0.0
    inter = a & b
    return inter.volume if inter else 0.0


def main():
    parts = {"body": H.make_body(), "lid": H.make_lid()}
    groups = {
        "harness (radar, bank+USB-A plug zone, plugs, wires, USB cable)":
            solids_of(CAD / "assembly" / "radar-device-harness.step"),
        "waveshare board": solids_of(CAD / "waveshare-esp32-s3-touch-lcd-4.3" / "esp32-s3-touch-lcd-4_3.stp"),
        "on/off button envelope": switch_envelope(),
    }
    worst = 0.0
    for pname, part in parts.items():
        for gname, sols in groups.items():
            vols = [overlap(part, s) for s in sols]
            hits = [(v, i) for i, v in enumerate(vols) if v > 1e-3]
            total = sum(vols)
            worst = max(worst, total)
            print(f"{pname:5s} vs {gname}: {len(hits)} hits, overlap {total:.3f} mm3")
            for v, i in sorted(hits, reverse=True)[:6]:
                bb = sols[i].bounding_box()
                print(f"      {v:.3f} mm3 at x {bb.min.X:.1f}..{bb.max.X:.1f} y {bb.min.Y:.1f}..{bb.max.Y:.1f} "
                      f"z {bb.min.Z:.1f}..{bb.max.Z:.1f}")
    print("RESULT:", "PASS" if worst < 1e-3 else "FAIL")


if __name__ == "__main__":
    main()
