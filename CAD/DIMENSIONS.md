# Radar Heartbeat Sensor: CAD reference dimensions (mm)

## Waveshare ESP32-S3-Touch-LCD-4.3 (SKU 25948)
- Official 3D model: waveshare-esp32-s3-touch-lcd-4.3/esp32-s3-touch-lcd-4_3.stp
- Dimension drawing: waveshare-esp32-s3-touch-lcd-4.3/dimensions.jpg
- Board 106.00 x 68.00; mounting holes 98.00 x 60.00 apart, 4.00 from edges
- Glass/LCD 105.42 x 67.07; active area 95.04 x 53.86
- Thickness: 6.60 panel + board, connectors to about 10-11 total (check STEP)
- Ports on one short edge: USB-C "UART" and USB-C "USB"; PH2.0 headers on the other short edge

## HLK-LD2450 radar (current radar; simplified model: hlk-ld2450/HLK-LD2450.step/.stl)
- Sources: Hi-Link user manual V1.00 (2023-05-10), copy in hlk-ld2450/HLK-LD2450_user_manual.pdf,
  https://www.elemon.com.ar/images/productos/hojas-de-datos/radar-modulos/hlk-ld2450.pdf, and Hi-Link's
  own HLK-LD2450-3D.step (thickness and part heights). ESPHome notes: https://esphome.io/components/sensor/ld2450/
- PCB 44.0 x 15.0 x 1.3; two diagonal corners R2, the other two with R1.1 half-round notches; no mounting holes.
  Overall 6.1 thick (front parts to 1.05, back to 3.75 = the socket).
- Antennas: 2 TX + 2x2 RX patches. Azimuth +-60 deg in the plane of the PCB's SHORT axis; pitch +-35 deg
  along its long axis. Model origin: centre of the PCB back; +X = RX end (socket end), +Z = antennas.
- Back: JST ZH1.5 4-pin side-entry socket at the RX end (6.0 x 9.1 x 3.75), mouth facing the board end;
  pins 5V, RX, TX, GND (check the silkscreen). V1.0 boards also have a black 2x4 2.0 mm header at the TX
  end's back (5V, 3.3V, PA9, GND / RX, TX, DP, DM): remove it for this housing. V1.1 has pads only.
- 24-24.25 GHz FMCW, 1T2R, up to 6 m, 3 targets, 10 Hz; 5 V supply able to give > 200 mA (about 120 mA
  average); 3.3 V UART, 256000 8N1. TX alone is enough to receive data. No official document confirms the
  power-up target mode, so RX goes through a 10 kOhm pull-up to 3V3 (bench check: 2 people = 2 dots).
- Radome (manual section 9): antenna to inner wall a whole number of half wavelengths (+-1.2); wall half a
  wavelength in the material (+-20%). PETG (eps_r about 2.6): 3.85.
- Regenerate this model alone: C:/Users/ymima/tools/cadvenv/Scripts/python.exe scripts/make_models.py hlk-ld2450

## HLK-LD2410B radar (second radar, beside the LD2450; no official model: hlk-ld2410b/HLK-LD2410B.step/.stl)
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
C:/Users/ymima/tools/cadvenv/Scripts/python.exe scripts/make_models.py [hlk-ld2410b hlk-ld2450 anker-313-powerbank]

## Wiring and fit-check assembly (assembly/)
- wiring-parts.step: PH2.0 3-pin and 4-pin plugs (JST PHR), ZH1.5 4-pin plug, USB-C plug, USB-A plug, 26 AWG wire sample
- radar-device-harness.step: HLK-LD2450 (upright in the head), its ZH1.5 plug, power bank, PH2.0 plugs,
  4 radar wires (5V red -> I2C VCC, GND black -> I2C GND, TX yellow -> Sensor AD = GPIO6, RX green ->
  10 kOhm -> Sensor 3V3; resistor in 2.5 x 12 heat-shrink at x -40..-28, y 20.4, z -11) and the USB cable loop,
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
- Checks: housing/test_housing.py (docs/test-report.json); sections: docs/section-x-26/x49/x81.svg (v3).

## Housing v4 (housing/housing.py; HLK-LD2450 in a radar head; replaces v3, which it otherwise keeps)
- Four printed parts: body, lid, tray, head. Body 205 x 74.6 x 38.8 as v3; with the head 205 x 83.4,
  and 53.1 deep at the head (it juts 8.8 out of the top edge and 14.3 below the back).
- Radar PCB upright: x -6.9..8.1, y 33.3..34.6, z -39.7..4.3 (centre x 0.6, z -17.7); antenna face +Y,
  TX end up, socket end down. Model -> device: x = 0.6 - my, y = 33.3 + mz, z = -17.7 - mx. Mounted 180 deg
  about the boresight from the manual's wall-mount picture, so the firmware flips the sign of x.
- Antenna area x -4.8..4.75, z -36.6..-1.9; inside of the front wall y 40.81 (6.21 from the antenna face);
  outside y 44.66 (3.85 wall). Beam +-60 x +-35 reaches the inner wall at x -15.6..15.5, z -41.0..2.4; refracted
  (+-32.5 x +-20.8) it leaves the outer face at x +-18.0, z -42.4..3.9.
