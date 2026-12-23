"""Wiring parts + a full fit-check assembly of the radar device.

Run: C:/Users/ymima/tools/cadvenv/Scripts/python.exe make_assembly.py
Units mm. Frame = the Waveshare STEP's own frame:
  +Z = screen side (glass top z=4.8), PCB at z -3.7..-2.1, back parts down to z=-12.1
  +X edge = the two USB-C ports, -X edge = the PH2.0 headers, +Y = top edge.
Connector sizes are standard-part dimensions; routes are a starting layout, not final.
"""

from pathlib import Path

import cadquery as cq

CAD = Path(__file__).resolve().parent.parent
WS = CAD / "waveshare-esp32-s3-touch-lcd-4.3" / "esp32-s3-touch-lcd-4_3.stp"

WIRE_D = 1.1    # 26 AWG PH2.0 pigtail wire, outside diameter
USB_D = 3.8     # typical USB cable outside diameter

# measured from the Waveshare STEP (PH2.0 side-entry headers on the -X edge)
HEADER_X = -52.42           # outer face of the headers
HEADER_Z = (-12.1 + -2.45) / 2
I2C_Y = (-5.74 + 4.26) / 2       # 4-pin: VCC GND SDA SCL
SENSOR_Y = (11.13 + 19.13) / 2   # 3-pin: 3V3 GND AD (AD = GPIO6)
USB_PORT = (52.85, (-6.2 + 3.38) / 2, (-7.0 + -2.84) / 2)  # "USB" USB-C, opening at +X


def _radar_loc():
    """HLK-LD2450 model frame -> device: model +X (RX end) -> -Z, +Y -> -X, +Z (antennas) -> +Y."""
    from OCP.gp import gp_Trsf
    t = gp_Trsf()
    t.SetValues(0, -1, 0, 0.6,
                0, 0, 1, 33.3,
                -1, 0, 0, -17.7)
    return cq.Location(t)


RADAR_LOC = _radar_loc()
# ZH1.5 4-pin plug (7.5 x 3.0 x 6.0), 4.0 mm into the socket, whose mouth faces down at z -38.45
ZH_PLUG = (-3.2, 4.3, 29.95, 32.95, -40.45, -34.45)
# radar pins (manual): 5V, RX, TX, GND; contact x on the device -1.7, -0.2, 1.3, 2.8.
# run = (y, z) along the chin floor; col = (x, y) of the riser; shift_z = where it steps forward;
# turn_z = height of the run under the board; lane_y = its lane; pin_y = header pin; route_x = beside the headers
RADAR_WIRES = {
    "wire_5V_red": dict(exit_x=-1.7, run=(31.4, -41.3), col=(-11.5, 34.0), shift_z=-40.0, turn_z=-8.6,
                        lane_y=21.0, pin_y=I2C_Y + 3.0, route_x=-58.0, color="red"),        # I2C VCC (H8 on 5V)
    "wire_RX_pullup_green": dict(exit_x=-0.2, run=(30.2, -41.3), col=(-11.5, 32.8), shift_z=-38.8, turn_z=-11.0,
                                 lane_y=20.4, pin_y=SENSOR_Y + 2.0, route_x=-61.6, color="green"),   # 10k -> 3V3
    "wire_TX_to_GPIO6_yellow": dict(exit_x=1.3, run=(31.4, -42.5), col=(-12.7, 34.0), shift_z=-40.0, turn_z=-9.8,
                                    lane_y=22.2, pin_y=SENSOR_Y - 2.0, route_x=-60.4, color="yellow"),  # Sensor AD
    "wire_GND_black": dict(exit_x=2.8, run=(30.2, -42.5), col=(-12.7, 32.8), shift_z=-38.8, turn_z=-12.2,
                           lane_y=22.2, pin_y=I2C_Y + 1.0, route_x=-59.2, color="black"),     # I2C GND
}
PULLUP = dict(x0=-40.0, x1=-28.0, y=20.4, z=-11.0, d=2.5)   # 10k resistor in heat-shrink on the RX lane

