"""Housing v3 (see PROMPT.md). build123d, units mm, Waveshare STEP frame (+Z = screen side, +Y = top edge).

v3: the screen fills the face. The case is only as tall as the board (74.5 mm), with about 3 mm bezels.
The board screws onto a printed TRAY (also the radar cradle) that rests on the power bank; the lid clamps
the glass from above. The radar stands under the board's top edge, 6.2 mm (half a wavelength) behind a
3.85 mm half-wave top wall. The power bank is centred, so both ends are free for round, console-style
grips. The on/off button sits under the right thumb, with a matching thumb rest on the left.

Run: C:/Users/ymima/tools/b3dvenv/Scripts/python.exe housing.py
Writes body, lid and tray .stl/.step next to this file.
"""

from pathlib import Path

from build123d import (Align, Axis, Box, Cone, Cylinder, Pos, Rectangle, RectangleRounded, Rot, Sphere,
                       export_step, export_stl, extrude, fillet)

HERE = Path(__file__).resolve().parent
MIN = (Align.MIN, Align.MIN, Align.MIN)
UP = (Align.CENTER, Align.CENTER, Align.MIN)   # centred in XY, growing up from z

# ---------------- parameters ----------------
WALL, FLOOR, LID_T = 2.0, 2.0, 3.0
CLR = 0.2                       # clearance to the power bank
R_V, R_B, R_T = 32.0, 4.0, 1.5  # outer radii: round grip ends (plan), bottom edge, lid top edge

GLASS_TOP = 4.8
GLASS = dict(w=105.42, h=67.07, cy=(-35.94 + 31.13) / 2)       # cover glass, from the Waveshare drawing
BANK = dict(x0=-74.5, x1=74.5, y0=-2.47 - 34.0, y1=-2.47 + 34.0, z0=-28.8, z1=-14.8)   # centred
STANDOFFS = [(sx * 49.0, sy) for sx in (-1, 1) for sy in (-32.47, 27.53)]
STANDOFF_BOT = -7.7

# radar PCB (1.0 thick) standing under the board's top edge, antennas facing +Y; front parts to yfront,
# back parts to yback; it sits between the board (a part over it ends at z -5.6) and the bank (top -14.8)
RAD = dict(x0=-44.0, x1=-9.0, y0=24.8, y1=25.8, yfront=26.7, yback=23.2, z0=-12.8, z1=-5.8)
# board tray: rests on a 0.5 mm foam pad on the bank, posts up to the board's standoffs (M3x6 from below)
TRAY = dict(x0=-52.5, x1=52.5, y0=-36.2, y1=31.5, z0=BANK["z1"] + 0.5, z1=BANK["z1"] + 1.7, rim=6.0, post_d=9.0,
            head_dz=1.0)   # screw head bottom sits 1.0 above the tray bottom
ANTENNAS_X = (RAD["x0"] + 8.5, RAD["x0"] + 26.5)   # patch centres (model: +-9 mm about the PCB centre)
LAMBDA = 299.792458 / 24.125                        # 12.43 mm in air
RADOME_H = round(LAMBDA / 2, 2)     # 6.21: half a wavelength. Datasheet 8.3 prefers 1 or 1.5 wavelengths
                                    # "if there is enough space"; half-wave multiples keep the wall echo in phase
EPS_R = 2.6                         # PETG relative permittivity (estimate; confirm with the supplier)
FRONT_T = round(LAMBDA / 2 / EPS_R ** 0.5, 2)       # half wavelength in PETG = 3.85

# cavity (inner) extents
X_IN0, X_IN1 = -100.5, 100.5        # bank centred; grips at both ends
Y_IN0 = -36.7                       # bank -36.47, board -36.48
Y_IN1 = round(RAD["y1"] + RADOME_H, 2)   # 32.01; board top edge 31.78
Z_FLOOR = BANK["z0"] - CLR          # floor top
Z_RIM = GLASS_TOP                   # body rim = glass top; lid sits on it
Z_TOP = Z_RIM + LID_T               # lid top surface
R_IN = R_V - WALL

