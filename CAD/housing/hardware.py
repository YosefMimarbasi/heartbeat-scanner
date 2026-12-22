"""Off-the-shelf hardware, modelled in place so the assembly, the tests and the 3D guide show every part.

  insert    4 x M3 heat-set insert, 4.6 OD x 5.7 long (Ruthex-type; hole in the body is 4.0)
  lidscrew  4 x M3x10 countersunk socket screw, DIN 7991 / ISO 10642 (lid -> inserts), heads flush
  bscrew    4 x M3x6 socket head cap screw, DIN 912 / ISO 4762 (lid feet -> board standoffs)

Run directly to write housing/hardware/*.step.
"""

from build123d import Align, Cone, Cylinder, Pos, RegularPolygon, extrude

import housing as H

UP = (Align.CENTER, Align.CENTER, Align.MIN)
INSERT = dict(od=4.6, l=5.7, bore=3.0)
CSK = dict(dk=6.0, k=1.7, d=2.9, l=10.0)       # countersunk screw: overall length = 10
CAP = dict(dk=5.5, k=3.0, d=2.9, l=6.0)        # cap screw: length under the head = 6
HEX = dict(csk=2.0, cap=2.5)                   # hex key sizes


def hex_recess(x, y, z_top, key, depth):
    return Pos(x, y, z_top - depth) * extrude(RegularPolygon(key / 3 ** 0.5, 6), depth + 0.01)


def insert(x, y):
    z1 = H.OUT["z1"]                                   # pressed in flush with the top of the boss
    s = Pos(x, y, z1 - INSERT["l"]) * Cylinder(INSERT["od"] / 2 - 0.15, INSERT["l"], align=UP)
    for zc in (1.2, 3.4):                              # two knurl bands
        s += Pos(x, y, z1 - INSERT["l"] + zc) * Cylinder(INSERT["od"] / 2, 1.4, align=UP)
    return s - Pos(x, y, z1 - INSERT["l"] - 1) * Cylinder(INSERT["bore"] / 2, INSERT["l"] + 2, align=UP)


def lid_screw(x, y):
    zt = H.Z_TOP
    head = Pos(x, y, zt - CSK["k"]) * Cone(CSK["d"] / 2 + 0.05, CSK["dk"] / 2, CSK["k"], align=UP)
    shank = Pos(x, y, zt - CSK["l"]) * Cylinder(CSK["d"] / 2, CSK["l"] - CSK["k"] + 0.01, align=UP)
    return head + shank - hex_recess(x, y, zt, HEX["csk"], 1.2)


def board_screw(x, y):
    zb = H.BANK["z1"] + 0.3                            # head bottom, 0.3 inside the foot's counterbore
    head = Pos(x, y, zb) * Cylinder(CAP["dk"] / 2, CAP["k"], align=UP)
    shank = Pos(x, y, zb + CAP["k"] - 0.01) * Cylinder(CAP["d"] / 2, CAP["l"] + 0.01, align=UP)
    recess = Pos(x, y, zb - 0.01) * extrude(RegularPolygon(HEX["cap"] / 3 ** 0.5, 6), 2.0)   # key from below
    return head + shank - recess


def parts():
    out = {}
    for i, (x, y, _) in enumerate(H.BOSSES):
        out[f"insert{i}"] = insert(x, y)
        out[f"lidscrew{i}"] = lid_screw(x, y)
    for i, (x, y) in enumerate(H.STANDOFFS):
        out[f"bscrew{i}"] = board_screw(x, y)
    return out


if __name__ == "__main__":
    from pathlib import Path

    from build123d import Compound, export_step
    d = Path(__file__).resolve().parent / "hardware"
    d.mkdir(exist_ok=True)
    p = parts()
    for kind in ("insert", "lidscrew", "bscrew"):
        shapes = [v for k, v in p.items() if k.startswith(kind)]
        assert all(s.is_valid for s in shapes), kind
        export_step(Compound(shapes), str(d / f"{kind}.step"))
    print("wrote", sorted(f.name for f in d.iterdir()))
