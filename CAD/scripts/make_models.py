"""Builds simplified STEP models for parts with no published CAD.

Run: C:/Users/ymima/tools/cadvenv/Scripts/python.exe make_models.py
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
    for folder, fn, name in [
        ("hlk-ld2410b", ld2410b, "HLK-LD2410B"),
        ("anker-313-powerbank", anker313, "Anker-313-PowerCore-10K"),
    ]:
        d = OUT / folder
        d.mkdir(exist_ok=True)
        a = fn()
        a.save(str(d / f"{name}.step"))
        cq.exporters.export(a.toCompound(), str(d / f"{name}.stl"))
        bb = a.toCompound().BoundingBox()
        print(name, "bbox", round(bb.xlen, 2), round(bb.ylen, 2), round(bb.zlen, 2))