# ---- optional second sensor (housing v4 LD2410B bay): HLK-LD2410B + I2C-to-UART adapter + 4 wires ----
ADAPTER = (10.5, 25.5, 28.95, 31.95, -41.4, -29.4)          # 15 x 12 x 3 board standing in the chin pocket
OPT_PIN_Z = -36.62                                          # LD2410B pin holes (bottom end)
# LD2410B pins 2..5 (TX, RX, GND, VCC) -> adapter UART side: short straight stubs from the module's back
OPT_STUBS = {"opt_stub_TX": 12.23, "opt_stub_RX": 13.5, "opt_stub_GND": 14.77, "opt_stub_VCC": 16.04}
# adapter I2C side -> board I2C header. The wires leave the adapter's back, run left behind the LD2450's
# socket (corridor y 28.35), step forward and rise beside the radar wires, then run back and along two lanes
# just above the radar wires' lanes (z -6.2 / -7.4, clear of the tray posts and the header plugs), and down
# outboard of them. SDA/SCL go into the I2C plug's free pins; VCC/GND end in a splice beside / above the radar's
# red/black wires before the plug. cz = corridor height, col = riser, zt = height under the board,
# ly = lane, rx = run down beside the headers, hy = header pin, zh = height of the last run, splice = ends short.
OPT_WIRES = {
    "opt_wire_VCC_red": dict(col=(-14.0, 34.0), cz=-34.2, zt=-6.2, ly=20.2, rx=-63.0, hy=I2C_Y + 4.2, zh=HEADER_Z,
                             splice=True, color="red"),
    "opt_wire_GND_black": dict(col=(-14.0, 32.8), cz=-31.8, zt=-7.4, ly=20.2, rx=-64.2, hy=I2C_Y + 1.0,
                               zh=HEADER_Z + 1.2, splice=True, color="black"),
    "opt_wire_SDA_orange": dict(col=(-15.2, 34.0), cz=-35.4, zt=-6.2, ly=21.4, rx=-65.4, hy=I2C_Y - 1.0,
                                zh=HEADER_Z, splice=False, color="orange"),
    "opt_wire_SCL_blue": dict(col=(-15.2, 32.8), cz=-33.0, zt=-7.4, ly=21.4, rx=-66.6, hy=I2C_Y - 3.0, zh=-7.4,
                              splice=False, color="blue"),
}


def _opt_loc():
    """HLK-LD2410B model frame -> device: model +X (away from the pins) -> +Z, +Y -> +X, +Z (antennas) -> +Y."""
    from OCP.gp import gp_Trsf
    t = gp_Trsf()
    t.SetValues(0, 1, 0, 13.5,
                0, 0, 1, 33.6,
                1, 0, 0, -20.1)
    return cq.Location(t)


def build_optional():
    """The optional LD2410B set, in its own file so the main harness stays as built."""
    a = cq.Assembly(name="optional-ld2410b")
    a.add(cq.importers.importStep(str(CAD / "hlk-ld2410b" / "HLK-LD2410B.step")), name="opt_HLK-LD2410B",
          loc=_opt_loc(), color=cq.Color("blue3"))
    x0, x1, y0, y1, z0, z1 = ADAPTER
    a.add(cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0)),
          name="opt_I2C_UART_adapter", color=cq.Color("purple"))
    for name, x in OPT_STUBS.items():
        a.add(wire([(x, 33.55, OPT_PIN_Z), (x, y1 + 0.05, OPT_PIN_Z)]), name=name, color=cq.Color("gray50"))
    plug_back = HEADER_X - 3.0 + 2.0 - 3.0 + 0.6
    for name, w in OPT_WIRES.items():
        (xc, yc), cz, zt, ly, rx, hy, zh = w["col"], w["cz"], w["zt"], w["ly"], w["rx"], w["hy"], w["zh"]
        xe = plug_back - 1.5 if w["splice"] else plug_back
        pts = [(11.0, 28.35, cz), (xc, 28.35, cz), (xc, yc, cz), (xc, yc, zt), (xc, ly, zt), (rx, ly, zt),
               (rx, hy, zt), (rx, hy, zh), (xe, hy, zh)]
        a.add(wire(pts), name=name, color=cq.Color(w["color"]))
    return a


