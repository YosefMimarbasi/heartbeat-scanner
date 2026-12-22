"""Housing v1 (see PROMPT.md). build123d, units mm, Waveshare STEP frame.

Run: C:/Users/ymima/tools/b3dvenv/Scripts/python.exe housing.py
Writes body.stl/.step and lid.stl/.step next to this file.
"""

from pathlib import Path

from build123d import (Align, Axis, Box, Cylinder, Location, Pos, Rot, chamfer, export_step,
                       export_stl, fillet)

HERE = Path(__file__).resolve().parent
C = (Align.CENTER, Align.CENTER, Align.CENTER)
MIN = (Align.MIN, Align.MIN, Align.MIN)

# ---------------- parameters ----------------
WALL, FLOOR, LID_T = 2.0, 2.0, 2.5
CLR = 0.2                      # clearance to power bank
R_OUT = 4.0                    # outer vertical edge radius

GLASS_TOP = 4.8
BANK = dict(x0=53.0 - 149.0, x1=53.0, y0=-2.47 - 34.0, y1=-2.47 + 34.0, z0=-28.0, z1=-14.0)
STANDOFFS = [(sx * 49.0, sy) for sx in (-1, 1) for sy in (-32.47, 27.53)]
STANDOFF_BOT = -7.7

# radar: PCB plane y 40..41 (antenna side +Y, front parts to y 41.9), x -37.5..-2.5, z -10.5..-3.5
RAD = dict(x0=-37.5, x1=-2.5, y0=40.0, y1=41.0, yfront=41.9, z0=-10.5, z1=-3.5)
RADOME_GAP, RADOME_T = 2.0, 0.8

# cavity (inner) extents
X_IN0 = BANK["x0"] - 1.0           # -97
X_IN1 = 99.0                       # room for the USB cable loop
Y_IN0 = -37.5
Y_IN1 = RAD["yfront"] + RADOME_GAP  # 43.9
Z_FLOOR = BANK["z0"] - CLR          # floor top
Z_RIM = GLASS_TOP                   # body rim = glass top; lid sits on it

SWITCH = dict(y=20.0, z=-9.0, hole=12.2)
CHARGE = dict(y=-2.47 + 4.0, z=BANK["z0"] + 7.0, w=13.5, h=8.0)
WINDOW = dict(w=97.5, h=60.0, cy=(-35.94 + 31.13) / 2)
INSERT_HOLE, BOSS_D, BOSS_DEPTH = 4.0, 8.0, 7.0
M3_CLR, M3_HEAD = 3.4, 6.2


def box(x0, x1, y0, y1, z0, z1):
    return Pos(x0, y0, z0) * Box(x1 - x0, y1 - y0, z1 - z0, align=MIN)


OUT = dict(x0=X_IN0 - WALL, x1=X_IN1 + WALL, y0=Y_IN0 - WALL, y1=Y_IN1 + WALL,
           z0=Z_FLOOR - FLOOR, z1=Z_RIM)
BOSSES = [(X_IN0 + 4, Y_IN0 + 4, True), (X_IN0 + 4, Y_IN1 - 4, False),
          (X_IN1 - 4, Y_IN0 + 4, False), (X_IN1 - 4, Y_IN1 - 4, False)]  # (x, y, hanging?)


def rounded_block(z0, z1):
    b = box(OUT["x0"], OUT["x1"], OUT["y0"], OUT["y1"], z0, z1)
    return fillet(b.edges().filter_by(Axis.Z), R_OUT)