# on/off button: YJ-GQ12BF-10EZ (12 mm flat-head latching, ring LED); see button.py
BTN = dict(x=81.0, y=16.0, hole=12.2, head_d=13.9, head_h=1.6, pocket=14.6, panel=3.5, boss_d=20.0)
DISH = dict(d=28.0, depth=2.0)      # thumb dish, sphere cap
THUMB_REST = (-BTN["x"], BTN["y"])
CHARGE = dict(y=-2.47 + 4.0, z=BANK["z0"] + 7.0, w=13.5, h=8.0)
WINDOW = dict(w=GLASS["w"] - 3.0, h=GLASS["h"] - 3.0, cy=GLASS["cy"], bevel=1.5)   # 1.5 mm lip on the glass
INSERT_HOLE, BOSS_D, BOSS_DEPTH = 4.0, 9.0, 8.5
M3_CLR, M3_HEAD, CSK_D = 3.4, 6.2, 6.9   # foot screws: M3 cap head; lid screws: M3 countersunk
BOSSES = [(-94.0, 14.0), (-94.0, -18.0), (96.0, 12.0), (96.5, -4.0)]   # clear of the bank, cable and button


def box(x0, x1, y0, y1, z0, z1):
    return Pos(x0, y0, z0) * Box(x1 - x0, y1 - y0, z1 - z0, align=MIN)


OUT = dict(x0=X_IN0 - WALL, x1=X_IN1 + WALL, y0=Y_IN0 - WALL, y1=Y_IN1 + FRONT_T,
           z0=Z_FLOOR - FLOOR, z1=Z_RIM)


def rounded_slab(x0, x1, y0, y1, r, z0, z1):
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, z0) * extrude(RectangleRounded(x1 - x0, y1 - y0, r), z1 - z0)


def outer_solid(z0, z1):
    return rounded_slab(OUT["x0"], OUT["x1"], OUT["y0"], OUT["y1"], R_V, z0, z1)


def cavity(z0, z1, inset=0.0, r=R_IN):
    return rounded_slab(X_IN0 + inset, X_IN1 - inset, Y_IN0 + inset, Y_IN1 - inset, r - inset, z0, z1)


def make_body():
    shell = outer_solid(OUT["z0"], OUT["z1"])
    shell = fillet(shell.edges().group_by(Axis.Z)[0], R_B)               # rounded bottom edge
    hollow = cavity(Z_FLOOR, OUT["z1"] + 1)
    hollow = fillet(hollow.edges().group_by(Axis.Z)[0], R_B - FLOOR)     # keeps the 2 mm wall even
    body = shell - hollow
    trim = shell                                                         # features never poke outside

    feats = []
    b = BANK
    # power-bank pocket: the long walls hold it in y; an end wall at -X; port-side stops at +X
    feats.append(box(b["x0"] - CLR - 2.5, b["x0"] - CLR, b["y0"] + 8, b["y1"] - 8, Z_FLOOR - 0.5, b["z1"] - 4))
    for y0, y1 in ((b["y0"], b["y0"] + 6), (b["y1"] - 6, b["y1"])):
        feats.append(box(b["x1"] + CLR, b["x1"] + CLR + 2, y0, y1, Z_FLOOR - 0.5, b["z0"] + 4))

    # charging access: guide tunnel to the bank's USB-C input
    c = CHARGE
    feats.append(box(b["x1"] + 5, X_IN1 + 0.5, c["y"] - c["w"] / 2 - 1.2, c["y"] + c["w"] / 2 + 1.2,
                     c["z"] - c["h"] / 2 - 1.2, c["z"] + c["h"] / 2 + 1.2))

    # lid screw posts (heat-set inserts), each tied to the nearest end wall
    for x, y in BOSSES:
        s = -1 if x < 0 else 1
        post = Pos(x, y, Z_FLOOR - 0.5) * Cylinder(BOSS_D / 2, OUT["z1"] - Z_FLOOR + 0.5, align=UP)
        post += box(min(x, x + s * 9), max(x, x + s * 9), y - BOSS_D / 2, y + BOSS_D / 2, Z_FLOOR - 0.5, OUT["z1"])
        feats.append(post)

    for f in feats:
        body += f & trim
    # holes last, so no feature fills them
    body -= box(b["x1"] + 4, X_IN1 + WALL + 1, c["y"] - c["w"] / 2, c["y"] + c["w"] / 2,
                c["z"] - c["h"] / 2, c["z"] + c["h"] / 2)
    for x, y in BOSSES:
        body -= Pos(x, y, OUT["z1"] - BOSS_DEPTH) * Cylinder(INSERT_HOLE / 2, BOSS_DEPTH + 1, align=UP)
    return body


