import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from parts import ld2450, ld2410                       # noqa: E402
from parts.bus import I2CBus, TunnelParser             # noqa: E402
from parts.ch422g import CH422G                        # noqa: E402
from parts.gt911 import GT911                          # noqa: E402
from parts.sc16is750 import SC16IS750, baud_from_divisor, divisor_for_baud  # noqa: E402
from parts.scene import Scene                          # noqa: E402


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def hx(s):
    return bytes.fromhex(s.replace(" ", ""))


class TestLD2450(unittest.TestCase):
    def test_manual_example_target(self):
        t = ld2450.Target(-782, 1713, -16, 320)
        self.assertEqual(ld2450.encode_target(t), hx("0E 03 B1 86 10 00 40 01"))

    def test_signed_rule(self):
        self.assertEqual(ld2450.encode_signed(100), 0x8064)       # bit15 set = positive
        self.assertEqual(ld2450.encode_signed(-100), 0x0064)      # bit15 clear = negative
        self.assertEqual(ld2450.decode_signed(0x86B1), 1713)
        self.assertEqual(ld2450.decode_signed(0x030E), -782)

    def test_frame(self):
        f = ld2450.encode_frame([ld2450.Target(-782, 1713, -16, 320)])
        self.assertEqual(f, hx("AA FF 03 00 0E 03 B1 86 10 00 40 01" + "00" * 16 + "55 CC"))
        self.assertEqual(len(f), 30)
        self.assertEqual(ld2450.decode_frame(f), [ld2450.Target(-782, 1713, -16, 320)])

    def test_empty_frame(self):
        self.assertEqual(ld2450.encode_frame([]), hx("AA FF 03 00" + "00" * 24 + "55 CC"))


