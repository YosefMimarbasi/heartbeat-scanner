"""NXP SC16IS750 I2C-to-UART bridge, register-level slave model (datasheet rev. 7, SC16IS740/750/760).

I2C sub-address byte: bit7 unused, bits6:3 = register, bits2:1 = channel (00 for the 750), bit0 unused,
i.e. byte = reg << 3 | channel << 1.  A write transaction is [sub][data...]; a read transaction is
preceded by a write of [sub] and then returns bytes from that register.  Repeated reads of RHR pop
successive RX FIFO bytes, repeated writes to THR push successive TX FIFO bytes; other registers do not
auto-increment.

Pacing: UART bit rate = xtal / (prescaler * 16 * divisor), prescaler = 4 when MCR[7] = 1 (MCR[7] can only be
set while EFR[4] = 1), else 1.  Each character is 10 bit times.  A bytes stream from the attached LD2410
(see ld2410.py) is delivered into the 64-byte RX FIFO at that rate; TX FIFO bytes drain at the same rate
into the sensor's command parser.  If the bridge baud differs from the sensor's baud by more than 4 %, or
LCR is not 8N1 (LCR[4:0] = 0x03), received characters are garbled and flagged as framing errors (LSR[3]
reflects the character at the top of the RX FIFO, LSR[7] any error in the FIFO).

Datasheet (Rev. 7.1) points modelled, with sections:
  Table 4   reset values: LCR 0x1D, LSR 0x60, TXLVL 0x40, IIR 0x01; DLL, DLH, SPR are NOT reset
  Table 10  note [8]: writing IOControl[3] (SRESET) makes the device NACK on I2C (the reset still happens)
            note [2]: IER[7:4], FCR[5:4], MCR[7:5] only writable when EFR[4] = 1
            note [10]/[11]: DLL/DLH need LCR[7]=1 and LCR != 0xBF; EFR/XON/XOFF need LCR = 0xBF
  Sec 7.8   DLL = DLH = 0 disables the UART; prescaler 4 when MCR[7] = 1
  Table 32/33 addresses 0x90..0xAE (8-bit) = 7-bit 0x48..0x57; sub-address = reg<<3 | ch<<1, ch = 0
"""
import time
from collections import deque

REG_RHR, REG_IER, REG_FCR, REG_LCR, REG_MCR, REG_LSR, REG_MSR, REG_SPR = 0, 1, 2, 3, 4, 5, 6, 7
REG_TXLVL, REG_RXLVL, REG_IODIR, REG_IOSTATE, REG_IOINTENA, REG_IOCONTROL, REG_EFCR = 8, 9, 10, 11, 12, 14, 15
FIFO_SIZE = 64
XTAL_HZ = 14745600
REG_NAMES = {0: "RHR/THR", 1: "IER", 2: "FCR/IIR", 3: "LCR", 4: "MCR", 5: "LSR", 6: "MSR", 7: "SPR",
             8: "TXLVL", 9: "RXLVL", 10: "IODIR", 11: "IOSTATE", 12: "IOINTENA", 14: "IOCONTROL", 15: "EFCR"}


def baud_from_divisor(divisor, xtal=XTAL_HZ, mcr7=False):
    if divisor <= 0:
        return 0.0
    return xtal / ((4 if mcr7 else 1) * 16 * divisor)


def divisor_for_baud(baud, xtal=XTAL_HZ, mcr7=False):
    return round(xtal / ((4 if mcr7 else 1) * 16 * baud))