def dish(x, y, d, depth):
    rs = ((d / 2) ** 2 + depth ** 2) / (2 * depth)
    return Pos(x, y, Z_TOP - depth + rs) * Rot(90, 0, 0) * Sphere(rs)


def make_tray():
    """Board tray: a frame on the power bank (0.5 mm foam pad between), 4 posts up to the board's standoffs
    (M3x6 cap screws from below, heads recessed), and the radar cradle under the board's top edge: a slotted
    rail for the radar's bottom edge and two slotted posts (one just inside the pin end, one at the far end).
    The board's lowest parts (z -12.1) clear the tray top (-13.1). Prints flat, no supports."""
    t, r = TRAY, RAD
    plate = box(t["x0"], t["x1"], t["y0"], t["y1"], t["z0"], t["z1"])
    w = t["rim"]
    plate -= box(t["x0"] + w, t["x1"] - w, t["y0"] + w, r["y0"] - 4.0, t["z0"] - 1, t["z1"] + 1)   # lighten
    plate -= box(r["x1"] + 6.0, t["x1"] - w, r["y0"] - 4.0 - 0.01, t["y1"] - w, t["z0"] - 1, t["z1"] + 1)
    plate += box(-1.5, 1.5, t["y0"], t["y1"], t["z0"], t["z1"])                                  # centre rib
    reach = Y_IN1 - r["y1"]                                 # keep the plate out of the beam
    plate -= box(ANTENNAS_X[0] - 2.5 - reach - 1, ANTENNAS_X[1] + 2.5 + reach + 1, r["y1"] + 1.2, t["y1"] + 1,
                 t["z0"] - 1, t["z1"] + 1)
    tray = plate
    for x, y in STANDOFFS:
        post = Pos(x, y, t["z0"]) * Cylinder(t["post_d"] / 2, STANDOFF_BOT - t["z0"], align=UP)
        post &= box(x - 9, x + 9, Y_IN0 + 0.25, Y_IN1 - 0.25, t["z0"] - 1, STANDOFF_BOT + 1)   # clear of the walls
        tray += post
    y0, y1 = r["y0"] - 1.2, r["y1"] + 1.2
    rail = box(r["x0"] + 3.5, r["x1"] + 2.0, y0, y1, t["z1"] - 0.1, r["z0"] + 0.45)           # radar rail
    rail -= Pos((r["x0"] + r["x1"]) / 2, y1, r["z0"] + 0.45) * Rot(45, 0, 0) * Box(r["x1"] - r["x0"] + 8, 1.0, 1.0)
    tray += rail                                                     # (chamfered front edge clears the beam)
    for xa, xb in ((r["x0"] + 1.7, r["x0"] + 3.0), (r["x1"] - 0.8, r["x1"] + 2.0)):
        tray += box(xa, xb, y0, y1, t["z1"] - 0.1, r["z1"])                                     # slotted posts
    tray -= box(r["x0"] - 1, r["x1"] + 0.15, r["y0"] - 0.15, r["y1"] + 0.15, r["z0"] - 0.05, r["z1"] + 1)
    for x, y in STANDOFFS:                                           # holes last, through post and plate
        tray -= Pos(x, y, t["z0"] - 1) * Cylinder(M3_CLR / 2, 12, align=UP)
        tray -= Pos(x, y, t["z0"] - 1) * Cylinder(5.8 / 2, 1 + t["head_dz"] + 3.0 + 0.2, align=UP)   # head pocket
    return tray