class TestLD2410(unittest.TestCase):
    def test_basic_example(self):   # manual: normal-mode example
        f = ld2410.encode_basic(2, 0x51, 0, 0, 0x3B, 0)
        self.assertEqual(f, hx("F4 F3 F2 F1 0D 00 02 AA 02 51 00 00 00 00 3B 00 00 55 00 F8 F7 F6 F5"))

    def test_engineering_example(self):
        f = ld2410.encode_engineering(3, 0x1E, 0x3C, 0, 0x39, 0, 8, 8,
                                      [0x3C, 0x22, 5, 3, 3, 4, 3, 6, 5], [0, 0, 0x39, 0x10, 0x13, 6, 6, 8, 4])
        self.assertEqual(f, hx("F4 F3 F2 F1 23 00 01 AA 03 1E 00 3C 00 00 39 00 00 08 08 "
                               "3C 22 05 03 03 04 03 06 05 00 00 39 10 13 06 06 08 04 03 05 55 00 F8 F7 F6 F5"))

    def _talk(self, s, cmd_hex, t=1.0):
        for b in hx(cmd_hex):
            s.rx_byte(b, t, s.baud)
        s.advance(t + 1.0)
        return bytes(b for _, b, _ in s.take_output(t + 1.0) if True)

    def acks(self, s, cmd_hex):
        s.advance(0.0)
        s.config_mode = False
        out = self._talk(s, cmd_hex)
        i = out.find(ld2410.CMD_HDR)
        return out[i:] if i >= 0 else b""

    def test_command_acks(self):
        s = ld2410.LD2410(None)
        self.assertEqual(self.acks(s, "FD FC FB FA 04 00 FF 00 01 00 04 03 02 01"),
                         hx("FD FC FB FA 08 00 FF 01 00 00 01 00 40 00 04 03 02 01"))
        self.assertTrue(s.config_mode)
        self.assertEqual(self._tail(self._talk(s, "FD FC FB FA 02 00 A0 00 04 03 02 01")),
                         hx("FD FC FB FA 0C 00 A0 01 00 00 00 00 02 01 16 24 06 22 04 03 02 01"))
        self.assertEqual(self._tail(self._talk(s, "FD FC FB FA 02 00 62 00 04 03 02 01")),
                         hx("FD FC FB FA 04 00 62 01 00 00 04 03 02 01"))
        self.assertTrue(s.engineering)
        self.assertEqual(self._tail(self._talk(s, "FD FC FB FA 02 00 63 00 04 03 02 01")),
                         hx("FD FC FB FA 04 00 63 01 00 00 04 03 02 01"))
        self.assertFalse(s.engineering)
        self.assertEqual(self._tail(self._talk(s, "FD FC FB FA 04 00 A1 00 05 00 04 03 02 01")),
                         hx("FD FC FB FA 04 00 A1 01 00 00 04 03 02 01"))
        self.assertEqual(s.pending_baud, 115200)
        self.assertEqual(self._tail(self._talk(s, "FD FC FB FA 02 00 FE 00 04 03 02 01")),
                         hx("FD FC FB FA 04 00 FE 01 00 00 04 03 02 01"))
        self.assertFalse(s.config_mode)

    @staticmethod
    def _tail(out):
        i = out.find(ld2410.CMD_HDR)
        return out[i:]

    def test_read_params_matches_manual_layout(self):
        s = ld2410.LD2410(None)
        s.mov_sens = [0x14] * 9
        s.stat_sens = [0x19] * 9
        self.acks(s, "FD FC FB FA 04 00 FF 00 01 00 04 03 02 01")
        out = self._tail(self._talk(s, "FD FC FB FA 02 00 61 00 04 03 02 01"))
        self.assertEqual(out, hx("FD FC FB FA 1C 00 61 01 00 00 AA 08 08 08" + "14" * 9 + "19" * 9 + "05 00 04 03 02 01"))

    def test_command_before_enable_is_ignored(self):
        s = ld2410.LD2410(None)
        out = self._talk(s, "FD FC FB FA 02 00 A0 00 04 03 02 01")
        self.assertNotIn(ld2410.CMD_HDR, out)           # only periodic reports, no ACK
        self.assertEqual(s.rejected, 1)

    def test_wrong_baud_command_ignored(self):
        s = ld2410.LD2410(None, baud=115200)
        for b in hx("FD FC FB FA 04 00 FF 00 01 00 04 03 02 01"):
            s.rx_byte(b, 1.0, 256000)
        self.assertFalse(s.config_mode)

    def test_reports_suspended_in_config_mode(self):
        s = ld2410.LD2410(Scene.load("still"))
        s.advance(0.55)
        n = s.frames
        self.assertGreaterEqual(n, 5)
        self.acks(s, "FD FC FB FA 04 00 FF 00 01 00 04 03 02 01")
        s.advance(5.0)
        self.assertEqual(s.frames, n)


