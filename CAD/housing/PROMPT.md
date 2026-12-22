# Housing v3: design prompt (full-height screen, console grips)

Design a 3D-printable housing (FDM, PETG) for the radar heartbeat scanner, held in two hands like a
handheld console. The screen must fill the face from the top edge to the bottom edge, with only thin
bezels. The on/off button sits under the right thumb. Output STL + STEP per printed part. Model every
bought part (button, inserts, screws, wires) in place. Test everything against the real component
models, then show it in an interactive 3D guide with an assembly animation.

## Parts to hold (Waveshare STEP frame, mm; +Z = screen side, +Y = top edge / radar side)
- Waveshare ESP32-S3-Touch-LCD-4.3 (official STEP). Glass 105.42 x 67.07, top at z 4.8; PCB
  z -3.7..-2.1, board y -36.48..31.78; back parts to z -12.1. M3 standoffs at (+-49, -32.47) and
  (+-49, 27.53), bottoms at z -7.7.
- HLK-LD2410B radar, 35 x 7 PCB, standing on its long edge under the board's top edge:
  x -44..-9, y 24.8..25.8, z -12.8..-5.8, antennas facing +Y. A board part (x -36.8..-20.7,
  y 14..29) hangs to z -5.6, just over it.
- Anker 313 power bank, 149 x 68 x 14, centred: x -74.5..74.5, y -36.47..31.53, z -28.8..-14.8, ports at +X.
- Harness: PH2.0 plugs + 3 radar wires (pins 5 VCC, 4 GND, 2 TX), a USB cable with a 90-degree USB-A
  plug (cable leaves upward) to the board's USB-C, and the button wires spliced into that cable.
- On/off button: YIJIA YJ-GQ12BF-10EZ, 12 mm metal latching, flat head, ring LED (6 V LED version),
  M12 x 0.75, panel 8 mm max.
- Hardware: 4 M3 heat-set inserts (4.6 x 5.7), 4 M3x10 countersunk lid screws (DIN 7991), 4 M3x6
  cap screws for the board (DIN 912), a 1 mm foam pad (squeezes to about 0.5) between bank and tray.

## Requirements
1. Three printed parts.
   - BODY: shell, bank pocket, charging tunnel, 4 insert posts at the grip ends.
   - TRAY: carries the board (4 posts, M3x6 up into the standoffs) and the radar cradle; it rests on
     the bank through the foam pad.
   - LID: the bezel. It clamps the glass edge and carries the button and the thumb rest.
2. Full-height screen. The cavity is only as tall as the board: y -36.7..32.01, so the case is
   74.6 mm top to bottom (38.8 mm thick with the lid). Window 102.4 x 64.1 (1.5 mm lip on the glass all round) with a 1.5 mm
   45 deg bevel. The lid lip runs only at the grip ends (|x| > 58), clear of the glass.
3. Console grips: the bank is centred and the cavity runs to x +-100.5, so each end is free.
   - Plan corners R32 (stadium-like ends).
   - R4 bottom edge, R1.5 lid edge, 2 mm walls with a concentric inner fillet.
   - Flush countersunk lid screws.
   - The bank fills the full cavity height and the print bed is flat, so the grips are round in
     plan, not in section.
4. Button on the lid at (81, 16): 21.5 mm from the right edge, 73% of the height up.
   - 28 mm spherical thumb dish, 2 mm deep.
   - Head pocket 14.6 mm; the head sits 1.4 mm below the lid surface as a guard against accidental presses.
   - A 3.5 mm x 20 mm boss under the lid is the mounting panel.
   - The same dish at (-81, 16) is a thumb rest.
5. Radar window (LD2410B manual section 8.3). Antenna to inner wall 6.2 mm, half a wavelength in air:
   12.4 or 18.6 is preferred "if there is enough space", but with a full-height screen there isn't.
   Half-wave multiples keep the wall echo in phase. The top wall is 3.85 mm, half a wavelength in
   PETG (eps_r 2.6). No printed part, wire or screw is allowed in the 45 deg beam cone. The beam
   leaves through the 11 mm slot between the PCB and the bank (WARN: check the range). The tray
   plate is cut away in front of the radar so it stays out of the beam.
6. Radar cradle on the tray: a rail with a 1.3 mm slot under the radar's bottom edge, with its front
   edge chamfered clear of the beam, and two slotted posts. The pin end (-X) stays free for the
   wires. Add a dab of hot glue on top.
7. Assembly order:
   1. Bank drops straight into its 0.2 mm pocket.
   2. Plug in the USB-A.
   3. Lower the tray (board, radar and wires already on it) onto the foam pad.
   4. Plug in the USB-C.
   5. Lower the lid with the button and screw it down.
   Every path must be collision-free.
8. Charging: 13.5 x 8 opening with a guide tunnel to the bank's USB-C input (wall at +X, y 1.53, z -21.8).
9. Prints without supports. No walls under 0.8 mm. Watertight meshes. Every part fits a 220 mm bed.

## Print orientation
- Body: floor down.
- Lid: top face down (the window bevel and the dishes face the bed).
- Tray: plate down.
- PETG, 4 walls. No supports.

## BOM changes from v2
- New: a USB cable with a 90-degree USB-A plug (cable leaving upward) and a straight USB-C.
- New: a 1 mm foam pad, about 100 x 60, between the bank and the tray.
- New: hot glue for the radar.
- The 4 M3x6 board screws now go up through the tray posts, not the lid feet.

## Checks before calling it done (housing/test_housing.py)
- One valid solid per part; watertight, consistently wound STL.
- Zero interference between the printed parts, every component, the button and all the hardware.
- Clearances in range. Collision-free assembly paths: bank drop, tray + radar + wires, button,
  lid + button.
- Bed fit, overhang report, wall thickness, radar window (H = 6.2, half-wave wall, clear beam cone),
  fasteners, button ergonomics, mass and balance.
