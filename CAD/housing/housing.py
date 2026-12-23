"""Housing v4 (see PROMPT.md). build123d, units mm, Waveshare STEP frame (+Z = screen side, +Y = top edge).

v4: the radar is now the HLK-LD2450 (44 x 15). Its +-60 deg azimuth plane contains the PCB's short
axis, so the module stands upright (long side along Z) to give a left/right fan when the device is held
flat with the top edge pointing forward. 44 mm does not fit the 33.8 mm interior, so the radar lives in
a separate printed HEAD at the top-edge centre: a bay with a chin below the back. The head drops into a
notch in the body's top wall and floor, its wedge flanges rest on sloped pockets in the rim, and the lid
(with a front tab) clamps it. The antenna face sits 6.2 mm (half a wavelength) behind the head's 3.85 mm
half-wave front wall, and nothing printed sits in the +-60 x +-35 deg beam.

Second sensor (combined mode): the head's right side holds an HLK-LD2410B (35 x 7), upright beside the
LD2450, antennas in the same plane (6.2 mm behind the same wall), outside the LD2450's beam and with its own
+-60 x +-60 deg beam clear. It talks to the board through an SC16IS750 I2C-to-UART bridge breakout
(SparkFun BOB-09981 outline, 27.9 x 22.9 x 1.6) standing in a slotted cradle in the left grip; the bridge
sits on the I2C header.

The screen still fills the face: the case is only as tall as the board, with about 3 mm bezels. The board
screws onto a printed TRAY that rests on the power bank; the lid clamps the glass from above. Both ends
are free for round, console-style grips. The on/off button sits under the right thumb.

Run: C:/Users/ymima/tools/b3dvenv/Scripts/python.exe housing.py
Writes body, lid, tray and head .stl/.step next to this file.
"""

from pathlib import Path

from build123d import (Align, Axis, Box, Cone, Cylinder, Plane, Polygon, Pos, Rectangle, RectangleRounded, Rot,
                       Sphere, export_step, export_stl, extrude, fillet)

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

# HLK-LD2450 PCB (1.3 thick) standing upright in the head: antenna face +Y, TX end up, RX end (ZH1.5
# socket, plug entering from below) down. Front parts to yfront, back parts (socket) to yback.
RAD = dict(x0=-6.9, x1=8.1, y0=33.3, y1=34.6, yfront=35.65, yback=29.55, z0=-39.7, z1=4.3)
RAD_XC, RAD_ZC = (RAD["x0"] + RAD["x1"]) / 2, (RAD["z0"] + RAD["z1"]) / 2      # 0.6, -17.7
APERTURE = dict(x0=-4.8, x1=4.75, z0=-36.6, z1=-1.9, y=RAD["y1"] + 0.05)     # TX + RX patch area
BEAM_AZ, BEAM_EL = 60.0, 35.0       # manual: azimuth +-60 (across the PCB), pitch +-35 (along it)
# board tray: rests on a 0.5 mm foam pad on the bank, posts up to the board's standoffs (M3x6 from below)
TRAY = dict(x0=-52.5, x1=52.5, y0=-36.2, y1=31.5, z0=BANK["z1"] + 0.5, z1=BANK["z1"] + 1.7, rim=6.0, post_d=9.0,
            head_dz=1.0)   # screw head bottom sits 1.0 above the tray bottom
LAMBDA = 299.792458 / 24.125                        # 12.43 mm in air
RADOME_H = round(LAMBDA / 2, 2)     # 6.21: half a wavelength (LD2450 manual section 9: integer multiples
                                    # of half a wavelength, +-1.2 mm)
EPS_R = 2.6                         # PETG relative permittivity (estimate; confirm with the supplier)
FRONT_T = round(LAMBDA / 2 / EPS_R ** 0.5, 2)       # half wavelength in PETG = 3.85

# cavity (inner) extents
X_IN0, X_IN1 = -100.5, 100.5        # bank centred; grips at both ends
Y_IN0 = -36.7                       # bank -36.47, board -36.48
Y_IN1 = 32.01                       # board top edge 31.78
Z_FLOOR = BANK["z0"] - CLR          # floor top
Z_RIM = GLASS_TOP                   # body rim = glass top; lid sits on it
Z_TOP = Z_RIM + LID_T               # lid top surface
R_IN = R_V - WALL

