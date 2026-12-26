#!/usr/bin/env python3
"""Hardware-part emulators for the ESP32-S3 radar firmware running in QEMU.

  127.0.0.1:5551  UART1 stream: LD2450 report frames (default 10 Hz, real-time paced)
  127.0.0.1:5552  UART2 stream: I2C tunnel (see parts/bus.py for the framing)
  127.0.0.1:5553  line-based control: tap X Y | press X Y | release | bridge on|off | state

QEMU connects to 5551 and 5552 as a client, so start this server first.
"""
import argparse
import json
import socket
import socketserver
import sys
import threading
import time

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from parts import ld2450                      # noqa: E402
from parts.bus import I2CBus, TunnelParser    # noqa: E402
from parts.ch422g import CH422G               # noqa: E402
from parts.gt911 import GT911                 # noqa: E402
from parts.ld2410 import LD2410               # noqa: E402
from parts.sc16is750 import SC16IS750         # noqa: E402
from parts.scene import Scene                 # noqa: E402


class Clock:
    def __init__(self):
        self.t0 = time.monotonic()

    def __call__(self):
        return time.monotonic() - self.t0


class Parts:
    def __init__(self, args):
        self.args = args
        self.lock = threading.RLock()
        self.clock = Clock()
        self.scene = Scene.load(args.scenario)
        self.log = (lambda m: print("[%8.3f] %s" % (self.clock(), m), file=sys.stderr, flush=True)) if args.verbose else None
        self.bus = I2CBus(self.log)
        self.ch422g = CH422G()
        self.gt911 = GT911(args.addr_gt911, clock=self.clock)
        self.bus.attach(self.ch422g)
        self.bus.attach(self.gt911)
        self.ld2410 = self.sc16 = None
        self.sc16_present = False
        if not args.no_ld2410:
            self.ld2410 = LD2410(self.scene, baud=args.ld2410_baud, period_s=1.0 / args.ld2410_hz)
            self.bridge_on()
        self.ld2450_frames = 0

    def bridge_on(self):
        """(Re)attach the SC16IS750 in its power-on state; bytes sent while it was off are lost."""
        with self.lock:
            if self.sc16:
                self.bus.detach(self.sc16)
            self.ld2410.out.clear()
            self.sc16 = SC16IS750(self.ld2410, addr=self.args.addr_sc16, clock=self.clock,
                                  nack_reset=not self.args.sc16_lenient_reset)
            self.bus.attach(self.sc16)
            self.sc16_present = True

    def bridge_off(self):
        with self.lock:
            if self.sc16:
                self.bus.detach(self.sc16)
            self.sc16_present = False

    def ld2450_frame(self):
        t = self.clock()
        with self.lock:
            self.ld2450_frames += 1
        return ld2450.encode_frame(self.scene.ld2450_targets(t))

    def state(self):
        with self.lock:
            return {
                "t": round(self.clock(), 3),
                "ch422g": self.ch422g.state(),
                "gt911": self.gt911.state(),
                "sc16_present": self.sc16_present,
                "sc16": self.sc16.state() if self.sc16_present else None,
                "sc16_baud": self.sc16.baud if self.sc16_present else None,
                "ld2410": self.ld2410.state() if self.ld2410 else None,
                "ld2450_frames": self.ld2450_frames,
                "i2c": {"transactions": self.bus.transactions, "nacks": self.bus.nacks},
            }

    def control(self, line):
        w = line.split()
        if not w:
            return "ERR empty"
        c = w[0].lower()
        try:
            if c in ("tap", "press") and len(w) == 3:
                x, y = int(w[1]), int(w[2])
                with self.lock:
                    self.gt911.inject_touch(x, y)
                if c == "tap":
                    threading.Timer(0.15, self._release).start()
                return "OK"
            if c == "release":
                self._release()
                return "OK"
            if c == "bridge" and len(w) == 2 and w[1].lower() in ("on", "off") and self.ld2410:
                (self.bridge_on if w[1].lower() == "on" else self.bridge_off)()
                return "OK"
            if c == "state":
                return json.dumps(self.state())
        except ValueError:
            pass
        return "ERR usage: tap X Y | press X Y | release | bridge on|off | state"

    def _release(self):
        with self.lock:
            self.gt911.release()


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class StreamHandler(socketserver.BaseRequestHandler):
    def handle(self):
        p = self.server.parts
        self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        period = 1.0 / p.args.ld2450_hz
        nxt = time.monotonic()
        try:
            while True:
                self.request.sendall(p.ld2450_frame())
                nxt += period
                time.sleep(max(0.0, nxt - time.monotonic()))
        except OSError:
            pass


class TunnelHandler(socketserver.BaseRequestHandler):
    def handle(self):
        p = self.server.parts
        self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        parser = TunnelParser(p.bus)
        try:
            while True:
                data = self.request.recv(4096)
                if not data:
                    return
                with p.lock:
                    rsp = parser.feed(data)
                if rsp:
                    self.request.sendall(rsp)
        except OSError:
            pass


class ControlHandler(socketserver.StreamRequestHandler):
    def handle(self):
        p = self.server.parts
        try:
            for raw in self.rfile:
                self.wfile.write((p.control(raw.decode("utf-8", "replace").strip()) + "\n").encode())
        except OSError:
            pass


def serve(handler, port, parts):
    srv = Server(("127.0.0.1", port), handler)
    srv.parts = parts
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenario", default="walkers", help="empty|still|single|pair|walkers or a JSON file")
    ap.add_argument("--addr-sc16", type=lambda s: int(s, 0), default=0x4D, help="SC16IS750 7-bit address")
    ap.add_argument("--addr-gt911", type=lambda s: int(s, 0), default=0x5D)
    ap.add_argument("--no-ld2410", action="store_true", help="bridge absent: all SC16IS750 addresses NACK")
    ap.add_argument("--sc16-lenient-reset", action="store_true",
                    help="ACK the IOControl SRESET write (datasheet says the chip NACKs it) for firmware bring-up")
    ap.add_argument("--ld2410-baud", type=int, default=115200, help="baud the LD2410B is configured for")
    ap.add_argument("--ld2410-hz", type=float, default=10.0)
    ap.add_argument("--ld2450-hz", type=float, default=10.0)
    ap.add_argument("--port-uart1", type=int, default=5551)
    ap.add_argument("--port-i2c", type=int, default=5552)
    ap.add_argument("--port-ctl", type=int, default=5553)
    ap.add_argument("--verbose", action="store_true", help="log every I2C transaction to stderr")
    args = ap.parse_args()
    parts = Parts(args)
    serve(StreamHandler, args.port_uart1, parts)
    serve(TunnelHandler, args.port_i2c, parts)
    serve(ControlHandler, args.port_ctl, parts)
    print("parts_server: UART1 :%d  I2C tunnel :%d  control :%d  scenario=%s sc16=%s" % (
        args.port_uart1, args.port_i2c, args.port_ctl, args.scenario,
        "absent" if args.no_ld2410 else "0x%02X" % args.addr_sc16), file=sys.stderr, flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