class TestSC16(unittest.TestCase):
    def setUp(self):
        self.clk = FakeClock()
        self.s = ld2410.LD2410(Scene.load("still"), baud=115200)
        self.dev = SC16IS750(self.s, addr=0x4D, clock=self.clk)
        self.clk.t = 0.5

    def wr(self, reg, val):
        self.dev.i2c_write(0x4D, bytes([reg << 3, val]))

    def rd(self, reg, n=1):
        self.dev.i2c_write(0x4D, bytes([reg << 3]))
        return self.dev.i2c_read(0x4D, n)

    def init_like_firmware(self, div=8):
        self.wr(0x0E, 0x08)
        self.wr(0x04, 0x00)
        self.wr(0x03, 0x80)
        self.wr(0x00, div & 255)
        self.wr(0x01, div >> 8)
        self.wr(0x03, 0x03)
        self.wr(0x0F, 0x00)
        self.wr(0x02, 0x07)
        self.wr(0x01, 0x00)

    def test_divisor_math(self):
        self.assertEqual(baud_from_divisor(8), 115200)
        self.assertEqual(divisor_for_baud(115200), 8)
        self.assertEqual(baud_from_divisor(2, mcr7=True), 115200)
        self.assertEqual(divisor_for_baud(256000), 4 if False else round(14745600 / (16 * 256000)))
        self.init_like_firmware(8)
        self.assertEqual(self.dev.divisor, 8)
        self.assertEqual(self.dev.baud, 115200)

    def test_scratchpad_and_reset_values(self):
        self.wr(0x07, 0x5A)
        self.assertEqual(self.rd(0x07), b"\x5A")
        self.wr(0x07, 0xA5)
        self.assertEqual(self.rd(0x07), b"\xA5")
        self.wr(0x0E, 0x08)
        self.assertEqual(self.rd(0x08), b"\x40")      # Table 4: TXLVL resets to 0x40
        self.assertEqual(self.rd(0x03), b"\x1D")      # Table 4: LCR resets to 0x1D
        self.assertEqual(self.rd(0x05)[0] & 0x60, 0x60)

    def test_dlab_registers(self):
        self.init_like_firmware(0x1234)
        self.wr(0x03, 0x80)
        self.assertEqual(self.rd(0x00), b"\x34")
        self.assertEqual(self.rd(0x01), b"\x12")

    def test_mcr7_needs_efr4(self):
        self.wr(0x04, 0x80)
        self.assertEqual(self.rd(0x04), b"\x00")
        self.wr(0x03, 0xBF)
        self.wr(0x02, 0x10)
        self.wr(0x03, 0x03)
        self.wr(0x04, 0x80)
        self.assertEqual(self.rd(0x04), b"\x80")
        self.assertEqual(self.dev.prescaler if hasattr(self.dev, "prescaler") else 4, 4)

    def test_rx_pacing_and_rxlvl_drain(self):
        self.init_like_firmware(8)
        self.clk.t = 1.0
        self.s.advance(1.0)
        self.dev._sync()
        self.dev.rx.clear()
        self.s.out.clear()
        self.s.line_free = 1.0
        frame = ld2410.encode_basic(1, 100, 80, 0, 0, 100)             # 23 bytes
        self.s._enqueue(frame, 1.0)
        bt = 10 / 115200
        self.clk.t = 1.0 + 5.5 * bt
        self.assertEqual(self.rd(0x09), b"\x05")                       # only 5 characters have arrived
        self.clk.t = 1.0 + 100 * bt
        self.assertEqual(self.rd(0x09), bytes([len(frame)]))
        self.assertEqual(self.rd(0x00, len(frame)), frame)             # burst read of RHR pops in order
        self.assertEqual(self.rd(0x09), b"\x00")                       # drained
        self.assertEqual(self.rd(0x05)[0] & 0x01, 0)

    def test_fifo_overrun_at_64(self):
        self.init_like_firmware(8)
        self.clk.t = 2.0
        self.dev._sync()
        self.dev.rx.clear()
        self.s.out.clear()
        self.s.line_free = 2.0
        self.s._enqueue(bytes(range(100)), 2.0)
        self.clk.t = 3.0
        self.assertEqual(self.rd(0x09), b"\x40")
        self.assertEqual(self.rd(0x05)[0] & 0x02, 0x02)               # overrun flagged
        self.assertEqual(self.rd(0x00, 64), bytes(range(64)))

    def test_baud_mismatch_garbles(self):
        self.init_like_firmware(4)                                     # 230400 vs sensor's 115200
        self.clk.t = 2.0
        self.dev._sync()
        self.assertGreater(self.dev.rx_garbled, 0)
        self.assertEqual(self.rd(0x05)[0] & 0x08, 0x08)

    def test_tx_to_sensor_and_ack_back(self):
        self.init_like_firmware(8)
        while self.clk.t < 1.0:                                         # keep draining so the FIFO never overruns
            self.clk.t += 0.01
            n = self.rd(0x09)[0]
            self.rd(0x00, n) if n else None
        self.assertEqual(self.rd(0x08), b"\x40")                       # TXLVL: all 64 free
        cmd = hx("FD FC FB FA 04 00 FF 00 01 00 04 03 02 01")
        self.dev.i2c_write(0x4D, bytes([0x00]) + cmd)
        self.assertLess(self.rd(0x08)[0], 65)
        data = b""
        while self.clk.t < 1.3:                                         # poll like the firmware does
            self.clk.t += 0.01
            n = self.rd(0x09)[0]
            data += self.rd(0x00, n) if n else b""
        self.assertEqual(self.rd(0x08), b"\x40")                       # TX FIFO drained at baud
        self.assertTrue(self.s.config_mode)
        ack = hx("FD FC FB FA 08 00 FF 01 00 00 01 00 40 00 04 03 02 01")
        self.assertIn(ack, data)


