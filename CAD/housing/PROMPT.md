# Housing v1: design prompt

Design a 3D-printable housing (FDM, PETG preferred) for the radar heartbeat-sensor device that fully
encloses the electronics and holds every part tightly. Output STL + STEP per printed part, check
every part for collisions against the real component models, and show it in the 3D viewer.
Ergonomics (grip shape, button placement) come in a later revision; v1 is a functional, tight box.

## Parts to hold (all positions in the Waveshare STEP frame; mm)
- Waveshare ESP32-S3-Touch-LCD-4.3 (official STEP). Glass top z = 4.8, PCB z -3.7..-2.1,
  back parts down to z -12.1. Board 106 x 68. Factory M3 hex standoffs under the 4 corner holes at
  (+-49, -32.47) and (+-49, 27.53), standoff bottoms at z -7.7.
  PH2.0 headers on the -X edge, two USB-C ports on the +X edge ("USB" port at y -1.4, z -4.9).
- HLK-LD2410B radar, 35 x 7 PCB (1.0 thick est.), on the +Y side of the board, antenna side facing +Y.
- Anker 313 power bank, 149 x 68 x 14, under the board, ports at the +X end.
- Wiring (harness model): PH2.0 plugs + 3 wires to the radar; USB-A (bank) to USB-C (board) cable
  looping around the +X end.
- NEW on/off switch: 12 mm metal latching push button (panel hole 12 mm, about 30 mm deep behind the
  panel incl. terminals, nut about 16 mm across), wired in series with the USB cable's 5 V (red) wire.

## Requirements
1. Two printed parts: BODY (floor + walls, holds bank, radar, switch, cable bay) and LID (screen bezel
   that also carries the board).
2. Board hangs from the lid: 4 legs drop beside the board corners; a foot under each factory standoff
   takes an M3 x 6 screw from below. The glass is clamped against the bezel. Leg pads continue down to
   0.2 mm above the power bank so the lid also holds the bank down.
3. Screen window sized to the visible area (97.5 x 60 over the glass centre); bezel lip on the glass.
4. Power bank sits in a pocket: 0.2 mm clearance ribs on all sides, end stops beside its ports.
5. Radar held in a cradle: floor fin with a 0.8 mm groove for the bottom PCB edge, end post with a
   groove for the +X edge, a lid rib pressing the top edge. Keep the pin end (-X) free for soldered wires.
6. Radar window in the +Y wall: 0.8 mm thin section in front of the antennas (datasheet: wall 1/8
   wavelength or less), 2 mm air gap to the antenna side.
7. On/off button through the +X end wall (12.2 mm hole) with clearance behind it for the nut and body.
8. Charging access: 13.5 x 8 opening in the +X end wall in line with the bank's USB-C input, with a
   guide tunnel so the charging plug finds the port.
9. Lid fixed to body by 4 M3 screws into heat-set inserts (4.0 mm holes, 8 mm bosses).
10. Walls 2.0 mm, floor 2.0 mm, lid 2.5 mm; outer vertical edges rounded (r 4); no part may intersect
    any component, plug, wire or cable; print without supports where possible.

## Checks before calling it done
- Interference volume = 0 between each printed part and every component in the harness + board model.
- Clearance numbers reported for the bank, board and radar.
- Multi-view renders inspected; overall size and print-bed fit reported.
