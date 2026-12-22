# Radar Heartbeat Sensor: CAD reference dimensions (mm)

## Waveshare ESP32-S3-Touch-LCD-4.3 (SKU 25948)
- Official 3D model: waveshare-esp32-s3-touch-lcd-4.3/esp32-s3-touch-lcd-4_3.stp
- Dimension drawing: waveshare-esp32-s3-touch-lcd-4.3/dimensions.jpg
- Board 106.00 x 68.00; mounting holes 98.00 x 60.00 apart, 4.00 from edges
- Glass/LCD 105.42 x 67.07; active area 95.04 x 53.86
- Thickness: 6.60 panel + board, connectors to about 10-11 total (check STEP)
- Ports on one short edge: USB-C "UART" and USB-C "USB"; PH2.0 headers on the other short edge

## HLK-LD2410B radar (no official model; simplified model: hlk-ld2410b/HLK-LD2410B.step/.stl)
- Model: PCB 1.0 thick (estimate), front parts up to 0.9, back parts up to 1.6 -> 3.5 total. Antenna side = +Z.
- Datasheet: hlk-ld2410b/HLK-LD2410B_user_manual.pdf, drawing hlk-ld2410b/dimensions.png
- PCB 35.00 x 7.00; 5 pin holes 0.60 dia at 1.27 pitch on one short end (no pins fitted)
- Antennas face the component side; nothing metal in front of them
- Radome (case wall in front of radar), from datasheet section 8:
  - gap antenna to inner wall: 12.4 or 18.6 (1 or 1.5 wavelengths at 24 GHz), +-1.2
  - wall thickness: half wavelength in the material, or thin (1/8 wavelength or less)
  - PLA (er about 2.7): half wavelength about 3.8, or thin about 0.9 or less

## Anker 313 Power Bank, PowerCore 10K (A1229) (no official model; simplified model: anker-313-powerbank/Anker-313-PowerCore-10K.step/.stl)
- Model includes a 40 mm keep-out block for the USB-A plug (delete it before printing anything from it). Port positions approximate.
- Body 149 x 68 x 14 (5.87 x 2.68 x 0.55 in), about 213 g
- Output: 1 x USB-A, 5 V 2.4 A. Inputs: USB-C and micro-USB (input only)
- Ports on one short end; leave room for a USB-A to USB-C cable (right-angle plugs help)
- Measure the real one before the final print

## Regenerate models
C:/Users/ymima/tools/cadvenv/Scripts/python.exe scripts/make_models.py

## Wiring and fit-check assembly (assembly/)
- wiring-parts.step: PH2.0 3-pin and 4-pin plugs (JST PHR), USB-C plug, USB-A plug, 26 AWG wire sample
- radar-device-harness.step: radar, power bank, plugs, 3 radar wires (5V, GND, TX) and the USB cable loop,
  all placed in the Waveshare STEP's coordinate frame. In Fusion, insert esp32-s3-touch-lcd-4_3.stp
  at the origin too and everything lines up. (Saving with the board inside made a 350 MB file.)
- radar-device-fitcheck-proxy.step: same, with a simple block stand-in for the board (light preview)
- Waveshare frame: +Z screen side, PCB z -3.7..-2.1, back parts to z -12.1; PH2.0 headers on -X edge
  (I2C y -5.74..4.26, Sensor AD y 11.13..19.13); USB-C "USB" port on +X edge at y -1.4, z -4.9
- Layout is a starting point: radar on the top (+Y) edge facing forward, power bank under the board,
  USB cable looping around the +X end. Wires are 1.1 mm; USB cable 3.8 mm.
- Regenerate: C:/Users/ymima/tools/cadvenv/Scripts/python.exe scripts/make_assembly.py