Y_WIN = round(RAD["y1"] + RADOME_H, 2)      # 40.81: inside of the head's front wall
Y_FRONT = round(Y_WIN + FRONT_T, 2)         # 44.66: outside of it
# HLK-LD2410B (PCB 35 x 7 x 1.0) upright beside the LD2450: PCB x 10..17, antenna face at the same
# y 34.6, pin end (5 holes, 1.27 pitch) down. Model -> device: x = 13.5 + my, y = 33.6 + mz, z = -20.1 + mx.
OPT = dict(x0=10.0, x1=17.0, y0=33.6, y1=34.6, z0=-37.6, z1=-2.6, xc=13.5, zc=-20.1, pin_z=-36.62,
           yfront=35.5, yback=32.0)
OPT_APERTURE = dict(x0=11.5, x1=15.5, z0=-31.6, z1=-8.6, y=OPT["y1"] + 0.05)   # its two patch antennas
OPT_BEAM = 60.0                     # LD2410B manual: detection angle +-60 (taken as +-60 in both planes)
# SC16IS750 I2C-to-UART bridge breakout (SparkFun BOB-09981: 1.10 x 0.90 in = 27.9 x 22.9 mm, 1.6 mm PCB, two
# 11-pin 0.1 in rows along the long edges, SMD parts on one face). It stands upright in the left grip, long side
# along y, parts facing the end wall (-x), wires soldered in from the back (+x).
BRIDGE = dict(x0=-86.0, x1=-84.4, y0=-11.95, y1=15.95, z0=-28.9, z1=-6.0, yc=2.0, parts=1.7)
BRIDGE_ROW_Z = BRIDGE["z1"] - 1.27                   # top row of holes (the wires' row)
BRIDGE_POSTS = dict(x0=-88.6, x1=-81.8, slot0=-86.2, slot1=-84.2, top=-14.0, depth=1.0)
# radar head: outer x -19.5..30.5 (2 mm side walls; the right side holds the LD2410B), chin to
# z -45.3, rear chin wall y 25.25..27.25, shelf z -31..-29 that fills the body's floor notch (the bank rests on it)
HEAD = dict(x0=-19.5, x1=30.5, xi0=-17.5, xi1=28.5, y_back=25.25, y_main=Y_IN1, z0=-45.3, z_in=-43.3,
            shelf0=-31.0, shelf1=Z_FLOOR, n0=-19.7, n1=30.7, fl_y0=32.21, fl_y1=34.66, fl_z=0.8, edge_r=1.2,
            chin_c=3.8, front_c=2.0)
HEAD_XC = (HEAD["x0"] + HEAD["x1"]) / 2
# cradle posts: the PCB edges sit in slots, 0.2 mm short of the slot bottom. The middle post holds the
# LD2450's right edge and the LD2410B's left edge.
POST_Y = dict(back=32.2, slot0=33.2, slot1=34.7, front=35.6, opt_slot0=33.5)
POST_BASE = RAD["z0"] - 0.05                         # the LD2450 rests on the post bases
OPT_BASE = OPT["z0"] - 0.05                          # the LD2410B rests on its post bases
LIPS_Z = ((POST_BASE, -37.6), (-0.9, RAD["z1"]))     # front lips only outside the LD2450 beam
OPT_LIPS_Z = ((OPT_BASE, -33.5), (-6.7, RAD["z1"]))  # outside the LD2410B beam
SHELF_SLOT = (-4.4, 5.5, RAD["yback"] - 0.2, Y_IN1 + 0.01)   # x0, x1, y0, y1: socket x -4.0..5.1 + plug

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


def prism_yz(pts, x0, x1):
    """(y, z) outline extruded from x0 to x1 (placed by its bounding box, as prism_xz)."""
    s = extrude(Plane.YZ * Polygon(*pts, align=None), x1 - x0)
    return Pos(x0 - s.bounding_box().min.X, 0, 0) * s