def ph20_plug(n):
    """JST PH 2.0 crimp housing (PHR-n): (2(n-1)+3.9) wide, 4.5 thick, 6.0 long. Mates along +X."""
    return cq.Workplane("XY").box(6.0, 2.0 * (n - 1) + 3.9, 4.5)


def usb_c_plug():
    """USB-C plug: 8.3 x 2.5 metal tongue (6.6 long) + 12 x 6.5 x 18 overmold. Mates along -X."""
    tongue = cq.Workplane("XY").box(6.6, 8.3, 2.5).translate((3.3, 0, 0))
    mold = cq.Workplane("XY").box(18.0, 12.0, 6.5).translate((6.6 + 9.0, 0, 0))
    return tongue.union(mold)


def usb_a_plug_right_angle():
    """90-degree USB-A plug: 12 x 4.5 shell in the port (1 mm showing) + 12 x 16 x 10 overmold, cable out +Z."""
    shell = cq.Workplane("XY").box(1.0, 12.0, 4.5).translate((0.5, 0, 0))
    mold = cq.Workplane("XY").box(12.0, 16.0, 10.0).translate((1.0 + 6.0, 0, 0))
    return shell.union(mold)


def usb_a_plug():
    """USB-A plug: 12 x 4.5 shell (12 long) + 16 x 8 x 25 overmold. Mates along -X."""
    shell = cq.Workplane("XY").box(12.0, 12.0, 4.5).translate((6.0, 0, 0))
    mold = cq.Workplane("XY").box(25.0, 16.0, 8.0).translate((12.0 + 12.5, 0, 0))
    return shell.union(mold)


def wire(points, d=WIRE_D):
    """Round wire swept along a polyline with rounded corners (repeated points are dropped)."""
    points = [p for i, p in enumerate(points) if i == 0 or cq.Vector(p).sub(cq.Vector(points[i - 1])).Length > 1e-6]
    path = cq.Workplane("XY").polyline(points)
    p0, p1 = cq.Vector(points[0]), cq.Vector(points[1])
    plane = cq.Plane(origin=p0, xDir=_perp(p1 - p0), normal=p1 - p0)
    return cq.Workplane(plane).circle(d / 2).sweep(path, transition="round")


def _perp(v):
    a = cq.Vector(0, 0, 1) if abs(v.normalized().z) < 0.9 else cq.Vector(1, 0, 0)
    return v.cross(a).normalized()


