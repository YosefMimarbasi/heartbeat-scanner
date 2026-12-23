"""Builds simplified STEP models for parts with no published CAD.

Run: C:/Users/ymima/tools/cadvenv/Scripts/python.exe make_models.py [folder ...]
Units: mm. Origin: centre of each part's bottom face; X = long side.
"""

from pathlib import Path

import cadquery as cq

OUT = Path(__file__).resolve().parent.parent


def color(name):
    return cq.Color(name)


def ld2410b():
    """HLK-LD2410B. PCB 35 x 7 (datasheet). Thickness and part heights are estimates."""
    L, W, T = 35.0, 7.0, 1.0
    pcb = cq.Workplane("XY").box(L, W, T, centered=(True, True, False))
    # 5 pin holes, 0.6 dia, 1.27 pitch, in a column near the -X end
    ys = [(i - 2) * 1.27 for i in range(5)]
    pcb = pcb.faces(">Z").workplane().pushPoints([(-L / 2 + 0.98, y) for y in ys]).hole(0.6)

    front = []  # +Z side: antennas and radar IC; this side faces the target
    for x in (-9.0, 9.0):
        front.append(cq.Workplane("XY").box(5.0, 4.0, 0.05, centered=(True, True, False)).translate((x, 0, T)))
    front.append(cq.Workplane("XY").box(5.0, 5.0, 0.9, centered=(True, True, False)).translate((-1.0, 0, T)))

    back = cq.Workplane("XY").box(30.0, 6.0, 0.9, centered=(True, True, False)).translate((1.5, 0, -0.9))
    sot89 = cq.Workplane("XY").box(4.5, 2.5, 1.6, centered=(True, True, False)).translate((-12.0, 0, -1.6))

    a = cq.Assembly(name="HLK-LD2410B")
    a.add(pcb, name="pcb", color=color("blue3"))
    for i, f in enumerate(front):
        a.add(f, name=f"front_part_{i}", color=color("gold") if i < 2 else color("gray15"))
    a.add(back, name="back_components_envelope", color=color("gray40"))
    a.add(sot89, name="regulator_SOT89", color=color("gray15"))
    return a


def ld2450():
    """HLK-LD2450. PCB 44 x 15 with R1.1 notches at two diagonal corners (Hi-Link manual V1.00, fig. 3).
    Thickness 1.3 and part heights come from Hi-Link's own model HLK-LD2450-3D.step. Origin: centre of
    the PCB back face. +X = RX end (the end with the ZH1.5 socket), +Z = antenna face."""
    L, W, T = 44.0, 15.0, 1.3
    pcb = cq.Workplane("XY").box(L, W, T, centered=(True, True, False))
    pcb = pcb.edges("|Z and <X and <Y").fillet(2.0)
    pcb = pcb.edges("|Z and >X and >Y").fillet(2.0)
    notches = cq.Workplane("XY").pushPoints([(L / 2 - 0.78, -W / 2 + 0.78), (-L / 2 + 0.78, W / 2 - 0.78)])
    pcb = pcb.cut(notches.circle(1.1).extrude(T))

    def blk(cx, cy, sx, sy, h, z0, rot=0.0):
        b = cq.Workplane("XY").box(sx, sy, h, centered=(True, True, False))
        return b.rotate((0, 0, 0), (0, 0, 1), rot).translate((cx, cy, z0))

    # front (+Z, faces the target): 2 TX patches, 2 x 2 RX patches (rows 6.4 mm apart across the short
    # side, so the +-60 deg azimuth plane contains the short side), radar IC turned 45 deg, SOT-23
    patches = [blk(x, 2.7, 4.0, 3.1, 0.05, T) for x in (-13.8, -6.0)]
    patches += [blk(x, y, 4.0, 3.1, 0.05, T) for x in (9.1, 16.9) for y in (3.85, -2.6)]
    radar_ic = blk(-0.58, -3.52, 4.0, 4.0, 0.95, T, rot=45.0)
    sot23 = blk(1.0, 3.72, 1.3, 3.0, 1.05, T)

    # back (-Z): ZH1.5 4-pin side-entry socket at the RX end, mouth facing +X (the board end);
    # contacts 1.5 mm apart: y -2.2 GND, -0.7 TX, +0.8 RX, +2.3 5V (manual fig. 4)
    socket = blk(17.75, 0.05, 6.0, 9.1, 3.75, -3.75)
    socket = socket.cut(blk(18.8, 0.05, 4.1, 7.6, 3.1, -3.4))   # mouth fits a 7.5 x 3.0 ZH1.5 plug, 4 mm deep
    mcu = blk(7.59, 2.03, 4.0, 4.0, 0.96, -0.96)
    crystal = blk(10.48, -5.59, 2.0, 2.0, 1.25, -1.25)
    inductor = blk(-5.34, -5.26, 2.0, 2.5, 1.1, -1.1)
    back = blk(-1.5, 0.0, 29.0, 13.0, 0.85, -0.85)  # envelope of the small passives

    a = cq.Assembly(name="HLK-LD2450")
    a.add(pcb, name="pcb", color=color("blue3"))
    for i, p in enumerate(patches):
        a.add(p, name=f"{'tx' if i < 2 else 'rx'}_patch_{i}", color=color("gold"))
    a.add(radar_ic, name="radar_ic", color=color("gray15"))
    a.add(sot23, name="front_sot23", color=color("gray15"))
    a.add(socket, name="zh15_socket_4p", color=color("ivory"))
    a.add(mcu, name="mcu_qfn", color=color("gray15"))
    a.add(crystal, name="crystal", color=color("gray70"))
    a.add(inductor, name="inductor", color=color("gray20"))
    a.add(back, name="back_components_envelope", color=color("gray40"))
    return a


