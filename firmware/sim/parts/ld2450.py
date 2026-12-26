"""HLK-LD2450 UART report frame encoder / decoder.

Frame (30 bytes, little-endian fields, 256000 baud 8N1):
    AA FF 03 00 | 3 x target(8 bytes) | 55 CC
    target = x(u16) y(u16) speed(u16) resolution(u16)
x, y and speed use sign-magnitude: bit 15 = 1 means POSITIVE, bit 15 = 0 means NEGATIVE,
magnitude in bits 14..0.  x, y in mm, speed in cm/s, resolution in mm.  An unused slot is 8 zero bytes.

Worked example from the vendor manual (target 1 of a frame):
    0E 03 B1 86 10 00 40 01  ->  x = -782 mm, y = 1713 mm, speed = -16 cm/s, resolution = 320 mm
"""
import struct
from dataclasses import dataclass

HEADER = bytes([0xAA, 0xFF, 0x03, 0x00])
FOOTER = bytes([0x55, 0xCC])
MAX_TARGETS = 3
FRAME_LEN = 30
BAUD = 256000


@dataclass
class Target:
    x_mm: int
    y_mm: int
    speed_cm_s: int
    res_mm: int = 360


def encode_signed(v):
    mag = min(abs(int(v)), 0x7FFF)
    return (0x8000 | mag) if v >= 0 else mag


def decode_signed(raw):
    mag = raw & 0x7FFF
    return mag if raw & 0x8000 else -mag


def encode_target(t):
    if t is None:
        return bytes(8)
    return struct.pack("<HHHH", encode_signed(t.x_mm), encode_signed(t.y_mm),
                       encode_signed(t.speed_cm_s), t.res_mm & 0xFFFF)


def encode_frame(targets):
    targets = list(targets)[:MAX_TARGETS]
    body = b"".join(encode_target(t) for t in targets)
    body += bytes(8 * (MAX_TARGETS - len(targets)))
    return HEADER + body + FOOTER


def decode_frame(frame):
    """Inverse of encode_frame; returns a list of Target for the non-empty slots."""
    if len(frame) != FRAME_LEN or frame[:4] != HEADER or frame[-2:] != FOOTER:
        raise ValueError("not an LD2450 frame")
    out = []
    for i in range(MAX_TARGETS):
        raw = frame[4 + 8 * i: 12 + 8 * i]
        if raw == bytes(8):
            continue
        x, y, s, r = struct.unpack("<HHHH", raw)
        out.append(Target(decode_signed(x), decode_signed(y), decode_signed(s), r))
    return out