def build(board="none"):
    """board: "none" (default; insert the Waveshare STEP yourself at the origin),
    "proxy" (simple blocks, for previews). The full STEP makes a 350 MB file."""
    a = cq.Assembly(name="radar-device-fitcheck")
    if board == "proxy":
        a.add(board_proxy(), name="waveshare_proxy", color=cq.Color("royalblue"))

    # HLK-LD2450 standing upright in the radar head (housing v4): antenna face +Y, TX end up, ZH1.5 socket
    # end down. Model -> device: x = 0.6 - my, y = 33.3 + mz, z = -17.7 - mx (PCB x -6.9..8.1, y 33.3..34.6,
    # z -39.7..4.3; antenna face 6.21 mm behind the head's front wall)
    radar = cq.importers.importStep(str(CAD / "hlk-ld2450" / "HLK-LD2450.step"))
    a.add(radar, name="HLK-LD2450", loc=RADAR_LOC, color=cq.Color("blue3"))

    # power bank under the board, output end at +X
    bank = cq.importers.importStep(str(CAD / "anker-313-powerbank" / "Anker-313-PowerCore-10K.step"))
    bank_top = -14.8
    bank_c = (0.0, -2.47, bank_top - 14.0)                 # housing v3/v4: centred, x -74.5..74.5
    body_only = cq.Workplane("XY").add([s for s in bank.solids().vals() if s.BoundingBox().xlen > 100])
    a.add(body_only, name="Anker313", loc=cq.Location(cq.Vector(*bank_c)), color=cq.Color("gray20"))

    # PH2.0 plugs in the headers (inserted 2.0 into the shroud, body sticks out -X)
    px = HEADER_X - 3.0 + 2.0
    a.add(ph20_plug(4).translate((px, I2C_Y, HEADER_Z)), name="PH2.0_4P_plug_I2C", color=cq.Color("white"))
    a.add(ph20_plug(3).translate((px, SENSOR_Y, HEADER_Z)), name="PH2.0_3P_plug_SensorAD", color=cq.Color("white"))
    # ZH1.5 plug in the radar's socket, mating upward (+Z), wires leaving downward
    zx0, zx1, zy0, zy1, zz0, zz1 = ZH_PLUG
    a.add(cq.Workplane("XY").box(zx1 - zx0, zy1 - zy0, zz1 - zz0, centered=False).translate((zx0, zy0, zz0)),
          name="ZH1.5_4P_plug_radar", color=cq.Color("white"))

    # 4 radar wires: plug -> along the chin floor (-X) -> forward -> up beside the left cradle post ->
    # back (-Y) under the board -> along a lane under the board's top edge (-X) -> beside the headers ->
    # into the PH2.0 plug backs. Each wire has its own height, so none cross.
    plug_back = px - 3.0 + 0.6
    for name, w in RADAR_WIRES.items():
        xe = w["exit_x"]
        (yr, zr), (xc, yc), zs, zt, ly, hy, rx = w["run"], w["col"], w["shift_z"], w["turn_z"], w["lane_y"], w["pin_y"], w["route_x"]
        ye = yr if abs(yr - 31.45) < 0.6 else 31.45          # a 0.05 mm jog would make the sweep fail
        pts = [(xe, ye, zz0 + 0.6), (xe, ye, zr), (xe, yr, zr), (xc, yr, zr), (xc, yr, zs), (xc, yc, zs),
               (xc, yc, zt), (xc, ly, zt), (rx, ly, zt), (rx, hy, zt), (rx, hy, HEADER_Z), (plug_back, hy, HEADER_Z)]
        a.add(wire(pts), name=name, color=cq.Color(w["color"]))
    # 10 kOhm pull-up, inline on the RX wire (radar RX -> 10k -> 3V3), in 2.5 mm heat-shrink
    r = PULLUP
    a.add(cq.Workplane("YZ").circle(r["d"] / 2).extrude(r["x1"] - r["x0"]).translate((r["x0"], r["y"], r["z"])),
          name="RX_pullup_10k_heatshrink", color=cq.Color("goldenrod"))

    # USB: bank USB-A out (90-degree plug, cable up) -> short loop -> board USB-C "USB" port
    ux, uy, uz = USB_PORT
    a.add(usb_c_plug().translate((ux, uy, uz)), name="USB-C_plug", color=cq.Color("gray30"))
    bank_port = (74.5, -2.47 - 16.0, bank_c[2] + 7.0)
    a.add(usb_a_plug_right_angle().translate(bank_port), name="USB-A_plug_90deg", color=cq.Color("gray30"))
    cx = bank_port[0] + 7.0
    pts = [(ux + 24.6, uy, uz), (87.0, uy, uz), (89.5, -8.0, -7.5), (89.5, bank_port[1], -11.0),
           (cx, bank_port[1], -11.0), (cx, bank_port[1], bank_port[2] + 5.0)]
    a.add(wire(pts, USB_D), name="USB_cable_loop", color=cq.Color("gray30"))

    # on/off button wiring (button YJ-GQ12BF-10EZ on the lid at x 75, y 16; pins end at z -18.4).
    # C and NO go to the two ends of the cut red 5 V wire; LED- goes to the cable's GND; LED+ is
    # jumpered to the NO pin (switched 5 V) so the ring lights when the device is on.
    bx, by, pz = 81.0, 16.0, -18.4 - 0.8      # wire ends just under the pins (solder joints)
    sw = {                                     # (pin end, colour, lane offset)
        "USB_switch_wire_C_red": ((bx - 3.8, by, pz), "red", 0.0),
        "USB_switch_wire_NO_red": ((bx + 3.8, by, pz), "red", 1.4),
        "USB_switch_wire_LEDminus_black": ((bx, by - 3.45, pz), "black", 2.8),
    }
    for name, (p0, col, k) in sw.items():
        ly = by + k                            # down below the button, out to x 89, up over the charge tunnel,
        ys = -11.0 - k / 1.4                   # splice point on the cable's sloping run (centre z at ys below)
        zs = -7.5 + (ys + 8.0) * 3.5 / 10.47 - USB_D / 2 / 0.948 - 0.4   # wire end just inside the jacket
        pts = [p0, (p0[0], p0[1], -20.6 - k * 0.3), (p0[0], ly, -20.6 - k * 0.3),   # then along to the
               (88.6 - k * 0.5, ly, -20.6 - k * 0.3), (88.6 - k * 0.5, ly, -13.0),    # splice on the cable
               (88.6 - k * 0.5, ys, -13.0), (89.5, ys, zs)]
        a.add(wire(pts, 1.3), name=name, color=cq.Color(col))
    a.add(wire([(bx, by + 3.45, pz), (bx, by + 3.45, pz - 1.2), (bx + 3.8, by + 1.0, pz - 1.2),
                (bx + 3.8, by, pz - 1.0)], 0.8), name="USB_switch_jumper_LEDplus", color=cq.Color("red"))
    return a