def prism_xz(pts, y0, y1):
    """(x, z) outline extruded from y0 to y1 (the face normal, and so the extrude direction, follows the
    outline's winding, so place the result by its bounding box)."""
    s = extrude(Plane.XZ * Polygon(*pts, align=None), y1 - y0)
    return Pos(0, y0 - s.bounding_box().min.Y, 0) * s


OUT = dict(x0=X_IN0 - WALL, x1=X_IN1 + WALL, y0=Y_IN0 - WALL, y1=Y_IN1 + FRONT_T,
           z0=Z_FLOOR - FLOOR, z1=Z_RIM)


def rounded_slab(x0, x1, y0, y1, r, z0, z1):
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, z0) * extrude(RectangleRounded(x1 - x0, y1 - y0, r), z1 - z0)


def outer_solid(z0, z1):
    return rounded_slab(OUT["x0"], OUT["x1"], OUT["y0"], OUT["y1"], R_V, z0, z1)


def cavity(z0, z1, inset=0.0, r=R_IN):
    return rounded_slab(X_IN0 + inset, X_IN1 - inset, Y_IN0 + inset, Y_IN1 - inset, r - inset, z0, z1)


def flange(s, grow=0.0, top=Z_RIM):
    """Wedge flange on the head's side (s = -1 left, +1 right): 45 deg underside, top flush with the rim.
    grow > 0 gives the matching rim pocket in the body (that much clearance)."""
    h = HEAD
    xw = -h["x0"] if s < 0 else h["x1"]               # this side's wall
    off = xw - h["fl_z"] + grow * 2 ** 0.5            # underside: z = |x| - off (45 deg), 0.8 at the wall
    x_in = xw - 0.2 - 0.3 * (grow > 0)                # overlaps the head wall / the notch
    pts = [(x_in, x_in - off), (top + off, top), (x_in, top)]
    return prism_xz([(s * x, z) for x, z in pts], h["fl_y0"] - grow, h["fl_y1"] + grow)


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

    # radar head notch: through the top wall, and through the floor where the head's shelf goes
    n0, n1 = HEAD["n0"], HEAD["n1"]
    body -= box(n0, n1, Y_IN1 - 0.01, OUT["y1"] + 1, OUT["z0"] - 1, Z_RIM + 1)
    body -= box(n0, n1, HEAD["y_back"] - 0.2, Y_IN1 + 0.01, OUT["z0"] - 1, Z_FLOOR + R_B - FLOOR + 0.1)  # + inner fillet
    for s in (-1, 1):                                                    # sloped rim pockets for the flanges
        body -= flange(s, grow=0.2, top=Z_RIM + 0.5)

    # cradle for the SC16IS750 bridge in the left grip: two posts with vertical slots for the PCB's short
    # edges (0.8 mm in); the board stands on the slot bottoms, the lid's keeper rib stops it rising
    br, bp = BRIDGE, BRIDGE_POSTS
    for ya, yb, s0, s1 in ((br["y0"] - 2.5, br["y0"] + 0.8, br["y0"] - 0.2, br["y0"] + bp["depth"]),
                           (br["y1"] - 0.8, br["y1"] + 2.5, br["y1"] - bp["depth"], br["y1"] + 0.2)):
        post = box(bp["x0"], bp["x1"], ya, yb, Z_FLOOR - 0.5, bp["top"])
        post -= box(bp["slot0"], bp["slot1"], s0, s1, br["z0"] - 0.05, bp["top"] + 1)
        body += post
    return body