- Head: outer x -19.5..30.5 (2 mm side walls, front vertical edges R1.2; x 10..30.5 is the LD2410B bay), y 25.25..44.66, z -45.3..4.8; floor top -43.3;
  rear chin wall y 25.25..27.25; shelf z -31..-29 over y 25.25..32.01 (fills the body's floor notch; the bank's
  edge rests on it), with a slot x -4.4..5.5 from y 29.35 for the ZH1.5 socket and plug to pass down. Chin rear
  edge 3.8 x 45 deg chamfer (inner chamfer keeps the wall 2.0), front edge 2 x 45 deg. On a desk, lying on its back,
  it rests on the chin and the body's bottom edge: screen tilted 12.6 deg toward the user.
  Wedge flanges x -23.5..-19.5 and 30.5..34.5, y 32.21..34.66, top z 4.8, 45 deg underside (0.8 at the wall).
- Cradle posts x -9.6..-6.1, 7.3..10.8 (shared, freestanding) and 16.2..19.7, y 32.2..34.7 (LD2450 front lips
  to 35.6 only at z -39.75..-37.6 and -0.9..4.3); slots y 33.2..34.7, slot bottoms x -7.1 / 8.3 (PCB edges 0.8
  deep); post bases to z -39.75; top webs from the outer posts to the side walls at z -4..4.3.
- HLK-LD2410B (second radar, standard): PCB x 10..17, y 33.6..34.6, z -37.6..-2.6 (35 x 7 x 1.0 upright,
  antennas +Y, pins down at z -36.62). Slots x 9.8..10.9 / 16.1..17.2 at y 33.5..34.7 with 0.6 rear reliefs; bases
  z -37.65; lips at z -37.65..-33.5 and -6.7..4.3; shelf relief x 11.75..15.25 for its SOT-89. Antenna face y 34.6
  = 6.21 to the wall. Its +-60 x +-60 beam (antennas x 11.5..15.5, z -31.6..-8.6) stays clear; refracted (+-32.5)
  it leaves the outer face at x -1.5..28.5. Lid keeper rib x 11..16, y 32.3..33.5, from z -2.1 down to the rim.
  Model -> device: x = 13.5 + my, y = 33.6 + mz, z = -20.1 + mx.
- SC16IS750 I2C-UART bridge (SparkFun BOB-09981 outline, 27.9 x 22.9 x 1.6; size from vendor listings, check
  the real board): upright in the left grip at x -86.0..-84.4, y -11.95..15.95, z -28.9..-6.0, parts on the -x
  face (1.7 deep). Two slotted cradle posts x -88.6..-81.8 at its y ends (slot x -86.2..-84.2, up to z -14);
  lid keeper rib x -86.4..-84.0, y -4..8 from z -5.5 to the rim. Hole row z -7.27, holes (assumed, check the
  silkscreen) GND y 14.70, RX 12.16, VIN 9.62, TX 7.08, SDA -3.08, SCL -5.62.
- LD2410B wires: pin -> corridor y 28.35 at z -31.8..-35.4, risers x -14.0 / -15.2, lanes y 20.2 / 21.4 at
  z -6.3 (TX, RX) / -7.4 (GND, VCC), along to x -78.0 / -79.5, then to the bridge holes (upper pair steps down
  at x -82.5 to the hole row). TX -> bridge RX, RX <- bridge TX, VCC -> VIN, GND -> GND.
- Bridge wires: SDA / SCL at z -7.27 to the I2C plug's free pins (y -1.74 / -3.74); VIN / GND at z -9.37,
  spliced onto the radar's red / black just before the plug (y 3.46 / 0.26). Turns at x -68.0 / -66.8 /
  -65.6 / -64.4.
- Power switch: AO3401A P-MOSFET (SOT-23, -30 V, -4 A) in the 5 V line with a 100 kOhm gate pull-up to the source,
  in a 7 x 10 heat-shrink sleeve at (89.5, -12) on the USB lead. Button C -> GND, NO -> gate, LED+ -> 5 V,
  LED- jumpered to NO. Load 0.51-0.56 A with both radars (over the button's 0.5 A rating, so the button
  switches only the gate). File: assembly/radar-device-harness.step (all parts in one file).
- Body: notch x -19.7..30.7 through the top wall (z -31..4.8) and through the floor at y 25.05..32.01; rim pockets
  match the flanges with 0.2 clearance. Lid: front tab x -19.5..30.5, y 34.0..44.66, R1.2 corners, R1.0 top edges.
- Tray: plain frame (6 mm rim, centre rib, 4 posts); the radar rail, slotted posts and beam cut-out are gone.
- ZH1.5 plug 7.5 x 3.0 x 6.0 at x -3.2..4.3, y 29.95..32.95, z -40.45..-34.45 (4.0 into the socket); 2.85 above
  the head floor. Wire lanes: chin floor z -41.3 / -42.5 at y 31.4 / 30.2; risers at x -11.5 / -12.7,
  y 32.8 / 34.0; under the board z -8.6 (5V), -9.8 (TX), -11.0 (RX), -12.2 (GND) at y 21.0 / 22.2 / 20.4 / 22.2;
  down beside the headers at x -58.0 / -60.4 / -61.6 / -59.2.
- Print: head upright, chin down, 100% infill; body floor down (no radar wall any more, 30% is fine); lid top
  down; tray plate down; black PETG, no supports.
- Checks: housing/test_housing.py (docs/test-report.json); sections: docs/section-x0/x49/x81.svg.