class TestGT911(unittest.TestCase):
    def setUp(self):
        self.clk = FakeClock()
        self.g = GT911(clock=self.clk)

    def rd(self, addr, n):
        self.g.i2c_write(0x5D, struct.pack(">H", addr))
        return self.g.i2c_read(0x5D, n)

    def test_product_id_and_resolution(self):
        self.assertEqual(self.rd(0x8140, 4), b"911\x00")
        self.assertEqual(self.rd(0x8048, 4), struct.pack("<HH", 800, 480))

    def test_config_checksum(self):
        cfg = self.rd(0x8047, 0x80FF - 0x8047 + 1)
        self.assertEqual(sum(cfg) & 0xFF, 0)

    def test_touch_status_clear(self):
        self.assertEqual(self.rd(0x814E, 1), b"\x00")
        self.g.inject_touch(400, 240)
        self.assertEqual(self.rd(0x814E, 1), b"\x81")
        self.assertEqual(self.rd(0x814F, 8), bytes([0, 0x90, 0x01, 0xF0, 0x00, 0x20, 0x00, 0x00]))
        self.g.i2c_write(0x5D, struct.pack(">H", 0x814E) + b"\x00")   # host clears the status
        self.assertEqual(self.rd(0x814E, 1), b"\x00")
        self.clk.t += 0.05                                            # still held: next sample arrives
        self.assertEqual(self.rd(0x814E, 1), b"\x81")
        self.g.i2c_write(0x5D, struct.pack(">H", 0x814E) + b"\x00")
        self.g.release()
        self.assertEqual(self.rd(0x814E, 1), b"\x80")                 # release reported with count 0
        self.g.i2c_write(0x5D, struct.pack(">H", 0x814E) + b"\x00")
        self.clk.t += 1.0
        self.assertEqual(self.rd(0x814E, 1), b"\x00")

    def test_combined_read_through_bus_style(self):
        self.g.inject_touch(10, 20)
        self.g.i2c_write(0x5D, struct.pack(">H", 0x814E))
        self.assertEqual(self.g.i2c_read(0x5D, 1), b"\x81")


class TestCH422G(unittest.TestCase):
    def test_outputs(self):
        c = CH422G()
        self.assertTrue(c.i2c_write(0x24, b"\x01"))
        self.assertTrue(c.i2c_write(0x38, b"\x0E"))
        self.assertEqual(c.io_out, 0x0E)
        self.assertTrue(c.state()["io_oe"])
        self.assertEqual(c.i2c_read(0x26, 1), b"\x0E")
        p = c.state()["pins"]
        self.assertTrue(p["TP_RST"] and p["LCD_BL"] and p["LCD_RST"] and not p["SD_CS"])

    def test_inputs_when_oe_clear(self):
        c = CH422G()
        c.i2c_write(0x38, b"\x00")
        self.assertEqual(c.i2c_read(0x26, 1), b"\xFF")

    def test_command_addresses_are_directional(self):
        c = CH422G()
        self.assertFalse(c.i2c_write(0x26, b""))
        self.assertIsNone(c.i2c_read(0x24, 1))
        self.assertEqual(sorted(c.addresses()), [0x23, 0x24, 0x26, 0x38, 0x39, 0x3A, 0x3B])


