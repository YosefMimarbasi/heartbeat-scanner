"""HLK-LD2410B: report frame encoder and command parser (Hi-Link protocol manual V1.03/1.04).

Report frame : F4 F3 F2 F1 | len(u16) | type AA <target data> 55 00 | F8 F7 F6 F5
  type 0x02 basic: state(1) mov_cm(u16) mov_e(1) stat_cm(u16) stat_e(1) det_cm(u16)       (13 data bytes)
  type 0x01 engineering: basic + max_mov_gate(1) max_stat_gate(1) 9 mov energies, 9 static energies, retain(M)
Command frame: FD FC FB FA | len(u16) | cmd(u16) value... | 04 03 02 01
ACK frame    : same framing, data = (cmd | 0x0100)(u16) + return value (starts with u16 status, 0 = ok)

Timing model: the sensor owns a byte queue (arrival_time, byte, baud).  Whoever sits on the other end of
the wire (the SC16IS750 model) pulls bytes whose arrival time has passed.  All times are seconds on one clock.
"""
import struct
from collections import deque

CMD_HDR = bytes([0xFD, 0xFC, 0xFB, 0xFA])
CMD_FTR = bytes([0x04, 0x03, 0x02, 0x01])
RPT_HDR = bytes([0xF4, 0xF3, 0xF2, 0xF1])
RPT_FTR = bytes([0xF8, 0xF7, 0xF6, 0xF5])

BAUD_TABLE = {1: 9600, 2: 19200, 3: 38400, 4: 57600, 5: 115200, 6: 230400, 7: 256000, 8: 460800}
DEFAULT_MOV_SENS = [50, 50, 40, 30, 20, 15, 15, 15, 15]
DEFAULT_STAT_SENS = [0, 0, 40, 40, 30, 30, 20, 20, 20]   # gates 0,1: "cannot be set"
RETAIN = bytes([0x03, 0x05])                              # the two retain bytes of the manual's example frame
CMD_NAMES = {0xFF: "enable_config", 0xFE: "end_config", 0x60: "set_max_gate_noone", 0x61: "read_params",
             0x62: "engineering_on", 0x63: "engineering_off", 0x64: "set_sensitivity", 0xA0: "read_version",
             0xA1: "set_baud", 0xA2: "factory_reset", 0xA3: "restart", 0xA4: "bluetooth", 0xA5: "get_mac"}


def encode_basic(state, mov_cm, mov_e, stat_cm, stat_e, det_cm):
    data = bytes([0x02, 0xAA]) + struct.pack("<BHBHBH", state, mov_cm, mov_e, stat_cm, stat_e, det_cm) + b"\x55\x00"
    return RPT_HDR + struct.pack("<H", len(data)) + data + RPT_FTR


def encode_engineering(state, mov_cm, mov_e, stat_cm, stat_e, det_cm, max_mov_gate, max_stat_gate,
                       mov_gates, stat_gates, retain=RETAIN):
    data = bytes([0x01, 0xAA]) + struct.pack("<BHBHBH", state, mov_cm, mov_e, stat_cm, stat_e, det_cm)
    data += bytes([max_mov_gate, max_stat_gate]) + bytes(mov_gates[:9]) + bytes(stat_gates[:9]) + retain + b"\x55\x00"
    return RPT_HDR + struct.pack("<H", len(data)) + data + RPT_FTR


def ack_frame(cmd, payload=b""):
    data = struct.pack("<H", cmd | 0x0100) + payload
    return CMD_HDR + struct.pack("<H", len(data)) + data + CMD_FTR


def command_frame(cmd, value=b""):
    data = struct.pack("<H", cmd) + value
    return CMD_HDR + struct.pack("<H", len(data)) + data + CMD_FTR


