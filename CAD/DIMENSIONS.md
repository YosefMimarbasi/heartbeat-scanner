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
