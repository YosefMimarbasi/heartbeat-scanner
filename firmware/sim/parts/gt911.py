"""Goodix GT911 capacitive touch controller register model (GT911 programming guide).

Registers are addressed by a 16-bit BIG-endian address sent as the first two bytes of a write transaction;
reads and writes auto-increment.  Used here:
  0x8040        command
  0x8047-0x80FE configuration (0x8047 version, 0x8048/49 X max LE, 0x804A/4B Y max LE, 0x804C touch count)
  0x80FF        config checksum = two's complement of the byte sum of 0x8047..0x80FE
  0x8100        config-fresh flag
  0x8140-0x8143 product ID, ASCII "911" + NUL
  0x8144/45     firmware version, 0x8146/47 X resolution LE, 0x8148/49 Y resolution LE, 0x814A vendor id
  0x814E        status: bit7 buffer ready, bit4 have-key, bits3:0 touch count; the host writes 0 to clear it
  0x814F + 8*i  point i: track id, x lo, x hi, y lo, y hi, size lo, size hi, reserved
Real device at 7-bit address 0x5D (INT low during reset) or 0x14 (INT high).
"""
import time

CFG_START, CFG_END, CFG_CHECKSUM = 0x8047, 0x80FE, 0x80FF
REG_STATUS, REG_POINTS = 0x814E, 0x814F
MAX_POINTS = 5
REG_REFRESH = 0x8056                          # Refresh_Rate: report period = (5 + N) ms


class GT911:
    def __init__(self, addr=0x5D, width=800, height=480, clock=None):
        self.addr = addr
        self.w, self.h = width, height
        self.clock = clock or time.monotonic
        self.mem = bytearray(0x200)             # covers 0x8000..0x81FF
        self.mem[0x8140 - 0x8000: 0x8144 - 0x8000] = b"911\x00"
        self.mem[0x8144 - 0x8000: 0x8146 - 0x8000] = bytes([0x10, 0x00])
        self.mem[0x8146 - 0x8000: 0x814A - 0x8000] = bytes([width & 255, width >> 8, height & 255, height >> 8])
        cfg = {0x8047: 0x41, REG_REFRESH: 5, 0x8048: width & 255, 0x8049: width >> 8, 0x804A: height & 255,
               0x804B: height >> 8, 0x804C: MAX_POINTS}
        for a, v in cfg.items():
            self.mem[a - 0x8000] = v
        self._fix_checksum()
        self.mem[0x8100 - 0x8000] = 1
        self.ptr = 0x8140
        self.touches = []                       # live touches: (x, y)
        self.buf = []                           # snapshot the host reads
        self.ready = False
        self.next_ready = 0.0
        self.status_reads = self.clears = self.point_reads = 0

    def addresses(self):
        return {self.addr}

    def _fix_checksum(self):
        s = sum(self.mem[CFG_START - 0x8000: CFG_END - 0x8000 + 1]) & 0xFF
        self.mem[CFG_CHECKSUM - 0x8000] = (-s) & 0xFF

    # ---- test / control interface ----
    def inject_touch(self, x, y, track=0):
        x = max(0, min(self.w - 1, int(x)))
        y = max(0, min(self.h - 1, int(y)))
        pts = [p for p in self.touches if p[2] != track]
        pts.append((x, y, track))
        self.touches = pts[:MAX_POINTS]
        self._snapshot()

    def release(self):
        self.touches = []
        self._snapshot()                        # the chip reports the release once, with count 0

    def _snapshot(self):
        self.buf = list(self.touches)
        self.ready = True

    def _update(self):
        if self.touches and not self.ready and self.clock() >= self.next_ready:
            self._snapshot()

    # ---- register access ----
    def _rd(self, a):
        if a == REG_STATUS:
            self._update()
            self.status_reads += 1
            return (0x80 | len(self.buf)) if self.ready else 0x00
        if REG_POINTS <= a < REG_POINTS + 8 * MAX_POINTS:
            i, o = divmod(a - REG_POINTS, 8)
            if i >= len(self.buf) or not self.ready:
                return 0
            x, y, tid = self.buf[i]
            self.point_reads += 1
            return (tid, x & 255, x >> 8, y & 255, y >> 8, 0x20, 0x00, 0x00)[o]
        if 0x8000 <= a < 0x8200:
            return self.mem[a - 0x8000]
        return 0

    def _wr(self, a, v):
        if a == REG_STATUS:
            self.clears += 1
            self.ready = False
            self.next_ready = self.clock() + (5 + self.mem[REG_REFRESH - 0x8000]) / 1000.0
            return
        if 0x8000 <= a < 0x8140:
            self.mem[a - 0x8000] = v
            if a == 0x8100 and v == 1:             # guide 4.4: config takes effect when checksum ok and Config_Fresh = 1
                s = sum(self.mem[CFG_START - 0x8000: CFG_END - 0x8000 + 1]) & 0xFF
                if (s + self.mem[CFG_CHECKSUM - 0x8000]) & 0xFF == 0:
                    self.mem[0x8146 - 0x8000: 0x814A - 0x8000] = self.mem[0x8048 - 0x8000: 0x804C - 0x8000]
                    self.w = self.mem[0x8048 - 0x8000] | self.mem[0x8049 - 0x8000] << 8
                    self.h = self.mem[0x804A - 0x8000] | self.mem[0x804B - 0x8000] << 8
                self.mem[0x8100 - 0x8000] = 0

    def i2c_write(self, addr, data):
        if len(data) >= 2:
            self.ptr = (data[0] << 8) | data[1]
            for b in data[2:]:
                self._wr(self.ptr, b)
                self.ptr += 1
        return True

    def i2c_read(self, addr, n):
        out = bytearray()
        for _ in range(n):
            out.append(self._rd(self.ptr))
            self.ptr += 1
        return bytes(out)

    def state(self):
        return {"addr": self.addr, "touching": bool(self.touches),
                "touches": [list(p[:2]) for p in self.touches], "buffer_ready": self.ready,
                "status_reads": self.status_reads, "clears": self.clears}
