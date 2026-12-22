"""Housing v2 (see PROMPT.md). build123d, units mm, Waveshare STEP frame (+Z = screen side).

v2 changes: hand-held ergonomics (R10 grip corners, R4 bottom edge, R2 lid edge), on/off button moved to
the lid under the right thumb in a guarded thumb dish, left thumb rest, radar re-mounted to the datasheet
radome rule (12.4 mm antenna-to-wall gap, half-wavelength front wall), countersunk lid screws, lid
locating lip, 9 mm insert bosses.

Run: C:/Users/ymima/tools/b3dvenv/Scripts/python.exe housing.py
Writes body.stl/.step and lid.stl/.step next to this file.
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
R_V, R_B, R_T = 10.0, 4.0, 2.0  # outer radii: vertical grip corners, bottom edge, lid top edge

GLASS_TOP = 4.8
BANK = dict(x0=53.0 - 149.0, x1=53.0, y0=-2.47 - 34.0, y1=-2.47 + 34.0, z0=-28.0, z1=-14.0)
STANDOFFS = [(sx * 49.0, sy) for sx in (-1, 1) for sy in (-32.47, 27.53)]
STANDOFF_BOT = -7.7

# radar PCB (1.0 thick): antenna face y1 faces +Y; front parts to yfront, back parts down to yback
RAD = dict(x0=-37.5, x1=-2.5, y0=34.0, y1=35.0, yfront=35.9, yback=32.4, z0=-17.5, z1=-10.5)
ANTENNAS_X = (-29.0, -11.0)         # patch centres (model: +-9 mm about the PCB centre)
RADOME_H = 12.4                     # antenna to inner wall: 1 wavelength at 24.125 GHz (datasheet 8.3)
EPS_R = 2.6                         # PETG relative permittivity (estimate; datasheet: confirm with supplier)
FRONT_T = round(299.792458 / 24.125 / 2 / EPS_R ** 0.5, 2)   # half wavelength in PETG = 3.85

# cavity (inner) extents
X_IN0 = BANK["x0"] - 1.0            # -97
X_IN1 = 99.0                        # room for the USB cable loop
Y_IN0 = -37.5
Y_IN1 = RAD["y1"] + RADOME_H        # 47.4
Z_FLOOR = BANK["z0"] - CLR          # floor top
Z_RIM = GLASS_TOP                   # body rim = glass top; lid sits on it
Z_TOP = Z_RIM + LID_T               # lid top surface
R_IN = R_V - WALL

# on/off button: YJ-GQ12BF-10EZ (12 mm flat-head latching, ring LED); see button.py
BTN = dict(x=75.0, y=16.0, hole=12.2, head_d=13.9, head_h=1.6, pocket=14.6, panel=3.5, boss_d=30.0)
DISH = dict(d=28.0, depth=2.0)      # thumb dish, sphere cap
THUMB_REST = (-BTN["x"], BTN["y"])
CHARGE = dict(y=-2.47 + 4.0, z=BANK["z0"] + 7.0, w=13.5, h=8.0)
WINDOW = dict(w=97.5, h=60.0, cy=(-35.94 + 31.13) / 2)
INSERT_HOLE, BOSS_D, BOSS_DEPTH, BOSS_INSET = 4.0, 9.0, 8.5, 5.5
M3_CLR, M3_HEAD, CSK_D = 3.4, 6.2, 6.9   # foot screws: M3 socket/pan head; lid screws: M3 countersunk


def box(x0, x1, y0, y1, z0, z1):
    return Pos(x0, y0, z0) * Box(x1 - x0, y1 - y0, z1 - z0, align=MIN)


OUT = dict(x0=X_IN0 - WALL, x1=X_IN1 + WALL, y0=Y_IN0 - WALL, y1=Y_IN1 + FRONT_T,
           z0=Z_FLOOR - FLOOR, z1=Z_RIM)
BOSSES = [(X_IN0 + BOSS_INSET, Y_IN0 + BOSS_INSET, True), (X_IN0 + BOSS_INSET, Y_IN1 - BOSS_INSET, False),
          (X_IN1 - BOSS_INSET, Y_IN0 + BOSS_INSET, False), (X_IN1 - BOSS_INSET, Y_IN1 - BOSS_INSET, False)]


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
    # power-bank pocket: side ribs to 0.2 mm, end stop at -X, port-side stops at +X, +Y rail
    b = BANK
    rib_h = (Z_FLOOR - 0.5, b["z1"] - 4)
    for x in (-80, -40, 0, 35):
        feats.append(box(x, x + 6, Y_IN0 - 1, b["y0"] - CLR, *rib_h))
    feats.append(box(b["x0"] + 2, b["x1"] - 2, b["y1"] + CLR, b["y1"] + CLR + 1.6, *rib_h))
    feats.append(box(X_IN0 - 1, b["x0"] - CLR, b["y0"] + 8, b["y1"] - 8, *rib_h))
    for y0, y1 in ((b["y0"], b["y0"] + 6), (b["y1"] - 6, b["y1"])):
        feats.append(box(b["x1"] + CLR, b["x1"] + CLR + 2, y0, y1, Z_FLOOR - 0.5, b["z0"] + 4))

    # radar cradle: floor fin with a groove for the bottom PCB edge, end post with a groove (non-pin end)
    r = RAD
    fin = box(r["x0"] + 3, r["x1"] - 1, r["y0"] - 1.2, r["y1"] + 1.2, Z_FLOOR - 0.5, r["z0"] + 0.45)
    fin -= box(r["x0"], r["x1"], r["y0"] - 0.15, r["y1"] + 0.15, r["z0"] - 0.05, r["z0"] + 1)
    fin -= Pos((r["x0"] + r["x1"]) / 2, r["y1"] + 1.2, r["z0"] + 0.45) * Rot(45, 0, 0) * Box(r["x1"] - r["x0"] + 2, 0.75, 0.75)
    post = box(r["x1"] - 0.8, r["x1"] + 2.5, r["y0"] - 1.2, r["y1"] + 1.2, Z_FLOOR - 0.5, r["z1"])
    post -= box(r["x1"] - 0.8, r["x1"] + 0.15, r["y0"] - 0.15, r["y1"] + 0.15, r["z0"] - 0.05, r["z1"] + 1)
    feats += [fin, post]

    # charging access: guide tunnel to the bank's USB-C input
    c = CHARGE
    feats.append(box(b["x1"] + 5, X_IN1 + 0.5, c["y"] - c["w"] / 2 - 1.2, c["y"] + c["w"] / 2 + 1.2,
                     c["z"] - c["h"] / 2 - 1.2, c["z"] + c["h"] / 2 + 1.2))

    # lid screw bosses (heat-set inserts); the one over the bank hangs on a 45-degree cone
    for x, y, hanging in BOSSES:
        z0 = -5.5 if hanging else Z_FLOOR - 0.5
        boss = Pos(x, y, z0) * Cylinder(BOSS_D / 2, OUT["z1"] - z0, align=UP)
        sx, sy = (-1 if x < 0 else 1), (-1 if y < 0 else 1)
        boss += box(min(x, x + sx * 9), max(x, x + sx * 9), min(y, y + sy * 9), max(y, y + sy * 9), z0, OUT["z1"])
        if hanging:
            boss += Pos(x, y, z0 - (BOSS_D / 2 - 0.5)) * Cone(0.5, BOSS_D / 2, BOSS_D / 2 - 0.5, align=UP)  # 45 deg, no support
        feats.append(boss)

    for f in feats:
        body += f & trim
    # holes last, so no feature fills them
    body -= box(b["x1"] + 4, X_IN1 + WALL + 1, c["y"] - c["w"] / 2, c["y"] + c["w"] / 2,
                c["z"] - c["h"] / 2, c["z"] + c["h"] / 2)
    for x, y, _ in BOSSES:
        body -= Pos(x, y, OUT["z1"] - BOSS_DEPTH) * Cylinder(INSERT_HOLE / 2, BOSS_DEPTH + 1, align=UP)
    return body


def dish(x, y, d, depth):
    rs = ((d / 2) ** 2 + depth ** 2) / (2 * depth)
    return Pos(x, y, Z_TOP - depth + rs) * Rot(90, 0, 0) * Sphere(rs)


def make_lid():
    lid = outer_solid(Z_RIM, Z_TOP)
    lid = fillet(lid.edges().group_by(Axis.Z)[-1], R_T)                 # rounded top edge
    w = WINDOW
    lid -= box(-w["w"] / 2, w["w"] / 2, w["cy"] - w["h"] / 2, w["cy"] + w["h"] / 2, Z_RIM - 1, Z_TOP + 1)
    lid -= Pos(0, w["cy"], Z_TOP - 1.0) * extrude(Rectangle(w["w"], w["h"]), 1.01, taper=-44.9)  # bevel

    # locating lip: hangs inside the body walls with 0.2 mm play
    lip = cavity(Z_RIM - 2.0, Z_RIM + 0.01, inset=0.2) - cavity(Z_RIM - 3, Z_RIM + 1, inset=1.4)
    for x, y, _ in BOSSES:
        lip -= box(x - 6.0, x + 6.0, y - 6.0, y + 6.0, Z_RIM - 3, Z_RIM)
        lip -= box(min(x, x + 12 * (1 if x > 0 else -1)), max(x, x + 12 * (1 if x > 0 else -1)),
                   min(y, y + 12 * (1 if y > 0 else -1)), max(y, y + 12 * (1 if y > 0 else -1)), Z_RIM - 3, Z_RIM)
    lip -= box(-55.0, 55.0, Y_IN0 - 1, Y_IN0 + 3, Z_RIM - 3, Z_RIM)     # board glass edge reaches y -36.4 here
    lid += lip

    # board hangers: leg beside each corner, foot under the standoff (M3x6 up into the standoff)
    for x, y in STANDOFFS:
        s = 1 if x > 0 else -1
        leg = box(*sorted((s * 53.5, s * 56.5)), y - 3.5, y + 3.5, STANDOFF_BOT - 3.0, Z_RIM + 0.01)
        foot = box(*sorted((s * 45.0, s * 56.5)), y - 4.6, y + 4.6, BANK["z1"] + CLR, STANDOFF_BOT)   # 1.5 mm round the head
        hanger = leg + foot
        hanger -= Pos(x, y, BANK["z1"]) * Cylinder(M3_CLR / 2, 10, align=UP)
        hanger -= Pos(x, y, BANK["z1"]) * Cylinder(M3_HEAD / 2, STANDOFF_BOT - 3.0 - BANK["z1"], align=UP)
        lid += hanger

    # rib that comes down onto the radar's top edge (groove holds the PCB edge)
    r = RAD
    rib = box(r["x0"] + 6, r["x1"] - 6, r["y0"] - 1.0, r["y1"] + 1.0, r["z1"] - 0.4, Z_RIM + 0.01)
    rib -= box(r["x0"], r["x1"], r["y0"] - 0.15, r["y1"] + 0.15, r["z1"] - 1, r["z1"] + 0.05)
    lid += rib

    # on/off button: boss under the lid is the 3.5 mm mounting panel; head sits in a pocket in a thumb dish
    bx, by = BTN["x"], BTN["y"]
    lid += Pos(bx, by, Z_RIM - BTN["panel"]) * Cylinder(BTN["boss_d"] / 2, BTN["panel"] + 0.01, align=UP)
    lid -= dish(bx, by, DISH["d"], DISH["depth"])
    lid -= Pos(bx, by, Z_RIM) * Cylinder(BTN["pocket"] / 2, LID_T + 1, align=UP)
    lid -= Pos(bx, by, Z_RIM - BTN["panel"] - 1) * Cylinder(BTN["hole"] / 2, BTN["panel"] + 2, align=UP)
    # left thumb rest (same dish, with a pad underneath so the plate stays >= 2.5 mm)
    tx, ty = THUMB_REST
    lid += Pos(tx, ty, Z_RIM - 1.5) * Cylinder(BTN["boss_d"] / 2, 1.51, align=UP)
    lid -= dish(tx, ty, DISH["d"], DISH["depth"])

    # countersunk M3 screw holes to the body bosses (heads end up flush)
    for x, y, _ in BOSSES:
        lid -= Pos(x, y, Z_RIM - 1) * Cylinder(M3_CLR / 2, LID_T + 2, align=UP)
        lid -= Pos(x, y, Z_TOP - (CSK_D - M3_CLR) / 2) * Cone(M3_CLR / 2, CSK_D / 2 + 0.6, (CSK_D - M3_CLR) / 2 + 0.6, align=UP)
    return lid


def build():
    return {"body": make_body(), "lid": make_lid()}


if __name__ == "__main__":
    for name, part in build().items():
        export_stl(part, str(HERE / f"{name}.stl"), tolerance=0.02, angular_tolerance=0.2)
        export_step(part, str(HERE / f"{name}.step"))
        bb = part.bounding_box()
        print(name, "valid" if part.is_valid else "INVALID", "solids", len(part.solids()),
              "size", round(bb.size.X, 1), round(bb.size.Y, 1), round(bb.size.Z, 1),
              "vol cm3", round(part.volume / 1000, 1))