def anker313():
    """Anker 313 PowerCore 10K (A1229): 149 x 68 x 14 (Anker spec). Ports approximate."""
    L, W, T = 149.0, 68.0, 14.0
    body = (
        cq.Workplane("XY").box(L, W, T, centered=(True, True, False))
        .edges("|Z").fillet(6.0)
        .edges("not |Z").fillet(3.0)
    )
    # ports on the +X end face, centred in thickness
    end = cq.Workplane("YZ").workplane(offset=L / 2)
    usb_a = end.center(-16, T / 2).rect(12.5, 5.0).extrude(-12)
    usb_c = end.center(4, T / 2).rect(9.0, 3.3).extrude(-8)
    micro = end.center(18, T / 2).rect(7.5, 2.6).extrude(-6)
    body = body.cut(usb_a).cut(usb_c).cut(micro)

    # keep-out for the USB-A plug + cable strain relief (straight plug)
    plug = cq.Workplane("YZ").workplane(offset=L / 2).center(-16, T / 2).rect(16.0, 8.0).extrude(40.0)

    a = cq.Assembly(name="Anker-313-PowerCore-10K")
    a.add(body, name="body", color=color("gray10"))
    a.add(plug, name="keepout_usbA_plug_40mm", color=cq.Color(1, 0.3, 0.3, 0.35))
    return a


if __name__ == "__main__":
    import sys

    parts = [
        ("hlk-ld2410b", ld2410b, "HLK-LD2410B"),
        ("hlk-ld2450", ld2450, "HLK-LD2450"),
        ("anker-313-powerbank", anker313, "Anker-313-PowerCore-10K"),
    ]
    wanted = sys.argv[1:]  # e.g. "hlk-ld2450"; no arguments = rebuild every part
    for folder, fn, name in parts:
        if wanted and folder not in wanted:
            continue
        d = OUT / folder
        d.mkdir(exist_ok=True)
        a = fn()
        a.save(str(d / f"{name}.step"))
        cq.exporters.export(a.toCompound(), str(d / f"{name}.stl"))
        bb = a.toCompound().BoundingBox()
        print(name, "bbox", round(bb.xlen, 2), round(bb.ylen, 2), round(bb.zlen, 2))
