#!/usr/bin/env python3
"""Run the real radar firmware in Espressif's QEMU (machine esp32s3) with simulated parts.

  python firmware/sim/run_qemu.py            build, start parts_server.py + QEMU with a window
  python firmware/sim/run_qemu.py --check    headless ~25 s run, screenshots + assertions, exit 0/1
  options: --no-build  --no-ld2410  --scenario NAME  --keep-open (with --check)

Wiring: QEMU UART0 = console log, UART1 = LD2450 stream (client of 127.0.0.1:5551),
UART2 = I2C tunnel (client of :5552, used by firmware/sim/components/qemu_shim). Control port :5553.
"""
import argparse
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.dirname(HERE)
OUT = os.path.join(HERE, "out")
BUILD = os.path.join(FW, ".pio", "build", "qemu")
QEMU = os.environ.get("QEMU_XTENSA") or shutil.which("qemu-system-xtensa") or "qemu-system-xtensa"
ESPTOOL = os.path.join(os.path.expanduser("~"), ".platformio", "packages", "tool-esptoolpy", "esptool.py")
P_UART0, P_UART1, P_I2C, P_CTL, P_MON = 5550, 5551, 5552, 5553, 5554


def build():
    env = dict(os.environ, PYTHONUTF8="1")
    r = subprocess.run([sys.executable, "-m", "platformio", "run", "-e", "qemu"], cwd=FW, env=env)
    if r.returncode:
        sys.exit("build failed")


def merge_flash():
    img = os.path.join(OUT, "flash.bin")
    cmd = [sys.executable, ESPTOOL, "--chip", "esp32s3", "merge_bin", "--fill-flash-size", "16MB", "-o", img,
           "0x0", os.path.join(BUILD, "bootloader.bin"),
           "0x8000", os.path.join(BUILD, "partitions.bin"),
           "0x10000", os.path.join(BUILD, "firmware.bin")]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit("esptool merge_bin failed:\n" + r.stdout + r.stderr)
    return img


def wait_port(port, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", port), 0.5).close()
            return True
        except OSError:
            time.sleep(0.1)
    return False


class LineTap(threading.Thread):
    """Connects to a QEMU TCP serial server, logs every line to a file and keeps them in memory."""

    def __init__(self, port, path, echo):
        super().__init__(daemon=True)
        self.port, self.echo, self.lines, self.stop = port, echo, [], False
        self.f = open(path, "w", encoding="utf-8", errors="replace")

    def run(self):
        s = None
        for _ in range(100):
            try:
                s = socket.create_connection(("127.0.0.1", self.port), 1)
                break
            except OSError:
                time.sleep(0.1)
        if not s:
            return
        buf = b""
        s.settimeout(0.5)
        while not self.stop:
            try:
                d = s.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if not d:
                break
            buf += d
            while b"\n" in buf:
                ln, buf = buf.split(b"\n", 1)
                t = re.sub(r"\x1b\[[0-9;]*m", "", ln.decode("utf-8", "replace").rstrip("\r"))
                self.lines.append(t)
                self.f.write(t + "\n")
                self.f.flush()
                if self.echo:
                    print(t, flush=True)

    def text(self):
        return "\n".join(self.lines)


class Line:
    """Tiny request/response client for the parts_server control port and the QEMU monitor."""

    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), 3)
        self.s.settimeout(3)

    def ask(self, cmd, until=b"\n", timeout=3.0):
        self.s.sendall(cmd.encode() + b"\n")
        buf, end = b"", time.time() + timeout
        while time.time() < end and not (buf.endswith(until) if until == b"\n" else buf.rstrip().endswith(until)):
            try:
                buf += self.s.recv(65536)
            except socket.timeout:
                break
        return buf.decode("utf-8", "replace")