def board_proxy():
    """Rough stand-in for the Waveshare board: glass, PCB, header and USB-C blocks."""
    glass = cq.Workplane("XY").box(105.4, 67.1, 7.6, centered=(True, True, False)).translate((0, -2.4, -2.8))
    pcb = cq.Workplane("XY").box(106.0, 68.0, 1.6, centered=(True, True, False)).translate((0, -2.47, -3.7))
    hdr = cq.Workplane("XY").box(5.0, 31.6, 9.65, centered=(False, False, False)).translate((-52.42, -12.45, -12.1))
    usb = cq.Workplane("XY").box(7.5, 29.6, 4.2, centered=(False, False, False)).translate((45.4, -6.2, -7.0))
    return glass.union(pcb).union(hdr).union(usb)


def parts_library():
    lib = cq.Assembly(name="wiring-parts")
    lib.add(ph20_plug(3), name="PH2.0_3P_plug", color=cq.Color("white"))
    lib.add(ph20_plug(4).translate((0, 15, 0)), name="PH2.0_4P_plug", color=cq.Color("white"))
    lib.add(usb_c_plug().translate((0, 35, 0)), name="USB-C_plug", color=cq.Color("gray30"))
    lib.add(usb_a_plug().translate((0, 60, 0)), name="USB-A_plug", color=cq.Color("gray30"))
    lib.add(wire([(0, 80, 0), (40, 80, 0)]), name="wire_26AWG_40mm", color=cq.Color("red"))
    lib.add(cq.Workplane("XY").box(7.5, 3.0, 6.0).translate((0, 95, 0)), name="ZH1.5_4P_plug", color=cq.Color("white"))
    return lib


if __name__ == "__main__":
    out = CAD / "assembly"
    out.mkdir(exist_ok=True)
    parts_library().save(str(out / "wiring-parts.step"))
    asm = build()
    asm.save(str(out / "radar-device-harness.step"))
    build("proxy").save(str(out / "radar-device-fitcheck-proxy.step"))
    build_optional().save(str(out / "optional-ld2410b.step"))
    bb = asm.toCompound().BoundingBox()
    print("assembly bbox", round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1))
