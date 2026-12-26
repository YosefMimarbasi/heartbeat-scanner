# Heartbeat scanner

A hand-held 24 GHz radar that shows where people are on a live radar screen. It senses through plastic,
cloth, and thin walls and works from inside its printed case.

- Moving people are tracked by an HLK-LD2450 (up to 3 targets, x/y position and speed, 10 Hz).
- A second radar, the HLK-LD2410B, reports still people (breathing-level motion) as a range, and the firmware
  fuses it with the LD2450 tracks so a person who stops moving is not dropped.
- An ESP32-S3 on a Waveshare 4.3" touch board draws the 800x480 screen with LVGL.
- The case is 3D printed (body, lid, board tray, radar head). A power bank under the board runs everything.

Live demo (the real UI code compiled to WebAssembly, driven by a simulated room): https://yosef.click/heartbeat-demo/

Either radar can be missing. The firmware auto-detects which one is sending and runs with the LD2450 only,
the LD2410B only, both, or neither.

## Repository layout

| Path | Contents |
|------|----------|
| `CAD/` | Housing (Python/build123d scripts and STEP/STL files), part models, assembly and wiring STEP files, the interactive build guide (`CAD/docs/guide.html`), `CAD/DIMENSIONS.md` with every dimension and its source |
| `display/model/` | Portable C: LD2450 and LD2410B frame parsers, tracker, fusion, radar state (`radar.c`), room and sensor simulators. Native unit tests in `model/tests/` |
| `display/ui/` | LVGL 9.2 UI (radar scope, HUD, fonts, image assets) |
| `display/sim/` | Browser simulator: `build.py` compiles LVGL + `ui/` + `model/` to `sim/web/sim.wasm` |
| `display/tools/` | `run_tests.py`, `fetch_lvgl.py`, `toolchain.py`, and asset/font generators |
| `firmware/` | ESP-IDF 5.3 project for the ESP32-S3 board. It compiles the same `display/model` and `display/ui` sources as the simulator |
| `.github/workflows/ci.yml` | CI: unit tests, simulator build, firmware build |

## Parts

From the build guide (`CAD/docs/guide.html`, "parts") and `CAD/DIMENSIONS.md`. Prices are not listed.

- Waveshare ESP32-S3-Touch-LCD-4.3 (SKU 25948, non-B): ESP32-S3-WROOM-1-N16R8 (16 MB flash, 8 MB octal PSRAM),
  800x480 RGB panel, GT911 touch, 106 x 68 mm board
- HLK-LD2450 24 GHz radar
- HLK-LD2410B 24 GHz radar
- SC16IS750 I2C-to-UART bridge breakout (SparkFun BOB-09981 outline, 14.7456 MHz crystal)
- Anker 313 PowerCore 10K power bank (A1229)
- Short USB-A to USB-C cable with a 90 degree USB-A plug
- 12 mm metal latching push button with ring LED (YJ-GQ12BF-10EZ)
- AO3401A P-channel MOSFET, 100 kOhm resistor (power switch), 10 kOhm resistor (LD2450 RX pull-up)
- JST ZH1.5 4-pin lead, PH2.0 to Dupont cables (3- and 4-pin), 24 AWG hook-up wire, heat-shrink tubing
- 4 x M3 heat-set inserts, 4 x M3x10 countersunk screws, 4 x M3x6 socket head cap screws
- Foam pad, 0.5 to 1 mm
- 4 printed parts in black PETG: body, lid, board tray, radar head (no supports; print settings in `CAD/DIMENSIONS.md`)

Tools: 3D printer, soldering iron, wire stripper, multimeter, 16 mm spanner or pliers, 2 and 2.5 mm hex keys.

## Wiring summary

Full detail, with wire lanes and positions, is in `CAD/DIMENSIONS.md` and the guide's schematics.

