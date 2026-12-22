# Housing v2: design prompt (hand-held revision)

Design a 3D-printable housing (FDM, PETG) for the radar heartbeat scanner. It must enclose the
electronics, hold every part tightly, and be held in two hands like a handheld console, with the
on/off button under the right thumb. Output STL + STEP per printed part. Model every bought part
(button, inserts, screws, wires) in place. Test everything against the real component models, then
show it in an interactive 3D guide with an assembly animation.

## Parts to hold (Waveshare STEP frame, mm; +Z = screen side, +Y = forward / radar side)
- Waveshare ESP32-S3-Touch-LCD-4.3 (official STEP). Glass top z 4.8, PCB z -3.7..-2.1, back parts
  to z -12.1. Factory M3 standoffs at (+-49, -32.47) and (+-49, 27.53), bottoms at z -7.7.
- HLK-LD2410B radar, 35 x 7 PCB, standing on its long edge at y 34..35, z -17.5..-10.5, with the
  antennas facing +Y.
- Anker 313 power bank, 149 x 68 x 14, at x -96..53, z -28..-14, ports at +X.
- Harness: PH2.0 plugs + 3 radar wires (pins 5 VCC, 4 GND, 2 TX), the USB-A to USB-C cable, and the
  button wires.
- On/off button: YIJIA YJ-GQ12BF-10EZ, 12 mm metal latching, flat head, ring LED (6 V LED version),
  M12 x 0.75, panel 8 mm max.
- Hardware: 4 M3 heat-set inserts (4.6 x 5.7), 4 M3x10 countersunk lid screws (DIN 7991), 4 M3x6
  cap screws for the board (DIN 912).

## Requirements
1. Two printed parts. The BODY holds the bank, radar cradle and charging tunnel. The LID is the
   bezel; it carries the board, the button and the radar clamp rib.
2. Hand-held form: outer R10 vertical corners, R4 bottom edge, R2 lid edge. Walls 2 mm with a
   concentric inner fillet. Flush countersunk lid screws.
3. Button on the lid top, under the right thumb: 26 mm from the right edge and 61% of the depth up.
   - 28 mm spherical thumb dish, 2 mm deep.
   - Head pocket 14.6 mm; the head sits 1.4 mm below the lid surface as a guard against accidental presses.
   - A 3.5 mm boss under the lid is the button's mounting panel.
   - The same dish on the left is a thumb rest.
4. Radar window per LD2410B manual section 8.3: antenna to inner wall 12.4 mm (+-1.2); front wall
   3.85 mm (half a wavelength in PETG, eps_r 2.6). No part in the 45 deg beam cone before the wall.
5. Radar cradle: a floor fin with a 1.3 mm slot (front edge chamfered clear of the beam), an end
   post with a slot at the +X end, and a lid rib with a slot. The pin end (-X) stays free.
6. Bank pocket with 0.2 mm clearance. Lid feet stop 0.2 mm above it. The bank goes in tilted 15 deg,
   left end first, under the hanging corner post; that path must be collision-free.
7. Board hangs from the lid on 4 legs + feet (1.5 mm wall around each screw head); M3x6 up into the
   standoffs. Lid lip stays 0.2 inside the walls, with square ends and none where the glass edge is.
8. Charging: 13.5 x 8 opening with a guide tunnel to the bank's USB-C input.
9. Prints without supports: 45 deg cone under the hanging post, no walls under 0.8 mm,
   watertight meshes.

## Checks before calling it done (housing/test_housing.py)
- One valid solid per part; watertight, consistently wound STL.
- Zero interference between the printed parts, every component, the button and all the hardware.
- Clearances in range; collision-free assembly paths (bank tilt path, radar, button, lid + board).
- Bed fit, overhang report, wall thickness, radar window, fasteners, button ergonomics, mass.
