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


def ph20_plug(n):
    """JST PH 2.0 crimp housing (PHR-n): (2(n-1)+3.9) wide, 4.5 thick, 6.0 long. Mates along +X."""
    return cq.Workplane("XY").box(6.0, 2.0 * (n - 1) + 3.9, 4.5)


def usb_c_plug():
    """USB-C plug: 8.3 x 2.5 metal tongue (6.6 long) + 12 x 6.5 x 18 overmold. Mates along -X."""
    tongue = cq.Workplane("XY").box(6.6, 8.3, 2.5).translate((3.3, 0, 0))
    mold = cq.Workplane("XY").box(18.0, 12.0, 6.5).translate((6.6 + 9.0, 0, 0))
    return tongue.union(mold)


def usb_a_plug():
    """USB-A plug: 12 x 4.5 shell (12 long) + 16 x 8 x 25 overmold. Mates along -X."""
    shell = cq.Workplane("XY").box(12.0, 12.0, 4.5).translate((6.0, 0, 0))
    mold = cq.Workplane("XY").box(25.0, 16.0, 8.0).translate((12.0 + 12.5, 0, 0))
    return shell.union(mold)


def wire(points, d=WIRE_D):
    """Round wire swept along a polyline with rounded corners."""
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

    # radar on the top edge, antenna side facing +Y (forward when held screen-up)
    radar = cq.importers.importStep(str(CAD / "hlk-ld2410b" / "HLK-LD2410B.step"))
    radar_pos = (-20.0, 34.0, -14.0)   # housing v2: PCB y 34..35, 12.4 mm from the front wall
    a.add(radar, name="HLK-LD2410B", loc=cq.Location(cq.Vector(*radar_pos), cq.Vector(1, 0, 0), -90),
          color=cq.Color("blue3"))
    pad_x = radar_pos[0] - 35.0 / 2 + 0.98   # pin-hole column
    pad_y = radar_pos[1]

    # power bank under the board, output end at +X
    bank = cq.importers.importStep(str(CAD / "anker-313-powerbank" / "Anker-313-PowerCore-10K.step"))
    bank_top = -14.0
    bank_c = (53.0 - 149.0 / 2, -2.47, bank_top - 14.0)
    a.add(bank, name="Anker313", loc=cq.Location(cq.Vector(*bank_c)), color=cq.Color("gray20"))

    # PH2.0 plugs in the headers (inserted 2.0 into the shroud, body sticks out -X)
    px = HEADER_X - 3.0 + 2.0
    a.add(ph20_plug(4).translate((px, I2C_Y, HEADER_Z)), name="PH2.0_4P_plug_I2C", color=cq.Color("white"))
    a.add(ph20_plug(3).translate((px, SENSOR_Y, HEADER_Z)), name="PH2.0_3P_plug_SensorAD", color=cq.Color("white"))

    # wires: plug back -> out -X -> forward past the bank -> down beside the bank -> along to the pin holes
    # radar pins (top to bottom): 1 OUT, 2 TX, 3 RX, 4 GND, 5 VCC, 1.27 mm apart, centred on the PCB width
    pin_z = {k: radar_pos[2] + 2.54 - (k - 1) * 1.27 for k in range(1, 6)}
    exit_x = px - 3.0
    route_x = exit_x - 4.0
    lane_y = 32.9                      # between the bank's +Y face (31.5) and the radar's back (32.4)
    wires = {
        "wire_5V_red": (I2C_Y + 3.0, 0.0, "red", 5),             # I2C header VCC (H8 jumper on 5V) -> pin 5
        "wire_GND_black": (I2C_Y + 1.0, 1.27, "black", 4),        # I2C header GND -> pin 4
        "wire_TX_to_GPIO6_yellow": (SENSOR_Y - 2.0, 2.54, "yellow", 2),  # Sensor AD (GPIO6) -> pin 2 TX
    }
    for name, (y0, dz, col, pin) in wires.items():
        z = HEADER_Z + 1.2 - dz
        zp = pin_z[pin]
        pts = [
            (exit_x, y0, z), (route_x, y0, z), (route_x, lane_y - dz * 0.0, z),
            (route_x, lane_y, zp), (pad_x, lane_y, zp), (pad_x, pad_y - 0.5, zp),
        ]
        a.add(wire(pts), name=name, color=cq.Color(col))

    # USB: bank USB-A out -> loop -> board USB-C "USB" port
    ux, uy, uz = USB_PORT
    a.add(usb_c_plug().translate((ux, uy, uz)), name="USB-C_plug", color=cq.Color("gray30"))
    bank_port = (53.0, -2.47 - 16.0, bank_c[2] + 7.0)
    a.add(usb_a_plug().translate(bank_port), name="USB-A_plug", color=cq.Color("gray30"))
    loop_x = 53.0 + 37.0 + 6.0
    pts = [(ux + 24.6, uy, uz), (loop_x, uy, uz), (loop_x, bank_port[1], bank_port[2]),
           (bank_port[0] + 37.0, bank_port[1], bank_port[2])]
    a.add(wire(pts, USB_D), name="USB_cable_loop", color=cq.Color("gray30"))

    # on/off button wiring (button YJ-GQ12BF-10EZ on the lid at x 75, y 16; pins end at z -18.4).
    # C and NO go to the two ends of the cut red 5 V wire; LED- goes to the cable's GND; LED+ is
    # jumpered to the NO pin (switched 5 V) so the ring lights when the device is on.
    bx, by, pz = 75.0, 16.0, -18.4 - 0.8      # wire ends just under the pins (solder joints)
    splice = (93.6, -6.0, -9.25)               # on the cable's run down to the bank
    sw = {
        "USB_switch_wire_C_red": ((bx - 3.8, by, pz), "red", -1.4),
        "USB_switch_wire_NO_red": ((bx + 3.8, by, pz), "red", 0.0),
        "USB_switch_wire_LEDminus_black": ((bx, by - 3.45, pz), "black", 1.4),
    }
    for name, (p0, col, dz) in sw.items():
        pts = [p0, (p0[0], p0[1], pz - 2.0), (88.0, by, -14.0 + dz), (88.0, 0.0, -10.5 + dz),
               (splice[0], splice[1], splice[2] + dz)]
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
    return lib


if __name__ == "__main__":
    out = CAD / "assembly"
    out.mkdir(exist_ok=True)
    parts_library().save(str(out / "wiring-parts.step"))
    asm = build()
    asm.save(str(out / "radar-device-harness.step"))
    build("proxy").save(str(out / "radar-device-fitcheck-proxy.step"))
    bb = asm.toCompound().BoundingBox()
    print("assembly bbox", round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1))
