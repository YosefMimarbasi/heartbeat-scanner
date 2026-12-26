"""WCH CH422(G) I/O expander, command-address I2C model (CH422 datasheet v2, section 6).

There is no register pointer: the chip's "I2C address" byte IS the command, followed by one data byte.
  0x48 write  (7-bit 0x24)  system parameter: bit0 IO_OE, bit2 A_SCAN, bit4 OD_EN, bit7 SLEEP
  0x46 write  (7-bit 0x23)  OC3..OC0 output data (low nibble)
  0x70/72/74/76 write (7-bit 0x38..0x3B)  IO7..IO0 output data (and dual-port SRAM slot (cmd>>1)&3)
  0x4D read   (7-bit 0x26)  IO7..IO0 pin state (outputs if IO_OE = 1, else inputs)
Writes to the read address and reads from the write addresses are NACKed (the address byte is not a command).
"""

ADDR_SYS, ADDR_OC, ADDR_IO_WR, ADDR_IO_RD = 0x24, 0x23, (0x38, 0x39, 0x3A, 0x3B), 0x26
# Waveshare ESP32-S3-Touch-LCD-4.3 meaning of the IO pins
PIN_NAMES = {1: "TP_RST", 2: "LCD_BL", 3: "LCD_RST", 4: "SD_CS", 5: "USB_SEL"}


class CH422G:
    def __init__(self):
        self.sys = 0                            # power-on default: all zero (IO = inputs)
        self.oc = 0
        self.io_out = 0
        self.seg = [0] * 4
        self.input_pins = 0xFF                  # undriven pins read high (external pull-ups)
        self.writes = 0
        self.history = []                       # last few (addr, data) writes, for debugging

    def addresses(self):
        return {ADDR_SYS, ADDR_OC, ADDR_IO_RD, *ADDR_IO_WR}

    @property
    def io_oe(self):
        return bool(self.sys & 0x01)

    def i2c_write(self, addr, data):
        if addr == ADDR_IO_RD:
            return False
        if not data:
            return True
        v = data[0]
        self.writes += 1
        self.history = (self.history + [(addr, v)])[-16:]
        if addr == ADDR_SYS:
            self.sys = v
        elif addr == ADDR_OC:
            self.oc = v & 0x0F
        elif addr in ADDR_IO_WR:
            self.io_out = v
            self.seg[addr - 0x38] = v
        return True

    def i2c_read(self, addr, n):
        if addr != ADDR_IO_RD:
            return None
        v = self.io_out if self.io_oe else self.input_pins
        return bytes([v]) * n

    def state(self):
        pins = {name: bool(self.io_out >> bit & 1) for bit, name in PIN_NAMES.items()}
        return {"sys": self.sys, "io_oe": self.io_oe, "io_out": self.io_out, "oc": self.oc,
                "pins": pins, "writes": self.writes}