def ppm_to_png(ppm, png):
    with open(ppm, "rb") as f:
        data = f.read()
    m = re.match(rb"P6\s+(\d+)\s+(\d+)\s+(\d+)\s", data)
    w, h = int(m.group(1)), int(m.group(2))
    px = data[m.end():]
    raw = b"".join(b"\x00" + px[y * w * 3:(y + 1) * w * 3] for y in range(h))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    with open(png, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
                chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
    return w, h, px


def screenshot(mon, name):
    ppm = os.path.join(OUT, name + ".ppm")
    mon.ask("screendump " + ppm.replace("\\", "/"), until=b"(qemu)", timeout=5)
    for _ in range(30):
        if os.path.exists(ppm) and os.path.getsize(ppm) > 1000:
            time.sleep(0.2)
            break
        time.sleep(0.1)
    png = os.path.join(OUT, name + ".png")
    w, h, px = ppm_to_png(ppm, png)
    os.remove(ppm)
    colours = len(set(px[i:i + 3] for i in range(0, len(px), 3 * 97)))
    return png, w, h, colours


def state(ctl):
    return json.loads(ctl.ask("state"))


def wait_for(pred, timeout, what, notes):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pred():
            return True
        time.sleep(0.4)
    notes.append("WAIT timed out after %.0f s: %s" % (timeout, what))
    return False


def check_run(args, uart0, ctl, mon):
    """Polls for each milestone instead of using fixed delays: how fast QEMU renders depends on the host."""
    fails, notes = [], []

    def ok(cond, msg):
        (notes if cond else fails).append(("PASS " if cond else "FAIL ") + msg)

    def log():
        return uart0.text()

    def backlight_on():
        outs = re.findall(r"ch422g: outputs 0x([0-9A-Fa-f]{2}): ESP_OK", log())
        return bool(outs) and int(outs[-1], 16) & 0x04 != 0

    shots = []
    wait_for(lambda: "LVGL started" in log(), 60, "LVGL start", notes)
    wait_for(backlight_on, args.frame_timeout, "first frames drawn (backlight on)", notes)
    shots.append(screenshot(mon, "boot_" + args.tag))
    ctl.ask("press 400 240")                       # held until the firmware has polled it (frames can take seconds)
    wait_for(lambda: re.search(r"touch down at 4\d\d,2\d\d", log()), 40, "touch down in the log", notes)
    time.sleep(0.5)
    ctl.ask("release")
    time.sleep(1.5)
    shots.append(screenshot(mon, "after_tap_" + args.tag))

    def radar_seq():
        v = re.findall(r"radar: sensor=\d+ link=\d+ seq=(\d+)", log())
        return int(v[-1]) if v else 0

    wait_for(lambda: radar_seq() > 5, 40, "radar frames", notes)
    if args.no_ld2410:
        wait_for(lambda: state(ctl)["i2c"]["nacks"] >= 40, 60, "repeated bridge probes", notes)
    else:
        wait_for(lambda: re.search(r"radar: sensor=3", log()), 60, "both sensors fused", notes)
    if not args.no_ld2410:                          # unplug and replug the bridge: 3-strike drop, re-probe, re-attach
        ctl.ask("bridge off")
        wait_for(lambda: "bridge lost" in log(), 30, "bridge lost message", notes)
        ctl.ask("bridge on")
        wait_for(lambda: len(re.findall(r"SC16IS750 at 0x4D, 115200 baud", log())) >= 2, 30, "bridge re-attached", notes)
        wait_for(lambda: state(ctl)["i2c"]["transactions"] > 0 and state(ctl).get("sc16_present"), 5, "host bridge on", notes)
    time.sleep(max(0.0, args.min_run - (time.time() - args.t0)))
    shots.append(screenshot(mon, "final_" + args.tag))
    st = state(ctl)
    text = log()
    notes.append("state: " + json.dumps(st))

    ok("LVGL started" in text, "boot reached LVGL")
    ok(re.search(r"ch422g: config 0x01 .*ESP_OK", text) is not None, "CH422G configured (IO0..7 outputs)")
    outs = [int(m, 16) for m in re.findall(r"ch422g: outputs 0x([0-9A-Fa-f]{2}): ESP_OK", text)]
    ok(any(v & 0x08 for v in outs), "CH422G LCD reset output high (EXIO3)")
    ok(bool(outs) and outs[-1] & 0x04 != 0, "CH422G backlight on after first frames (EXIO2); outputs seen: " +
       ",".join("%02X" % v for v in outs))
    ok("touch GT911" in text, "GT911 initialised (id read over the tunnel)")
    ok(re.search(r"touch down at 4\d\d,2\d\d", text) is not None, "tap at 400,240 reached LVGL through GT911")
    ok(st["i2c"]["transactions"] > 20, "host saw I2C transactions: %s" % st["i2c"])
    ok(st["ld2450_frames"] > 5, "LD2450 frames streamed by host: %d" % st["ld2450_frames"])
    seqs = [int(m) for m in re.findall(r"radar: sensor=\d+ link=\d+ seq=(\d+)", text)]
    ok(bool(seqs) and seqs[-1] > 5, "LD2450 frames parsed by the firmware (radar seq %s)" % (seqs[-1:] or "none"))
    sens = re.findall(r"radar: sensor=(\d+)", text)
    if args.no_ld2410:
        ok("SC16IS750 at" not in text, "no SC16IS750 found when the bridge is absent")
        ok(st["i2c"]["nacks"] > 0, "probe NACKs seen by host: %d" % st["i2c"]["nacks"])
        ok(bool(sens) and sens[-1] == "1", "radar runs LD2450-only (sensor=%s)" % (sens[-1:] or "none"))
    else:
        ok(re.search(r"SC16IS750 at 0x4D, 115200 baud", text) is not None, "SC16IS750 found, 115200 baud set")
        ok(st["sc16_baud"] == 115200, "host sees SC16IS750 divisor for 115200 baud: %s" % st["sc16_baud"])
        ok("from the bridge UART" in text, "LD2410B bytes read through the bridge")
        ok("3" in sens, "radar fused both sensors (sensor values seen: %s)" % sorted(set(sens)))
        ok("bridge lost" in text, "unplugged bridge dropped after 3 failed transactions")
        ok(len(re.findall(r"SC16IS750 at 0x4D, 115200 baud", text)) >= 2, "bridge found again by the periodic re-probe")
    for png, w, h, colours in shots:
        ok((w, h) == (800, 480) and colours > 8, "%s is %dx%d with %d sampled colours" % (os.path.basename(png), w, h, colours))
    ok("Guru Meditation" not in text and "abort()" not in text, "no panic")
    return fails, notes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--no-ld2410", action="store_true", help="bridge absent")
    ap.add_argument("--scenario", default="walkers")
    ap.add_argument("--min-run", type=float, default=25, help="check mode: minimum run time, seconds")
    ap.add_argument("--frame-timeout", type=float, default=240, help="check mode: wait for the first rendered frames")
    args = ap.parse_args()
    args.tag = "nobridge" if args.no_ld2410 else "full"
    os.makedirs(OUT, exist_ok=True)
    if not args.no_build:
        build()
    img = merge_flash()

    ps_cmd = [sys.executable, os.path.join(HERE, "parts_server.py"), "--scenario", args.scenario]
    if args.no_ld2410:
        ps_cmd.append("--no-ld2410")
    parts = subprocess.Popen(ps_cmd)
    if not wait_port(P_CTL):
        parts.terminate()
        sys.exit("parts_server did not start")

    cmd = [QEMU, "-machine", "esp32s3", "-m", "8M",
           "-global", "driver=ssi_psram,property=is_octal,value=true",
           "-drive", "file=%s,if=mtd,format=raw" % img,
           "-serial", "tcp:127.0.0.1:%d,server,nowait" % P_UART0,
           "-serial", "tcp:127.0.0.1:%d" % P_UART1,
           "-serial", "tcp:127.0.0.1:%d" % P_I2C,
           "-monitor", "tcp:127.0.0.1:%d,server,nowait" % P_MON,
           "-display", "sdl"]
    # Headless check: SDL's dummy video driver. "-display none" makes the virtual panel's update take seconds per
    # call (the guest spins in draw_bitmap), the dummy SDL display refreshes at the normal rate.
    env = dict(os.environ, SDL_VIDEODRIVER="dummy") if args.check else None
    q = subprocess.Popen(cmd, env=env)
    uart0 = LineTap(P_UART0, os.path.join(OUT, "uart0_%s.log" % args.tag), echo=not args.check)
    code = 0
    try:
        uart0.start()
        if not args.check:
            print("QEMU running; close the window or press Ctrl+C to stop. Control port: nc 127.0.0.1 %d" % P_CTL)
            q.wait()
            return
        t0 = time.time()
        args.t0 = t0
        ctl = Line(P_CTL)
        wait_port(P_MON)
        mon = Line(P_MON)
        mon.s.recv(4096)
        fails, notes = check_run(args, uart0, ctl, mon)
        print("\n".join(notes))
        if fails:
            print("\n".join(fails))
            print("--- last UART0 lines ---")
            print("\n".join(uart0.lines[-40:]))
            code = 1
        print("RESULT:", "FAIL" if fails else "PASS", "(%s)" % args.tag)
    except KeyboardInterrupt:
        pass
    finally:
        uart0.stop = True
        for p in (q, parts):
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
    sys.exit(code)


if __name__ == "__main__":
    main()