class LD2410:
    ACK_DELAY_S = 0.002
    RESTART_S = 0.4

    def __init__(self, scene=None, baud=115200, period_s=0.1):
        self.scene = scene
        self.baud = baud
        self.period = period_s
        self.out = deque()            # (arrival_time, byte, baud)
        self.line_free = 0.0
        self.next_frame_t = 0.0
        self.adv_t = 0.0
        self.boot_until = 0.0
        self.rxbuf = bytearray()
        self.frames = 0
        self.commands = 0
        self.rejected = 0
        self.last_command = None
        self.mac = bytes.fromhex("8F272EB80F65")
        self.pending_baud = None
        self.pending_reset = False
        self.config_mode = False
        self.engineering = False
        self._defaults()

    def _defaults(self):
        self.max_mov_gate = 8
        self.max_stat_gate = 8
        self.noone_s = 5
        self.mov_sens = list(DEFAULT_MOV_SENS)
        self.stat_sens = list(DEFAULT_STAT_SENS)

    # ---- output side ----
    def _enqueue(self, data, t_req):
        bt = 10.0 / self.baud
        t = max(t_req, self.line_free)
        for b in data:
            t += bt
            self.out.append((t, b, self.baud))
        self.line_free = t

    def advance(self, now):
        """Generate periodic reports up to time `now`."""
        if now <= self.adv_t:
            return
        self.adv_t = now
        while self.next_frame_t <= now:
            tf = self.next_frame_t
            self.next_frame_t += self.period
            if self.config_mode or tf < self.boot_until:
                continue                       # no reports while configuring or booting
            self.frames += 1
            v = (self.scene.ld2410_view(tf, self.max_mov_gate, self.max_stat_gate, self.mov_sens,
                                        self.stat_sens, self.frames) if self.scene else
                 {"state": 0, "mov_cm": 0, "mov_e": 0, "stat_cm": 0, "stat_e": 0, "det_cm": 0,
                  "mov_gates": [0] * 9, "stat_gates": [0] * 9})
            args = (v["state"], v["mov_cm"], v["mov_e"], v["stat_cm"], v["stat_e"], v["det_cm"])
            if self.engineering:
                frame = encode_engineering(*args, self.max_mov_gate, self.max_stat_gate,
                                           v["mov_gates"], v["stat_gates"])
            else:
                frame = encode_basic(*args)
            self._enqueue(frame, tf)

    def take_output(self, now):
        out = []
        while self.out and self.out[0][0] <= now:
            out.append(self.out.popleft())
        return out

    # ---- command side ----
    def rx_byte(self, b, t, from_baud):
        if abs(from_baud - self.baud) > 0.04 * self.baud:
            return                             # wrong baud: the sensor only sees garbage
        if t < self.boot_until:
            return
        self.rxbuf.append(b)
        self._parse(t)

    def _parse(self, t):
        buf = self.rxbuf
        while True:
            i = buf.find(CMD_HDR)
            if i < 0:
                del buf[:max(0, len(buf) - 3)]
                return
            del buf[:i]
            if len(buf) < 6:
                return
            n = buf[4] | (buf[5] << 8)
            if n < 2 or n > 64:
                del buf[:1]
                continue
            if len(buf) < 6 + n + 4:
                return
            if bytes(buf[6 + n:10 + n]) != CMD_FTR:
                del buf[:1]
                continue
            data = bytes(buf[6:6 + n])
            del buf[:10 + n]
            self._handle(struct.unpack("<H", data[:2])[0], data[2:], t)

    def _reply(self, cmd, payload, t):
        self._enqueue(ack_frame(cmd, payload), t + self.ACK_DELAY_S)

    def _handle(self, cmd, val, t):
        name = CMD_NAMES.get(cmd, "unknown")
        self.last_command = "0x%04X %s %s" % (cmd, name, val.hex())
        self.commands += 1
        ok, bad = b"\x00\x00", b"\x01\x00"
        if cmd == 0xFF:
            self.config_mode = True
            self._reply(cmd, ok + struct.pack("<HH", 1, 0x40), t)
            return
        if not self.config_mode:
            self.rejected += 1                 # "any other command ... must be executed after enable config"
            return
        if cmd == 0xFE:
            self.config_mode = False
            self._reply(cmd, ok, t)
        elif cmd == 0x60:
            st = bad
            if len(val) == 18:
                words = {struct.unpack("<H", val[o:o + 2])[0]: struct.unpack("<I", val[o + 2:o + 6])[0]
                         for o in (0, 6, 12)}
                mm, ms, nd = words.get(0), words.get(1), words.get(2)
                if mm is not None and ms is not None and nd is not None and 2 <= mm <= 8 and 2 <= ms <= 8 and nd <= 65535:
                    self.max_mov_gate, self.max_stat_gate, self.noone_s = mm, ms, nd
                    st = ok
            self._reply(cmd, st, t)
        elif cmd == 0x61:
            p = ok + bytes([0xAA, 8, self.max_mov_gate, self.max_stat_gate]) + bytes(self.mov_sens)
            p += bytes(self.stat_sens) + struct.pack("<H", self.noone_s)
            self._reply(cmd, p, t)
        elif cmd in (0x62, 0x63):
            self.engineering = cmd == 0x62
            self._reply(cmd, ok, t)
        elif cmd == 0x64:
            st = bad
            if len(val) == 18:
                g = struct.unpack("<I", val[2:6])[0]
                m = struct.unpack("<I", val[8:12])[0]
                s = struct.unpack("<I", val[14:18])[0]
                if (g <= 8 or g == 0xFFFF) and m <= 100 and s <= 100:
                    for i in (range(9) if g == 0xFFFF else [g]):
                        self.mov_sens[i] = m
                        if i >= 2:
                            self.stat_sens[i] = s
                    st = ok
            self._reply(cmd, st, t)
        elif cmd == 0xA0:
            self._reply(cmd, ok + bytes([0x00, 0x00, 0x02, 0x01, 0x16, 0x24, 0x06, 0x22]), t)
        elif cmd == 0xA1:
            idx = struct.unpack("<H", val[:2])[0] if len(val) == 2 else 0
            if idx in BAUD_TABLE:
                self.pending_baud = BAUD_TABLE[idx]
                self._reply(cmd, ok, t)
            else:
                self._reply(cmd, bad, t)
        elif cmd == 0xA2:
            self.pending_reset = True
            self._reply(cmd, ok, t)
        elif cmd == 0xA3:
            self._reply(cmd, ok, t)
            self._restart(self.line_free)
        elif cmd == 0xA4:
            self._reply(cmd, ok, t)
        elif cmd == 0xA5:
            self._reply(cmd, ok + self.mac, t)
        else:
            self._reply(cmd, bad, t)

    def _restart(self, t):
        self.config_mode = False
        self.engineering = False               # engineering mode is lost at power cycle
        self.rxbuf.clear()
        if self.pending_reset:
            self._defaults()
            self.baud = 256000
            self.pending_reset = False
        if self.pending_baud:
            self.baud = self.pending_baud
            self.pending_baud = None
        self.boot_until = t + self.RESTART_S

    def state(self):
        return {"baud": self.baud, "config_mode": self.config_mode, "engineering": self.engineering,
                "frames": self.frames, "commands": self.commands, "rejected": self.rejected,
                "last_command": self.last_command, "max_mov_gate": self.max_mov_gate,
                "max_stat_gate": self.max_stat_gate, "noone_s": self.noone_s}