class SC16IS750:
    def __init__(self, sensor=None, addr=0x4D, xtal=XTAL_HZ, clock=None, nack_reset=True):
        self.nack_reset = nack_reset            # datasheet: SRESET write is NACKed; False = lenient bring-up mode
        self.dll = self.dlh = 0                 # power-on values are not specified; 0 = UART disabled
        self.spr = 0xFF
        self._nack = False
        self.sensor = sensor
        self.addr = addr
        self.xtal = xtal
        self.clock = clock or time.monotonic
        self.resets = 0
        self.rx_in = self.rx_overruns = self.rx_garbled = self.tx_out = 0
        self._lcg = 12345
        self.sub_reg = 0
        self.last_log = []
        self.reset()

    def addresses(self):
        return {self.addr}

    def reset(self):
        self.ier = self.fcr = self.mcr = self.efr = self.tcr = self.tlr = self.efcr = 0
        self.fifo_en = False
        self.lcr = 0x1D
        # DLL, DLH, SPR keep their values across reset (Table 4 note 1)
        self.iodir = self.iostate = self.iointena = self.iocontrol = 0
        self.lsr_err = 0
        self.rx = deque()                      # (byte, error_flag)
        self.tx = deque()                      # (byte, push_time)
        self.tx_line_free = 0.0
        self.resets += 1

    # ---- derived ----
    @property
    def divisor(self):
        return (self.dlh << 8) | self.dll

    @property
    def baud(self):
        return baud_from_divisor(self.divisor, self.xtal, bool(self.mcr & 0x80))

    @property
    def depth(self):                            # RX holding depth; with FIFOs disabled only location 0 is used
        return FIFO_SIZE if self.fifo_en else 1

    # ---- time sync with the attached sensor ----
    def _sync(self):
        now = self.clock()
        baud = self.baud
        if baud and self.sensor:
            bt = 10.0 / baud
            while self.tx:
                b, tp = self.tx[0]
                start = max(tp, self.tx_line_free)
                if start > now:
                    break
                self.tx.popleft()
                self.tx_line_free = start + bt
                self.tx_out += 1
                self.sensor.advance(self.tx_line_free)
                self.sensor.rx_byte(b, self.tx_line_free, baud)
        elif baud and self.tx:
            self.tx.clear()
        if self.sensor:
            self.sensor.advance(now)
            for _t, b, sbaud in self.sensor.take_output(now):
                self._rx_arrive(b, sbaud)

    def _rx_arrive(self, b, sbaud):
        if not self.divisor or (self.efcr & 0x02):
            return
        baud = self.baud
        if abs(baud - sbaud) > 0.04 * sbaud or (self.lcr & 0x1F) != 0x03:
            self._lcg = (self._lcg * 1103515245 + 12345) & 0x7FFFFFFF
            b = (self._lcg >> 16) & 0xFF
            err = True
            self.rx_garbled += 1
        else:
            err = False
        if len(self.rx) >= self.depth:
            self.lsr_err |= 0x02
            self.rx_overruns += 1
            return
        self.rx.append((b, err))
        self.rx_in += 1

    # ---- registers ----
    def _wreg(self, reg, v):
        lcr = self.lcr
        if reg in (0, 1) and lcr & 0x80 and lcr != 0xBF:
            if reg == 0:
                self.dll = v
            else:
                self.dlh = v
            return
        if lcr == 0xBF and reg in (0, 1):
            return
        if lcr == 0xBF and reg in (2, 4, 5, 6, 7):
            if reg == 2:
                self.efr = v
            return                             # XON1/XON2/XOFF1/XOFF2 are accepted and ignored
        if reg == REG_RHR:
            if not (self.efcr & 0x04) and len(self.tx) < FIFO_SIZE:
                self.tx.append((v, self.clock()))
        elif reg == REG_IER:
            self.ier = v if self.efr & 0x10 else v & 0x0F
        elif reg == REG_FCR:
            if not v & 1:
                self.fifo_en = False
                self.rx.clear()
                self.tx.clear()
            else:
                self.fifo_en = True
                if v & 2:
                    self.rx.clear()
                if v & 4:
                    self.tx.clear()
            self.fcr = v & 0xF9
        elif reg == REG_LCR:
            self.lcr = v
        elif reg == REG_MCR:
            self.mcr = v if self.efr & 0x10 else v & 0x1F      # MCR[7:5] need EFR[4]
        elif reg == REG_MSR and self.mcr & 0x04 and self.efr & 0x10:
            self.tcr = v
        elif reg == REG_SPR:
            if self.mcr & 0x04 and self.efr & 0x10:
                self.tlr = v
            else:
                self.spr = v
        elif reg == REG_IODIR:
            self.iodir = v
        elif reg == REG_IOSTATE:
            self.iostate = v
        elif reg == REG_IOINTENA:
            self.iointena = v
        elif reg == REG_IOCONTROL:
            if v & 0x08:
                self.reset()
                self._nack = self.nack_reset
            else:
                self.iocontrol = v
        elif reg == REG_EFCR:
            self.efcr = v

    def _rreg(self, reg):
        lcr = self.lcr
        if reg in (0, 1) and lcr & 0x80 and lcr != 0xBF:
            return self.dll if reg == 0 else self.dlh
        if lcr == 0xBF and reg in (0, 1, 2, 4, 5, 6, 7):
            return self.efr if reg == 2 else 0
        if reg == REG_RHR:
            return self.rx.popleft()[0] if self.rx else 0
        if reg == REG_IER:
            return self.ier
        if reg == REG_FCR:                     # reads return IIR: no interrupt pending
            return 0xC1 if self.fifo_en else 0x01
        if reg == REG_LCR:
            return self.lcr
        if reg == REG_MCR:
            return self.mcr
        if reg == REG_LSR:
            v = self.lsr_err & 0x02
            if self.rx:
                v |= 0x01
                if self.rx[0][1]:
                    v |= 0x08                  # LSR[3:2] describe the character at the top of the FIFO
                if any(e for _, e in self.rx):
                    v |= 0x80
            if not self.tx:
                v |= 0x20
                if self.clock() >= self.tx_line_free:
                    v |= 0x40
            self.lsr_err &= ~0x02
            return v
        if reg == REG_MSR:
            return self.tcr if (self.mcr & 0x04 and self.efr & 0x10) else 0x00
        if reg == REG_SPR:
            return self.tlr if (self.mcr & 0x04 and self.efr & 0x10) else self.spr
        if reg == REG_TXLVL:
            return FIFO_SIZE - len(self.tx)
        if reg == REG_RXLVL:
            return len(self.rx)
        if reg == REG_IODIR:
            return self.iodir
        if reg == REG_IOSTATE:
            return 0xFF if not self.iodir else self.iostate
        if reg == REG_IOINTENA:
            return self.iointena
        if reg == REG_IOCONTROL:
            return self.iocontrol
        if reg == REG_EFCR:
            return self.efcr
        return 0

    # ---- I2C slave interface ----
    def i2c_write(self, addr, data):
        if not data:
            return True
        sub = data[0]
        self.sub_reg = (sub >> 3) & 0x0F
        self.sub_ch = (sub >> 1) & 0x03
        if self.sub_ch == 0:
            self._sync()
            self._nack = False
            for b in data[1:]:
                self._wreg(self.sub_reg, b)
            return not self._nack
        return True

    def i2c_read(self, addr, n):
        if self.sub_ch != 0:
            return bytes(n)
        self._sync()
        return bytes(self._rreg(self.sub_reg) for _ in range(n))

    sub_ch = 0

    def state(self):
        self._sync()
        return {"addr": self.addr, "divisor": self.divisor, "prescaler": 4 if self.mcr & 0x80 else 1,
                "baud": self.baud, "lcr": self.lcr, "fifo_enabled": self.fifo_en, "efr": self.efr,
                "rx_level": len(self.rx), "tx_level": FIFO_SIZE - len(self.tx), "resets": self.resets,
                "rx_bytes": self.rx_in, "rx_overruns": self.rx_overruns, "rx_garbled": self.rx_garbled,
                "tx_bytes": self.tx_out}
