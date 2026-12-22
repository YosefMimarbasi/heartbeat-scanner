"""YJ-GQ12BF-10EZ: 12 mm metal latching push button, flat head, ring LED (YIJIA GQ12 datasheet).

Datasheet: M12x0.75 thread, panel <= 8 mm, head 13.9 dia x 1.6 above the panel, actuator 10.1 dia,
23.2 mm behind the panel incl. pins, stroke about 2.3 mm, about 5 N, 1NO + LED (2 x 0.5 mm pins each).
Nut across-flats 15.8 (drawing) and 2.5 thick (assumed). Shapes are envelopes, accurate to about 0.5 mm.
"""

from build123d import Align, Box, Cylinder, Pos, RegularPolygon, extrude

from housing import BTN, Z_RIM

UP = (Align.CENTER, Align.CENTER, Align.MIN)
PANEL_FACE = Z_RIM                    # head sits on the boss top = lid underside plane
HEAD_TOP = PANEL_FACE + BTN["head_h"]  # 6.4
STROKE = 2.3                          # full press
LATCH_DROP = 1.0                      # actuator rests this much lower when latched ON (typical)
BEHIND = 23.2
NUT_AF, NUT_T = 15.8, 2.5


def parts():
    x, y = BTN["x"], BTN["y"]
    p = Pos(x, y, 0)
    bezel = p * (Pos(0, 0, PANEL_FACE) * Cylinder(BTN["head_d"] / 2, BTN["head_h"], align=UP)
                 - Pos(0, 0, PANEL_FACE - 1) * Cylinder(5.75, 5, align=UP))
    led = p * (Pos(0, 0, HEAD_TOP - 0.25) * Cylinder(5.7, 0.2, align=UP)
               - Pos(0, 0, HEAD_TOP - 1) * Cylinder(5.15, 2, align=UP))
    cap = p * Pos(0, 0, PANEL_FACE - 2.0) * Cylinder(10.1 / 2, 2.0 + BTN["head_h"], align=UP)
    thread_len = BEHIND - 4.0 - 3.6
    z_base = PANEL_FACE - thread_len
    body = p * Pos(0, 0, z_base) * Cylinder(6.0, thread_len, align=UP)
    body += p * Pos(0, 0, z_base - 4.0) * Cylinder(5.6, 4.0, align=UP)              # plastic base
    for dx, dy in ((3.8, 0), (-3.8, 0), (0, 3.45), (0, -3.45)):                     # 2 contact + 2 LED pins
        body += p * Pos(dx, dy, z_base - 4.0 - 3.6) * Box(2.0 if dy == 0 else 0.5, 0.5 if dy == 0 else 2.0, 3.6,
                                                             align=UP)
    z_nut = PANEL_FACE - BTN["panel"] - NUT_T
    nut = p * Pos(0, 0, z_nut) * extrude(RegularPolygon(NUT_AF / 2 / 0.8660254, 6), NUT_T)
    nut -= p * Pos(0, 0, z_nut - 1) * Cylinder(6.0, NUT_T + 2, align=UP)
    return {"btnbezel": bezel, "btnled": led, "btncap": cap, "btnbody": body, "btnnut": nut}


def keepout():
    """Solder joints + wire bend room under the pins (must stay empty in the assembled device)."""
    z_pins = PANEL_FACE - BEHIND
    return Pos(BTN["x"], BTN["y"], z_pins - 5.0) * Cylinder(6.0, 5.0, align=UP)


def nut_tool_space():
    """Room for fingers / a 16 mm socket to turn the nut (needed only while the lid is off the body)."""
    z_nut = PANEL_FACE - BTN["panel"] - NUT_T
    return Pos(BTN["x"], BTN["y"], z_nut - 8.0) * Cylinder(11.0, 8.0, align=UP)


if __name__ == "__main__":
    from pathlib import Path

    from build123d import export_step
    out = Path(__file__).resolve().parent / "button"
    out.mkdir(exist_ok=True)
    for name, shape in parts().items():
        export_step(shape, str(out / f"{name}.step"))
    print("wrote", sorted(p.name for p in out.iterdir()))
