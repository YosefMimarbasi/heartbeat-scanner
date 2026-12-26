"""Python models of the radar sensor's hardware parts, written from the vendor datasheets.

Every I2C part implements:
    i2c_write(addr7, data: bytes) -> bool        True = ACK, False = NACK
    i2c_read(addr7, n: int) -> bytes | None      None = NACK (device does not answer a read at that address)
and exposes addresses() (the set of 7-bit addresses it answers) and state() (a JSON-able dict).
"""