## Housing v2 (housing/housing.py; every value is a named constant at the top of that file)
- Outside 200 x 90.8 x 38 mm (body 35 + lid top); 200 x 91 footprint fits a 220 mm bed.
- Walls 2.0, floor 2.0, lid 3.0; radar front wall 3.85 (half wavelength, PETG); antenna to wall 12.4.
- Button YJ-GQ12BF-10EZ at (75, 16): hole 12.2, head pocket 14.6, thumb dish 28 dia x 2 deep,
  mounting boss 30 dia x 3.5 under the lid, head 1.4 below the lid top. Thumb rest at (-75, 16).
- Lid screws: 4 x M3x10 countersunk (DIN 7991) at (-91.5, -32), (-91.5, 41.9), (93.5, -32), (93.5, 41.9);
  countersink 6.9 dia; heat-set inserts M3 4.6 x 5.7 in 4.0 x 8.5 deep holes, 9 mm bosses.
- Board screws: 4 x M3x6 cap (DIN 912) up through the lid feet into the standoffs; 6.2 counterbores.
- Bank pocket 0.2 clearance; insert the bank tilted 15 deg, left end first, under the corner post.
- Print: PETG, body floor-down at 100% infill; lid top-down, 4 walls, 20%; no supports.
- Checks: housing/test_housing.py (writes docs/test-report.json); guide: docs/guide.html.

## Housing v3 (housing/housing.py; full-height screen, console grips; replaces v2)
- Outside 205 x 74.6 x 38.8 mm with the lid (body z -31.0..4.8, lid 3); 205 x 75 footprint fits a 220 mm bed.
  Plan corners R32, bottom edge R4, lid edge R1.5.
- Cavity x -100.5..100.5, y -36.7..32.01; floor top -29.0; body rim 4.8 (= glass top); lid top 7.8.
  Walls 2.0, floor 2.0, lid 3.0; top (radar) wall 3.85 = half a wavelength in PETG.
- Window 102.4 x 64.1 centred at (0, -2.4): a 1.5 mm lip on the 105.42 x 67.07 glass, with a 1.5 mm 45 deg
  bevel. Bezels about 6.2 at the top and 4.3 at the bottom. Lid lip only at |x| > 58.
- Power bank centred: x -74.5..74.5, y -36.47..31.53, z -28.8..-14.8 (0.2 pocket clearance), drops straight in.
- Board tray (3rd printed part): plate z -14.3..-13.1 on a 1 mm foam pad on the bank, cut away in front
  of the radar so it stays out of the beam; 4 posts dia 9 up to
  the standoffs at z -7.7, clipped 0.25 from the walls; M3x6 cap screws (DIN 912) from below, heads in
  5.8 pockets with the head 1.0 up inside the post; 3.4 mm into each standoff, tip 0.6 short of the PCB.
- Radar PCB x -44..-9, y 24.8..25.8, z -12.8..-5.8, antennas facing +Y (a board part at x -36.8..-20.7
  hangs to -5.6, just above it); antenna face to inner wall 6.21
  (half a wavelength in air). It sits in the tray's slotted rail (1.3 slot, chamfered front edge) and two
  slotted posts; hot glue on top.
- Lid screws: 4 x M3x10 countersunk (DIN 7991) at (-94, 14), (-94, -18), (96, 12), (96.5, -4);
  countersink 6.9; heat-set inserts M3 4.6 x 5.7 in 4.0 x 8.5 deep holes, 9 mm posts tied to the end walls.
- Button YJ-GQ12BF-10EZ at (81, 16), 55 mm (73%) up from the bottom edge: hole 12.2, head pocket 14.6, thumb dish 28 dia x 2 deep,
  boss 20 dia x 3.5 under the lid, head 1.4 below the lid top. Thumb rest at (-81, 16).
- Charging tunnel: 13.5 x 8 opening at y 1.53, z -21.8 through the +X wall, guide from x 79.5.
- USB: 90-degree USB-A plug in the bank (overmold x 75.5..87.5, cable up at x 81.5) to the straight USB-C
  at the board's +X edge; button wires spliced into it near (89.5, -12, -9.5).
- Print: PETG. Body floor down; lid top down; tray plate down; no supports.
- Checks: housing/test_housing.py (docs/test-report.json); sections: docs/section-x-26/x49/x81.svg.