- Power: the power bank's USB-A output feeds the board's USB-C port. The AO3401A switches the 5 V line;
  the latching button drives its gate (the load is 0.5 A or more with both radars, above the button's own rating).
- LD2450 (5 V, 3.3 V UART, 256000 8N1): 5 V and GND from the board's I2C header, its TX to the
  "Sensor AD" header (GPIO6). Its RX goes through a 10 kOhm pull-up to 3V3 and is not driven by the ESP32.
  The firmware only listens to it.
- LD2410B: wired to the SC16IS750 bridge (TX to bridge RX, RX to bridge TX, VCC to VIN, GND to GND).
  The bridge is on the same I2C bus as the touch controller and I/O expander (SDA GPIO8, SCL GPIO9).
  The bridge's crystal cannot produce 256000 baud, so the LD2410B must be set to 115200 baud once,
  with the HLKRadarTool phone app over Bluetooth.
- Bridge address: the firmware probes I2C addresses 0x48 to 0x4F and uses the first that answers
  (0x4D is the SparkFun default) and passes a scratch-register test. If the bridge is missing it retries every
3 s and recovers when plugged in. There is no IRQ line; the firmware polls the RX FIFO level every 10 ms.
The bridge UART runs at 115200 8N1; the LD2410B ships at 256000 baud and keeps the new setting once changed.

## Firmware

`firmware/` is an ESP-IDF 5.3 project (target `esp32s3`). Structure:

- `main/main.c` starts the board, the radar model, the sensor tasks, and the UI.
- `components/board/` brings up I2C, the CH422G expander, the RGB panel, GT911 touch, the backlight, and LVGL.
- `components/sensors/` reads the LD2450 on UART1 and the LD2410B through the bridge into stream buffers.
- `components/radar_core/` builds `display/model` and `display/ui` unchanged.

All `radar_*` and `lv_*` calls run in the single LVGL task; the sensor tasks only fill stream buffers.

Build and flash with ESP-IDF 5.3 installed and its environment exported:

```
cd firmware
idf.py set-target esp32s3
idf.py build
idf.py -p COMx flash monitor
```

If the serial port is not found, enter the ROM bootloader: hold BOOT, plug in USB, release. PlatformIO also
works from `firmware/` (platform espressif32 6.9, board esp32-s3-devkitc-1 with 16 MB flash):
`python -m platformio run`, `-t upload`, `device monitor`. On Windows set `PYTHONUTF8=1` first or PlatformIO
crashes on a Unicode print. The first build downloads about 1.5 GB of toolchains and framework. The first build downloads LVGL 9.2.2 and
`esp_lcd_touch_gt911` through the IDF component manager.

Board details (from the Waveshare wiki and demo code):

- I2C: SDA GPIO8, SCL GPIO9, shared by the CH422G (0x24 config, 0x38 output), GT911 (0x5D, INT GPIO4 polled), and the SC16IS750 bridge.
- RGB panel: VSYNC 3, HSYNC 46, DE 5, PCLK 7; data D0..D15 = GPIO 14, 38, 18, 17, 10 (B3-B7), 39, 0, 45, 48, 47, 21 (G2-G7), 1, 2, 42, 41, 40 (R3-R7).
- CH422G outputs: EXIO1 touch reset, EXIO2 backlight, EXIO3 LCD reset, EXIO4 SD CS, EXIO5 USB select.
- Display: 16 MHz pixel clock (Waveshare demo value; 14 MHz fallback in `components/board/board_pins.h`), two RGB565
  frame buffers in PSRAM plus a 10-line bounce buffer in internal SRAM, LVGL direct mode with buffer swap synced
  to frame end. The backlight stays off until the first frames are drawn.
- LVGL is configured through Kconfig in `sdkconfig.defaults`; `radar_core` compiles `display/model` and `display/ui` in place.

CI only checks that the firmware compiles.

## Run the simulator

```
pip install ziglang
python display/sim/build.py
python -m http.server -d display/sim/web 8000
```

Open http://localhost:8000/. `build.py` clones LVGL v9.2.2 into `display/third_party/lvgl` if it is missing
(needs git and network); that folder is not tracked. The Zig compiler is taken from the `ZIG` environment
variable, then `zig` on PATH, then `python -m ziglang`. `python display/sim/build.py --clean` rebuilds everything.

## Simulator: the real firmware in QEMU

The firmware itself (ESP-IDF, FreeRTOS, LVGL UI, the real CH422G / GT911 / SC16IS750 / LD2450 driver code) runs in
Espressif's QEMU (`esp32s3` machine) against simulated parts (`firmware/sim/parts_server.py`):

```
python firmware/sim/run_qemu.py            # builds PlatformIO env "qemu", opens the 800x480 window
python firmware/sim/run_qemu.py --check    # headless run: screenshots in firmware/sim/out/, asserts, exit code 0/1
python firmware/sim/run_qemu.py --check --no-ld2410    # same with the SC16IS750 / LD2410B bridge absent
```

QEMU: set `QEMU_XTENSA` to `qemu-system-xtensa`, or put it on PATH. Get it from https://github.com/espressif/qemu/releases
(`qemu-xtensa-softmmu-...` for your OS) or with `idf_tools.py install qemu-xtensa`.
Only the panel driver (virtual RGB panel instead of the RGB peripheral) and the I2C transport (UART2 tunnel to the
host, because QEMU's ESP32-S3 has no I2C controller) differ from the hardware build; both live behind `BOARD_QEMU`
and `firmware/sim/components/qemu_shim`. Timing, electrical behaviour, RF and DMA/cache behaviour are not simulated.

## Run the tests

```
python display/tools/run_tests.py
```

This compiles each `display/model/tests/test_*.c` with the model sources (gcc, cc, clang, or Zig's C compiler;
set `CC` to choose), runs it, and exits non-zero on any failure. Tests cover the two protocol parsers
(including fuzzing), the tracker and fusion, and every simulated scenario against the room's ground truth.

The housing checks (`CAD/housing/test_housing.py`) need build123d, trimesh, and numpy and are run by hand;
they are not part of CI. Results are stored in `CAD/docs/test-report.json`.

## Status

- Model, UI, and simulator: working; unit tests pass; the simulator is the live demo above.
- Housing v4: designed and checked against every component model (`test-report.json`). Part dimensions for
  the SC16IS750 breakout and some wiring positions are from vendor listings and need checking against
  the real parts.
- Firmware: written to the interfaces above; `pio run` builds successfully (PlatformIO espressif32 6.9.0, IDF 5.3.1; 660 KB of the 3 MB app partition, RAM 9.7%); CI repeats the build with idf.py. Not yet verified on hardware: 16 MHz pixel clock stability and frame buffer swap on the real panel, board pin
  assignments, the bridge's I2C address, and the LD2410B at 115200 baud should be confirmed on the device.

## License

MIT. See `LICENSE`.