def make_lid():
    lid = outer_solid(Z_RIM, Z_TOP)
    lid = fillet(lid.edges().group_by(Axis.Z)[-1], R_T)                 # rounded top edge
    w = WINDOW
    lid -= box(-w["w"] / 2, w["w"] / 2, w["cy"] - w["h"] / 2, w["cy"] + w["h"] / 2, Z_RIM - 1, Z_TOP + 1)
    lid -= Pos(0, w["cy"], Z_TOP - w["bevel"]) * extrude(Rectangle(w["w"], w["h"]), w["bevel"] + 0.01, taper=-44.9)

    # locating lip inside the body walls (0.2 play), only at the grip ends: the glass fills the middle
    lip = cavity(Z_RIM - 2.0, Z_RIM + 0.01, inset=0.2) - cavity(Z_RIM - 3, Z_RIM + 1, inset=1.4)
    lip -= box(-58.0, 58.0, Y_IN0 - 1, Y_IN1 + 1, Z_RIM - 3, Z_RIM + 1)
    for x, y in BOSSES:
        lip -= box(x - 6.0, x + 6.0, y - 6.0, y + 6.0, Z_RIM - 3, Z_RIM)
    lid += lip

    # on/off button: boss under the lid is the 3.5 mm mounting panel; head sits in a pocket in a thumb dish
    bx, by = BTN["x"], BTN["y"]
    lid += Pos(bx, by, Z_RIM - BTN["panel"]) * Cylinder(BTN["boss_d"] / 2, BTN["panel"] + 0.01, align=UP)
    lid -= dish(bx, by, DISH["d"], DISH["depth"])
    lid -= Pos(bx, by, Z_RIM) * Cylinder(BTN["pocket"] / 2, LID_T + 1, align=UP)
    lid -= Pos(bx, by, Z_RIM - BTN["panel"] - 1) * Cylinder(BTN["hole"] / 2, BTN["panel"] + 2, align=UP)
    # left thumb rest (same dish, with a pad underneath so the plate stays >= 1.6 mm)
    tx, ty = THUMB_REST
    lid += Pos(tx, ty, Z_RIM - 1.5) * Cylinder(8.0, 1.51, align=UP)
    lid -= dish(tx, ty, DISH["d"], DISH["depth"])

    # countersunk M3 screw holes to the body posts (heads end up flush)
    for x, y in BOSSES:
        lid -= Pos(x, y, Z_RIM - 1) * Cylinder(M3_CLR / 2, LID_T + 2, align=UP)
        lid -= Pos(x, y, Z_TOP - (CSK_D - M3_CLR) / 2) * Cone(M3_CLR / 2, CSK_D / 2 + 0.6, (CSK_D - M3_CLR) / 2 + 0.6, align=UP)
    return lid


def build():
    return {"body": make_body(), "lid": make_lid(), "tray": make_tray()}


if __name__ == "__main__":
    for name, part in build().items():
        export_stl(part, str(HERE / f"{name}.stl"), tolerance=0.02, angular_tolerance=0.2)
        export_step(part, str(HERE / f"{name}.step"))
        bb = part.bounding_box()
        print(name, "valid" if part.is_valid else "INVALID", "solids", len(part.solids()),
              "size", round(bb.size.X, 1), round(bb.size.Y, 1), round(bb.size.Z, 1),
              "vol cm3", round(part.volume / 1000, 1))