def make_head():
    """Radar head: a bay with 2 mm side walls, a 3.85 mm half-wave front wall 6.21 mm in front of the
    antennas, and a chin below the back. The chin's rear edge has a 3.8 mm 45 deg chamfer and its front edge
    a 2 mm one; its shelf (z -31..-29) fills the body's floor notch. Two slotted posts hold the module's
    long edges; the module rests on the post bases, so the ZH1.5 plug under it carries no load. The top
    is open: the module (plug and wires attached) slides down into the slots, and the lid tab closes it.
    The right side is the LD2410B bay (the middle post has a second slot, plus a right post).
    Prints upright, chin down, no supports (45 deg flanges and chamfers, short bridges only)."""
    h = HEAD
    c, fc = h["chin_c"], h["front_c"]
    yb, ym, z0 = h["y_back"], h["y_main"], h["z0"]
    outer = prism_yz([(yb, h["shelf1"]), (yb, z0 + c), (yb + c, z0), (Y_FRONT - fc, z0), (Y_FRONT, z0 + fc),
                      (Y_FRONT, Z_RIM), (ym, Z_RIM), (ym, h["shelf1"])], h["x0"], h["x1"])
    front = [e for e in outer.edges().filter_by(Axis.Z) if abs(e.center().Y - Y_FRONT) < 0.01]
    outer = fillet(front, h["edge_r"])
    # hollow: the rear chamfer is kept 2 mm thick (inner line offset by 2 * sqrt 2 along the 45 deg normal)
    t = 2.0
    k = c + t * 2 ** 0.5 - 2 * t                     # inner chamfer leg, 3.83
    zi = h["z_in"]
    yi = yb + t
    hollow = prism_yz([(yi, h["shelf0"]), (yi, zi + k), (yi + k, zi), (Y_WIN, zi), (Y_WIN, Z_RIM + 1),
                       (ym - 0.5, Z_RIM + 1), (ym - 0.5, h["shelf1"]), (ym, h["shelf1"]), (ym, h["shelf0"])],
                      h["xi0"], h["xi1"])
    head = outer - hollow
    # slot in the shelf: the radar's ZH1.5 socket and plug pass down through it when the module goes in
    head -= box(*SHELF_SLOT, h["shelf0"] - 0.1, h["shelf1"] + 0.1)
    # relief in the shelf's front edge for the LD2410B's SOT-89 regulator (it reaches back to y 32.0)
    head -= box(OPT["x0"] + 1.75, OPT["x0"] + 5.25, Y_IN1 - 0.6, Y_IN1 + 0.01, h["shelf0"] - 0.1, h["shelf1"] + 0.1)
    for s in (-1, 1):
        head += flange(s)

    # cradle: slotted posts from the floor; webs tie the outer posts to the side walls at the top
    p = POST_Y
    lo = zi - 0.1

    def lips(x0, x1, zs):
        return [box(x0, x1, p["slot1"] - 0.01, p["front"], lo if za in (POST_BASE, OPT_BASE) else za, zb)
                for za, zb in zs]
    # left post: LD2450 left edge
    post = box(-9.6, -6.1, p["back"], p["slot1"], lo, RAD["z1"])
    for l in lips(-9.6, -6.1, LIPS_Z):
        post += l
    post -= box(-7.1, -6.0, p["slot0"], p["slot1"], POST_BASE, RAD["z1"] + 1)
    head += post + box(h["xi0"] - 0.1, -9.59, p["back"], p["slot0"], -4.0, RAD["z1"])
    # middle post: LD2450 right edge (slot x 7.2..8.3) and LD2410B left edge (slot x 9.8..10.9, with a
    # rear relief so the LD2410B's back parts pass); lips outside both beams
    post = box(7.3, 10.8, p["back"], p["slot1"], lo, RAD["z1"])
    for l in lips(7.3, 10.8, LIPS_Z) + lips(9.0, 10.8, OPT_LIPS_Z):
        post += l
    post -= box(7.2, 8.3, p["slot0"], p["slot1"], POST_BASE, RAD["z1"] + 1)
    post -= box(9.8, 10.9, p["opt_slot0"], p["slot1"], OPT_BASE, RAD["z1"] + 1)
    post -= box(10.3, 10.9, p["back"] - 0.1, p["opt_slot0"] + 0.01, OPT_BASE, RAD["z1"] + 1)
    head += post
    # right post: LD2410B right edge, tied to the right wall at the top
    post = box(16.2, 19.7, p["back"], p["slot1"], lo, RAD["z1"])
    for l in lips(16.2, 19.7, OPT_LIPS_Z):
        post += l
    post -= box(16.1, 17.2, p["opt_slot0"], p["slot1"], OPT_BASE, RAD["z1"] + 1)
    post -= box(16.1, 16.7, p["back"] - 0.1, p["opt_slot0"] + 0.01, OPT_BASE, RAD["z1"] + 1)
    head += post + box(19.69, h["xi1"] + 0.1, p["back"], p["slot0"], -4.0, RAD["z1"])
    return head


