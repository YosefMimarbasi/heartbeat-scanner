"""I2C bus (device registry) and the UART tunnel framing the firmware uses to reach it.

Request  (firmware -> server): A5 | op | addr7 | wlen(u16 LE) | rlen(u16 LE) | wdata[wlen]
    op 1 = write, 2 = write then read (repeated start), 3 = read, 4 = probe (address only)
Response (server -> firmware): 5A | status (0 = ACK, 1 = NACK / no device) | exactly rlen bytes (zeros on NACK)
Stray bytes between requests are skipped by scanning for the next 0xA5.
"""
import struct

OP_WRITE, OP_WRITE_READ, OP_READ, OP_PROBE = 1, 2, 3, 4
REQ_MAGIC, RSP_MAGIC = 0xA5, 0x5A
HDR_LEN = 7
MAX_XFER = 4096


class I2CBus:
    def __init__(self, log=None):
        self.devs = {}
        self.log = log
        self.transactions = 0
        self.nacks = 0

    def attach(self, dev):
        for a in dev.addresses():
            self.devs[a] = dev

    def detach(self, dev):
        for a in [a for a, d in self.devs.items() if d is dev]:
            del self.devs[a]

    def transact(self, op, addr, wdata=b"", rlen=0):
        """Returns (status, rdata); status 0 = ACK."""
        self.transactions += 1
        dev = self.devs.get(addr)
        ok, rd = False, None
        if dev is not None:
            if op == OP_PROBE:
                ok = dev.i2c_write(addr, b"")
            elif op == OP_WRITE:
                ok = dev.i2c_write(addr, wdata)
            elif op == OP_READ:
                rd = dev.i2c_read(addr, rlen)
                ok = rd is not None
            elif op == OP_WRITE_READ:
                ok = dev.i2c_write(addr, wdata)
                if ok:
                    rd = dev.i2c_read(addr, rlen)
                    ok = rd is not None
        if not ok:
            self.nacks += 1
            rd = bytes(rlen)
        if self.log:
            self.log("i2c %-5s 0x%02X w=%s r=%d -> %s%s" % (
                {1: "W", 2: "WR", 3: "R", 4: "PROBE"}.get(op, "?%d" % op), addr, wdata[:16].hex(), rlen,
                "ACK" if ok else "NACK", (" " + rd[:16].hex()) if ok and rlen else ""))
        return (0 if ok else 1), bytes(rd if rd is not None else bytes(rlen))[:rlen].ljust(rlen, b"\0")


class TunnelParser:
    def __init__(self, bus):
        self.bus = bus
        self.buf = bytearray()
        self.requests = 0
        self.skipped = 0                        # stray bytes discarded while resyncing

    def feed(self, data):
        """Consume bytes, return the concatenated responses for every complete request."""
        self.buf += data
        out = bytearray()
        buf = self.buf
        while True:
            i = buf.find(REQ_MAGIC)
            if i < 0:
                self.skipped += len(buf)
                buf.clear()
                break
            if i:
                self.skipped += i
                del buf[:i]
            if len(buf) < HDR_LEN:
                break
            op, addr, wlen, rlen = struct.unpack("<BBHH", bytes(buf[1:HDR_LEN]))
            if op not in (1, 2, 3, 4) or addr > 0x7F or wlen > MAX_XFER or rlen > MAX_XFER:
                self.skipped += 1
                del buf[:1]
                continue
            if len(buf) < HDR_LEN + wlen:
                break
            wdata = bytes(buf[HDR_LEN:HDR_LEN + wlen])
            del buf[:HDR_LEN + wlen]
            status, rd = self.bus.transact(op, addr, wdata, rlen)
            self.requests += 1
            out += bytes([RSP_MAGIC, status]) + rd
        return bytes(out)