class TestTunnel(unittest.TestCase):
    def setUp(self):
        self.bus = I2CBus()
        self.ch = CH422G()
        self.bus.attach(self.ch)
        self.bus.attach(GT911(clock=FakeClock()))
        self.tp = TunnelParser(self.bus)

    @staticmethod
    def req(op, addr, w=b"", r=0):
        return bytes([0xA5, op, addr]) + struct.pack("<HH", len(w), r) + w

    def test_write_and_read(self):
        self.assertEqual(self.tp.feed(self.req(1, 0x24, b"\x01")), b"\x5A\x00")
        self.assertEqual(self.tp.feed(self.req(1, 0x38, b"\x0A")), b"\x5A\x00")
        self.assertEqual(self.tp.feed(self.req(3, 0x26, b"", 1)), b"\x5A\x00\x0A")
        self.assertEqual(self.ch.io_out, 0x0A)

    def test_write_then_read(self):
        r = self.tp.feed(self.req(2, 0x5D, bytes([0x81, 0x40]), 4))
        self.assertEqual(r, b"\x5A\x00" + b"911\x00")

    def test_probe_and_nack(self):
        self.assertEqual(self.tp.feed(self.req(4, 0x5D)), b"\x5A\x00")
        self.assertEqual(self.tp.feed(self.req(4, 0x4D)), b"\x5A\x01")
        self.assertEqual(self.tp.feed(self.req(3, 0x4D, b"", 3)), b"\x5A\x01\x00\x00\x00")

    def test_resync_and_split_delivery(self):
        data = b"\x01\x02\x03" + self.req(1, 0x24, b"\x01") + b"\xFF\xFF" + self.req(4, 0x5D)
        out = b""
        for i in range(0, len(data), 3):                               # dribble in 3-byte pieces
            out += self.tp.feed(data[i:i + 3])
        self.assertEqual(out, b"\x5A\x00\x5A\x00")
        self.assertEqual(self.tp.skipped, 5)

    def test_bad_header_skips_one_byte(self):
        out = self.tp.feed(b"\xA5\x09\x24\x00\x00\x00\x00" + self.req(4, 0x24))
        self.assertEqual(out, b"\x5A\x00")


class TestScene(unittest.TestCase):
    def test_deterministic_and_bounded(self):
        a, b = Scene.load("walkers"), Scene.load("walkers")
        for t in (0.0, 3.3, 11.9, 25.0):
            self.assertEqual(a.ld2450_targets(t), b.ld2450_targets(t))
            self.assertLessEqual(len(a.ld2450_targets(t)), 3)
        self.assertEqual(len(Scene.load("empty").ld2450_targets(1.0)), 0)

    def test_ld2410_consistent_with_ld2450(self):
        sc = Scene.load("still")
        v = sc.ld2410_view(1.0)
        tg = sc.ld2450_targets(1.0)[0]
        self.assertEqual(v["state"], 2)
        self.assertAlmostEqual(v["stat_cm"], ((tg.x_mm ** 2 + tg.y_mm ** 2) ** 0.5) / 10, delta=1.5)
        self.assertGreater(v["stat_e"], 40)

    def test_moving_person_is_moving(self):
        v = Scene.load("single").ld2410_view(2.0)
        self.assertEqual(v["state"] & 1, 1)