def make_body():
    body = rounded_block(OUT["z0"], OUT["z1"])
    body -= box(X_IN0, X_IN1, Y_IN0, Y_IN1, Z_FLOOR, OUT["z1"] + 1)

    # power-bank pocket: side ribs to 0.2 mm, end stop at -X, port-side stops at +X
    b = BANK
    rib_h = (Z_FLOOR, b["z1"] - 4)
    for x in (-80, -40, 0, 35):
        body += box(x, x + 6, Y_IN0, b["y0"] - CLR, *rib_h)            # -Y wall ribs
    body += box(b["x0"] + 2, b["x1"] - 2, b["y1"] + CLR, b["y1"] + CLR + 1.6, *rib_h)  # +Y rail
    body += box(X_IN0, b["x0"] - CLR, b["y0"] + 8, b["y1"] - 8, *rib_h)  # -X end stop
    for y0, y1 in ((b["y0"], b["y0"] + 6), (b["y1"] - 6, b["y1"])):
        body += box(b["x1"] + CLR, b["x1"] + CLR + 2, y0, y1, Z_FLOOR, b["z0"] + 4)  # +X stops

    # radar cradle: floor fin with groove, +X end post with groove
    r = RAD
    fin = box(r["x0"] + 3, r["x1"] - 1, r["y0"] - 1.2, r["y1"] + 1.2, Z_FLOOR, r["z0"] + 0.5)  # 0.5 groove: parts sit 0.5 above edge
    fin -= box(r["x0"], r["x1"], r["y0"] - 0.15, r["y1"] + 0.15, r["z0"], r["z0"] + 1)
    post = box(r["x1"] - 0.8, r["x1"] + 2.5, r["y0"] - 1.2, r["y1"] + 1.2, Z_FLOOR, r["z1"])
    post -= box(r["x1"] - 0.8, r["x1"] + 0.15, r["y0"] - 0.15, r["y1"] + 0.15, r["z0"] - 1, r["z1"] + 1)
    body += fin + post

    # radar window: thin section in the +Y wall in front of the antennas
    body -= box(r["x0"] - 1, r["x1"] + 1, Y_IN1 + RADOME_T, OUT["y1"] + 1, r["z0"] - 1.5, r["z1"] + 1.5)

    # on/off button hole (+X wall)
    body -= Pos(X_IN1 + WALL / 2, SWITCH["y"], SWITCH["z"]) * Rot(0, 90, 0) * Cylinder(SWITCH["hole"] / 2, WALL + 2)

    # charging access: opening + guide tunnel to the bank's USB-C input
    c = CHARGE
    tun = box(b["x1"] + 5, X_IN1, c["y"] - c["w"] / 2 - 1.2, c["y"] + c["w"] / 2 + 1.2,
              c["z"] - c["h"] / 2 - 1.2, c["z"] + c["h"] / 2 + 1.2)
    tun -= box(b["x1"] + 4, X_IN1 + WALL + 1, c["y"] - c["w"] / 2, c["y"] + c["w"] / 2,
               c["z"] - c["h"] / 2, c["z"] + c["h"] / 2)
    body += tun
    body -= box(X_IN1 - 1, X_IN1 + WALL + 1, c["y"] - c["w"] / 2, c["y"] + c["w"] / 2,
                c["z"] - c["h"] / 2, c["z"] + c["h"] / 2)

    # lid screw bosses with heat-set insert holes
    for x, y, hanging in BOSSES:
        z0 = -13.0 if hanging else Z_FLOOR   # hanging boss stops 1 mm above the bank
        boss = Pos(x, y, z0) * Cylinder(BOSS_D / 2, OUT["z1"] - z0, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # tie boss into the corner walls
        sx = -1 if x < 0 else 1
        sy = -1 if y < 0 else 1
        web = box(min(x, x + sx * 4.5), max(x, x + sx * 4.5), min(y, y + sy * 4.5), max(y, y + sy * 4.5), z0, OUT["z1"])
        boss += web
        body += boss
        body -= Pos(x, y, OUT["z1"] - BOSS_DEPTH) * Cylinder(INSERT_HOLE / 2, BOSS_DEPTH + 1, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return body


def make_lid():
    lid = rounded_block(Z_RIM, Z_RIM + LID_T)
    w = WINDOW
    lid -= box(-w["w"] / 2, w["w"] / 2, w["cy"] - w["h"] / 2, w["cy"] + w["h"] / 2, Z_RIM - 1, Z_RIM + LID_T + 1)

    # board hangers: leg beside each corner, foot under the standoff, pad down onto the bank
    for x, y in STANDOFFS:
        s = 1 if x > 0 else -1
        leg_x0, leg_x1 = sorted((s * 53.5, s * 56.5))
        foot_x0, foot_x1 = sorted((s * 45.0, s * 56.5))
        leg = box(leg_x0, leg_x1, y - 3.5, y + 3.5, STANDOFF_BOT - 3.0, Z_RIM)
        foot = box(foot_x0, foot_x1, y - 3.5, y + 3.5, BANK["z1"] + CLR, STANDOFF_BOT)
        hanger = leg + foot
        hanger -= Pos(x, y, BANK["z1"]) * Cylinder(M3_CLR / 2, 10, align=(Align.CENTER, Align.CENTER, Align.MIN))
        hanger -= Pos(x, y, BANK["z1"]) * Cylinder(M3_HEAD / 2, STANDOFF_BOT - 3.0 - BANK["z1"],
                                                     align=(Align.CENTER, Align.CENTER, Align.MIN))
        lid += hanger

    # rib pressing the radar's top PCB edge
    r = RAD
    lid += box(r["x0"] + 6, r["x1"] - 6, r["y0"] - 0.1, r["y1"] + 0.1, r["z1"], Z_RIM)

    # screw holes to the body bosses
    for x, y, _ in BOSSES:
        lid -= Pos(x, y, Z_RIM - 1) * Cylinder(M3_CLR / 2, LID_T + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return lid


if __name__ == "__main__":
    body, lid = make_body(), make_lid()
    for name, part in (("body", body), ("lid", lid)):
        export_stl(part, str(HERE / f"{name}.stl"), tolerance=0.02, angular_tolerance=0.2)
        export_step(part, str(HERE / f"{name}.step"))
        bb = part.bounding_box()
        print(name, "valid" if part.is_valid else "INVALID", "size", round(bb.size.X, 1), round(bb.size.Y, 1),
              round(bb.size.Z, 1), "vol cm3", round(part.volume / 1000, 1))