def dish(x, y, d, depth):
    rs = ((d / 2) ** 2 + depth ** 2) / (2 * depth)
    return Pos(x, y, Z_TOP - depth + rs) * Rot(90, 0, 0) * Sphere(rs)


def make_tray():
    """Board tray: a frame on the power bank (0.5 mm foam pad between) and 4 posts up to the board's
    standoffs (M3x6 cap screws from below, heads recessed). The radar now lives in the head, so the tray
    is a plain frame with a centre rib. The board's lowest parts (z -12.1) clear the tray top (-13.1), and
    the radar wires run between them. Prints flat, no supports."""
    t = TRAY
    plate = box(t["x0"], t["x1"], t["y0"], t["y1"], t["z0"], t["z1"])
    w = t["rim"]
    plate -= box(t["x0"] + w, t["x1"] - w, t["y0"] + w, t["y1"] - w, t["z0"] - 1, t["z1"] + 1)   # lighten
    plate += box(-1.5, 1.5, t["y0"], t["y1"], t["z0"], t["z1"])                                  # centre rib
    tray = plate
    for x, y in STANDOFFS:
        post = Pos(x, y, t["z0"]) * Cylinder(t["post_d"] / 2, STANDOFF_BOT - t["z0"], align=UP)
        post &= box(x - 9, x + 9, Y_IN0 + 0.25, Y_IN1 - 0.25, t["z0"] - 1, STANDOFF_BOT + 1)   # clear of the walls
        tray += post
    for x, y in STANDOFFS:                                           # holes last, through post and plate
        tray -= Pos(x, y, t["z0"] - 1) * Cylinder(M3_CLR / 2, 12, align=UP)
        tray -= Pos(x, y, t["z0"] - 1) * Cylinder(5.8 / 2, 1 + t["head_dz"] + 3.0 + 0.2, align=UP)   # head pocket
    return tray


def make_lid():
    lid = outer_solid(Z_RIM, Z_TOP)
    lid = fillet(lid.edges().group_by(Axis.Z)[-1], R_T)                 # rounded top edge
    # front tab over the radar head (rounded front corners and top edges)
    tab = rounded_slab(HEAD["x0"], HEAD["x1"], OUT["y1"] - 1.86, Y_FRONT, HEAD["edge_r"], Z_RIM, Z_TOP)
    tab = fillet(tab.edges().group_by(Axis.Z)[-1], 1.0)
    lid += tab
    # keeper rib behind the LD2410B (behind its antenna plane, so out of both beams): stops it rising
    lid += box(OPT["x0"] + 1.0, OPT["x1"] - 1.0, 32.3, OPT["y0"] - 0.1, OPT["z1"] + 0.5, Z_RIM + 0.01)
    # keeper rib over the SC16IS750 bridge in the left grip (0.5 above its top edge)
    lid += box(BRIDGE["x0"] - 0.4, BRIDGE["x1"] + 0.4, BRIDGE["yc"] - 6.0, BRIDGE["yc"] + 6.0, BRIDGE["z1"] + 0.5,
               Z_RIM + 0.01)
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
    return {"body": make_body(), "lid": make_lid(), "tray": make_tray(), "head": make_head()}


if __name__ == "__main__":
    for name, part in build().items():
        export_stl(part, str(HERE / f"{name}.stl"), tolerance=0.02, angular_tolerance=0.2)
        export_step(part, str(HERE / f"{name}.step"))
        bb = part.bounding_box()
        print(name, "valid" if part.is_valid else "INVALID", "solids", len(part.solids()),
              "bbox", [round(v, 2) for v in (bb.min.X, bb.max.X, bb.min.Y, bb.max.Y, bb.min.Z, bb.max.Z)],
              "vol cm3", round(part.volume / 1000, 1))