class TestDatasheetExamples(unittest.TestCase):
    """Worked examples / tables taken from the vendor documents (see parts/*.py headers for sections)."""

    def test_ld2450_manual_conversion(self):                      # LD2450 manual sec. 6, worked example
        raw = hx("AA FF 03 00 0E 03 B1 86 10 00 40 01" + "00" * 16 + "55 CC")
        t = ld2450.decode_frame(raw)[0]
        self.assertEqual(t.x_mm, 0 - 782)
        self.assertEqual(t.y_mm, 0xB1 + 0x86 * 256 - 2 ** 15)     # 34481 - 2^15 = 1713
        self.assertEqual(t.speed_cm_s, 0 - 16)
        self.assertEqual(t.res_mm, 0x40 + 0x01 * 256)             # = 320; the manual text says 360 (typo, bytes win)

    def test_sc16_address_table_32(self):                         # 8-bit 0x90..0xAE even values = 7-bit 0x48..0x57
        self.assertEqual([a >> 1 for a in range(0x90, 0xB0, 2)], list(range(0x48, 0x58)))
        self.assertEqual(0x9A >> 1, 0x4D)                         # A1 = A0 = VSS

    def test_sc16_table4_reset_state(self):
        clk = FakeClock()
        d = SC16IS750(None, clock=clk, nack_reset=False)
        d.i2c_write(0x4D, bytes([0x03 << 3, 0x80, ]))
        d.i2c_write(0x4D, bytes([0x00, 0x08]))
        d.i2c_write(0x4D, bytes([0x01 << 3, 0x00]))
        d.i2c_write(0x4D, bytes([0x03 << 3, 0x03]))
        d.i2c_write(0x4D, bytes([0x07 << 3, 0x77]))
        d.i2c_write(0x4D, bytes([0x0E << 3, 0x08]))               # software reset
        rd = lambda r: (d.i2c_write(0x4D, bytes([r << 3])), d.i2c_read(0x4D, 1))[1][0]
        self.assertEqual(rd(3), 0x1D)                             # LCR
        self.assertEqual(rd(5), 0x60)                             # LSR bits 5 and 6 set
        self.assertEqual(rd(2), 0x01)                             # IIR bit 0 set, rest clear
        self.assertEqual(rd(8), 0x40)                             # TXLVL
        self.assertEqual(rd(9), 0x00)                             # RXLVL
        self.assertEqual(rd(7), 0x77)                             # SPR not reset
        self.assertEqual(d.divisor, 8)                            # DLL/DLH not reset

    def test_sc16_ioctrl_sreset_is_nacked(self):                  # Table 10 note [8]
        d = SC16IS750(None, clock=FakeClock())
        self.assertFalse(d.i2c_write(0x4D, bytes([0x0E << 3, 0x08])))
        self.assertEqual(d.resets, 2)                             # construction + the requested reset
        lenient = SC16IS750(None, clock=FakeClock(), nack_reset=False)
        self.assertTrue(lenient.i2c_write(0x4D, bytes([0x0E << 3, 0x08])))

    def test_sc16_dll_not_reachable_at_lcr_bf(self):              # Table 10 notes [10], [11]
        d = SC16IS750(None, clock=FakeClock())
        d.i2c_write(0x4D, bytes([0x03 << 3, 0x80, ]))
        d.i2c_write(0x4D, bytes([0x00, 0x05]))
        d.i2c_write(0x4D, bytes([0x03 << 3, 0xBF]))
        d.i2c_write(0x4D, bytes([0x00, 0x99]))
        d.i2c_write(0x4D, bytes([0x03 << 3, 0x80]))
        self.assertEqual(d.dll, 0x05)

    def test_sc16_per_character_framing_error(self):              # LSR[3] = top character, LSR[7] = any in FIFO
        clk = FakeClock()
        sensor = ld2410.LD2410(None, baud=115200)
        sensor.next_frame_t = 1e9                                 # no periodic reports, only the two test bytes
        d = SC16IS750(sensor, clock=clk, nack_reset=False)
        for reg, v in ((0x03, 0x80), (0x00, 4), (0x01, 0), (0x03, 0x03), (0x02, 0x07)):   # 230400 vs 115200
            d.i2c_write(0x4D, bytes([reg << 3, v]))
        sensor._enqueue(b"AB", 0.0)
        clk.t = 1.0
        d.i2c_write(0x4D, bytes([0x05 << 3]))
        lsr = d.i2c_read(0x4D, 1)[0]
        self.assertEqual(lsr & 0x89, 0x89)
        d.i2c_write(0x4D, bytes([0x00]))
        d.i2c_read(0x4D, 2)
        d.i2c_write(0x4D, bytes([0x05 << 3]))
        self.assertEqual(d.i2c_read(0x4D, 1)[0] & 0x89, 0x00)

    def test_gt911_address_rule(self):                            # guide sec. 4.2: INT low -> 0xBA/0xBB = 7-bit 0x5D
        self.assertEqual(0xBA >> 1, 0x5D)
        self.assertEqual(0x28 >> 1, 0x14)
        self.assertEqual(GT911().addr, 0x5D)

    def test_gt911_point_layout_and_refresh_rate(self):           # guide 3.3: trackid,x lo/hi,y lo/hi,size lo/hi,reserved
        clk = FakeClock()
        g = GT911(clock=clk)
        g.inject_touch(0x123, 0x1AB, track=3)
        g.i2c_write(0x5D, struct.pack(">H", 0x814F))
        self.assertEqual(g.i2c_read(0x5D, 8)[:5], bytes([3, 0x23, 0x01, 0xAB, 0x01]))
        g.i2c_write(0x5D, struct.pack(">H", 0x8056))
        self.assertEqual(g.i2c_read(0x5D, 1), b"\x05")           # Refresh_Rate: period = 5 + N ms
        g.i2c_write(0x5D, struct.pack(">H", 0x814E) + b"\x00")
        clk.t = 0.009
        g.i2c_write(0x5D, struct.pack(">H", 0x814E))
        self.assertEqual(g.i2c_read(0x5D, 1), b"\x00")
        clk.t = 0.0101
        g.i2c_write(0x5D, struct.pack(">H", 0x814E))
        self.assertEqual(g.i2c_read(0x5D, 1), b"\x81")

    def test_gt911_config_update_needs_checksum_and_fresh(self):  # guide sec. 4.4
        g = GT911()
        w = lambda a, b: g.i2c_write(0x5D, struct.pack(">H", a) + bytes(b))
        w(0x8048, [0x00, 0x04, 0x00, 0x03])                       # 1024 x 768
        w(0x8100, [1])                                            # bad checksum: ignored
        g.i2c_write(0x5D, struct.pack(">H", 0x8146))
        self.assertEqual(g.i2c_read(0x5D, 2), struct.pack("<H", 800))
        g.i2c_write(0x5D, struct.pack(">H", 0x8047))
        cfg = g.i2c_read(0x5D, 0xB8)
        w(0x80FF, [(-sum(cfg)) & 0xFF])
        w(0x8100, [1])
        g.i2c_write(0x5D, struct.pack(">H", 0x8146))
        self.assertEqual(g.i2c_read(0x5D, 4), struct.pack("<HH", 1024, 768))

    def test_ch422_command_bytes(self):                           # sec. 6: 0x48, 0x46, 0x70..0x76, 0x4D (8-bit)
        c = CH422G()
        self.assertEqual(sorted(a << 1 for a in c.addresses()),
                         [0x46, 0x48, 0x4C, 0x70, 0x72, 0x74, 0x76])   # 0x4C = 0x4D without the R bit
        c.i2c_write(0x48 >> 1, b"\x11")
        self.assertTrue(c.io_oe)
        self.assertEqual(c.sys & 0x10, 0x10)                      # OD_EN
        c.i2c_write(0x46 >> 1, b"\xFF")
        self.assertEqual(c.oc, 0x0F)                              # OC3..OC0 only


class TestBridgeToggle(unittest.TestCase):
    def test_off_on(self):
        import argparse
        import parts_server
        a = argparse.Namespace(scenario="still", verbose=False, addr_gt911=0x5D, no_ld2410=False, ld2410_baud=115200,
                               ld2410_hz=10.0, addr_sc16=0x4D, sc16_lenient_reset=False)
        p = parts_server.Parts(a)
        self.assertEqual(p.bus.transact(4, 0x4D)[0], 0)
        p.sc16.i2c_write(0x4D, bytes([0x07 << 3, 0x12]))
        self.assertEqual(p.control("bridge off"), "OK")
        self.assertEqual(p.bus.transact(4, 0x4D)[0], 1)
        self.assertFalse(p.state()["sc16_present"])
        p.control("bridge on")
        self.assertEqual(p.bus.transact(4, 0x4D)[0], 0)
        self.assertEqual(p.bus.transact(2, 0x4D, bytes([0x07 << 3]), 1)[1], b"\xFF")   # power-on SPR, not 0x12
        self.assertTrue(p.state()["sc16_present"])


if __name__ == "__main__":
    unittest.main()
