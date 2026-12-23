# Housing v4: design prompt (full-height screen, console grips, HLK-LD2450 radar head)

Design a 3D-printable housing (FDM, PETG) for the radar heartbeat scanner, held in two hands like a
handheld console. The screen must fill the face from the top edge to the bottom edge, with only thin
bezels. The on/off button sits under the right thumb. Output STL + STEP per printed part. Model every
bought part (button, inserts, screws, wires, resistor) in place. Test everything against the real
component models, then show it in an interactive 3D guide with an assembly animation.

## Parts to hold (Waveshare STEP frame, mm; +Z = screen side, +Y = top edge / radar side)
- Waveshare ESP32-S3-Touch-LCD-4.3 (official STEP). Glass 105.42 x 67.07, top at z 4.8; PCB
  z -3.7..-2.1, board y -36.48..31.78; back parts to z -12.1. M3 standoffs at (+-49, -32.47) and
  (+-49, 27.53), bottoms at z -7.7.
- HLK-LD2450 radar (Hi-Link manual V1.00 + Hi-Link's own 3D model; hlk-ld2450/HLK-LD2450.step).
  PCB 44 x 15 x 1.3, two diagonal corners R2, the other two with R1.1 notches, no mounting holes.
  Overall 6.1 thick. Antennas: 2 TX + 2x2 RX patches; the +-60 deg azimuth plane contains the PCB's
  SHORT axis, the +-35 deg pitch plane its long axis. Back: ZH1.5 4-pin side-entry socket at the RX
  end, mouth facing the board end (pins 5V, RX, TX, GND). V1.0 boards also have a 2x4 2.0 mm header
  on the back, which must be removed.
- Anker 313 power bank, 149 x 68 x 14, centred: x -74.5..74.5, y -36.47..31.53, z -28.8..-14.8, ports at +X.
- Harness: PH2.0 plugs + a ZH1.5 4-pin plug + 4 radar wires (5V -> I2C VCC with H8 on 5 V, GND ->
  I2C GND, TX -> Sensor AD = GPIO6, RX -> 10 kOhm -> Sensor 3V3), a USB cable with a 90-degree USB-A
  plug (cable leaves upward) to the board's USB-C, and the button wires spliced into that cable.
- On/off button: YIJIA YJ-GQ12BF-10EZ, 12 mm metal latching, flat head, ring LED (6 V LED version),
  M12 x 0.75, panel 8 mm max.
- Hardware: 4 M3 heat-set inserts (4.6 x 5.7), 4 M3x10 countersunk lid screws (DIN 7991), 4 M3x6
  cap screws for the board (DIN 912), a 1 mm foam pad (squeezes to about 0.5) between bank and tray.

## Requirements
1. Four printed parts.
   - BODY: shell, bank pocket, charging tunnel, 4 insert posts at the grip ends, and a notch in the
     top wall (x -19.7..30.7) and floor for the radar head, with sloped 45 deg rim pockets.
   - HEAD: the radar bay. Outer x -19.5..30.5 (the right 11 mm is the LD2410B bay), y 25.25..44.66, z -45.3..4.8: it juts 8.8 mm out of the top
     edge and has a chin 14.3 mm below the back. Its shelf (z -31..-29) fills the floor notch and
     carries the bank's edge; two 45 deg wedge flanges rest in the rim pockets.
   - TRAY: carries the board (4 posts, M3x6 up into the standoffs); a plain frame with a centre rib,
     resting on the bank through the foam pad.
   - LID: the bezel. It clamps the glass edge and carries the button and the thumb rest; a front tab
     (x -19.5..30.5 to y 44.66) closes the top of the head and keeps the radar in its slots; a keeper rib
     behind the LD2410B keeps it in its slots too; another
     holds the SC16IS750 bridge in its grip cradle.
2. Full-height screen. The cavity is only as tall as the board: y -36.7..32.01, so the case body is
   74.6 mm top to bottom (38.8 mm thick with the lid). Window 102.4 x 64.1 (1.5 mm lip on the glass all
   round) with a 1.5 mm 45 deg bevel. The lid lip runs only at the grip ends (|x| > 58), clear of the glass.
3. Console grips: the bank is centred and the cavity runs to x +-100.5, so each end is free.
   Plan corners R32, R4 bottom edge, R1.5 lid edge, 2 mm walls with a concentric inner fillet, flush
   countersunk lid screws.
4. Button on the lid at (81, 16): 28 mm spherical thumb dish 2 mm deep, head pocket 14.6 (head 1.4 below
   the lid surface), 3.5 mm x 20 mm boss under the lid as the mounting panel; the same dish at (-81, 16).
5. Radar orientation. Held flat, screen up, top edge forward, the horizontal plane is the device XY
   plane. For a true left/right +-60 deg fan the module stands upright (long side along Z) at the
   top-edge centre: PCB x -6.9..8.1, y 33.3..34.6, z -39.7..4.3, antenna face +Y, TX end up, socket end
   down. This is the manual's wall-mount picture turned 180 deg about the boresight, so the firmware
   flips the sign of x (confirm with a walk test).
6. Radar window (LD2450 manual section 9). Antenna face to inner wall 6.21 mm (half a wavelength in
   air; whole multiples of half a wavelength, +-1.2). Front wall 3.85 mm = half a wavelength in PETG
   (eps_r 2.6). Nothing printed, no wire and no screw in the +-60 x +-35 deg beam from the antenna area
   (x -4.8..4.75, z -36.6..-1.9) to the wall; the refracted beam (+-32.5 x +-20.8 deg) must cross only
   the front wall; the air in front of the head must be clear.
7. Radar cradle in the head: two posts with 1.5 mm slots that take the PCB's long edges 0.8 mm deep
   (0.2 short of the slot bottom). The module stands on the post bases, so the ZH1.5 plug under it
   carries no load; the lid tab is 0.5 above its top. Front lips only outside the beam; top webs tie the
   posts to the side walls. No crossbar, so the module slides down from the top with its plug on.
8. Wires: from the plug along the chin floor (-X), up beside the left post, back (-Y) under the board,
   along a lane under the board's top edge, down beside the headers and into the PH2.0 plug backs. Each
   wire at its own height so none cross. The 10 kOhm resistor sits inline on the RX wire under 12 mm of
   heat-shrink, on its lane. Room is left for a later RX wire from a free GPIO.
9. Chin: printable with no supports (prints upright, chin down), 3.8 mm 45 deg chamfer on its rear
   edge (kept 2 mm thick inside), 2 mm chamfer on the front edge. On a desk the device lies on its back
   on the chin and the back's rear edge: report the tilt.
10. Assembly order, every path collision-free:
    1. Head straight down into the notch.
    2. Radar with plug and wires straight down into the slots.
    3. Bank straight down into its pocket (onto the head's shelf).
    4. Plug in the USB-A.
    5. Board on the tray (bench), screws from below; plug the radar wires into the headers.
    6. Lower the tray + board onto the foam pad, wires into their lane.
    7. USB-C; flash; bench check: 2 people show 2 dots.
    8. Lower the lid with the button and screw it down.
11. Charging: 13.5 x 8 opening with a guide tunnel to the bank's USB-C input (wall at +X, y 1.53, z -21.8).
12. Prints without supports. No walls under 0.8 mm. Watertight meshes. Every part fits a 220 mm bed.
13. Second radar (standard part): room in the head, right of the LD2450, for an HLK-LD2410B
    (PCB 35 x 7 x 1.0) standing upright at x 10..17, y 33.6..34.6, z -37.6..-2.6, facing out through the
    same window: antenna face y 34.6 (6.21 to the wall, same 3.85 wall). Its +-60 x +-60 deg beam from the
    antennas (x 11.5..15.5, z -31.6..-8.6) must be clear, and it and its parts must stay out of the
    LD2450's +-60 x +-35 beam. Its UART reaches the board through an SC16IS750 I2C-UART bridge
    (27.9 x 22.9 x 1.6) standing upright in a slotted cradle in the left grip (x -86.0..-84.4), held by a lid
    rib: LD2410B TX -> bridge RX, RX <- TX, 5 V/GND; bridge SDA/SCL into the I2C plug's free pins and
    5 V/GND spliced onto red/black. Set the LD2410B to 115200 baud (the bridge's 14.7456 MHz crystal
    cannot make 256000).
14. Power: with both radars the load is 0.51-0.56 A, over the button's 0.5 A, so the button drives the gate of
    an AO3401A P-MOSFET in the 5 V line (100 kOhm gate pull-up), sleeved on the USB lead.
15. Colour: black PETG, matte; the guide and viewer show it with 0.2 mm layer lines in each part's print
    direction.

## Print orientation
- Head: upright, chin down, 100% infill (the front wall is the radar window).
- Body: floor down. Lid: top face down. Tray: plate down.
- Black PETG, 4 walls. No supports.

## Changes from v3
- Radar HLK-LD2410B -> HLK-LD2450, in the new printed head instead of the tray cradle.
- Body: notch in the top wall and floor, sloped rim pockets. Tray: radar rail, slotted posts and beam
  cut-out removed. Lid: front tab.
- Harness: ZH1.5 4-pin plug, 4 wires instead of 3, inline 10 kOhm pull-up on RX.

## Checks before calling it done (housing/test_housing.py)
- One valid solid per part; watertight, consistently wound STL.
- Zero interference between the printed parts, every component, the button and all the hardware.
- Clearances in range. Collision-free assembly paths: head, radar + plug, bank, tray, board, lid + button.
- Bed fit, overhang report, wall thickness.
- Radar window: H = 6.2, half-wave wall, beam clear across +-60 x +-35, refracted beam inside the front
  wall, air in front clear.
- Radar mount and wires: module on the post bases, no load on the ZH1.5, exactly 4 wires on the right
  pins, wires not touching each other, the walls or the board, the resistor on the RX wire.
- Fasteners, button ergonomics, mass and balance, desk tilt.
- Second radar (group 9): LD2410B on its post bases and to the lid rib, half-wave gap, its beam clear and
  inside the front wall, no overlap with the LD2450's beam either way, bridge in its grip cradle and to its
  lid rib, 8 new wires on the right pins and clear of everything, insertion paths, baud-rate warning.
- Power (group 7): load with both radars, MOSFET rating and loss, battery-life estimate.
