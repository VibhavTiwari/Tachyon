"""Extend the independent A64 test simulator with scalar binary64 instructions."""

import math
import struct


_MASK = (1 << 64) - 1


def _double(bits):
    return struct.unpack("<d", struct.pack("<Q", bits))[0]


def _bits(value):
    return struct.unpack("<Q", struct.pack("<d", value))[0]


def decode_float(w, x, fp, memory, sp):
    """Return updated NZCV for comparisons, True for a write or False if unknown."""
    rd, rn, rm = w & 31, (w >> 5) & 31, (w >> 16) & 31
    pair, triple = w & 0xFFFFFC00, w & 0xFFE0FC00
    if pair == 0x9E670000:  # FMOV Dd, Xn
        fp[rd] = x[rn]
    elif pair == 0x9E660000:  # FMOV Xd, Dn
        x[rd] = fp[rn]
    elif pair == 0x9E620000:  # SCVTF Dd, Xn
        value = x[rn] - (1 << 64) if x[rn] >> 63 else x[rn]
        fp[rd] = _bits(float(value))
    elif pair in (0x9E780000, 0x9E600000):  # FCVTZS/FCVTNS Xd, Dn
        value = _double(fp[rn])
        if math.isnan(value):
            integer = 0
        elif value >= 1 << 63:
            integer = (1 << 63) - 1
        elif value <= -(1 << 63):
            integer = -(1 << 63)
        else:
            integer = int(value) if pair == 0x9E780000 else round(value)
        x[rd] = integer & _MASK
    elif pair == 0x1E614000:  # FNEG
        fp[rd] = fp[rn] ^ (1 << 63)
    elif pair == 0x1E60C000:  # FABS
        fp[rd] = fp[rn] & ((1 << 63) - 1)
    elif triple in (0x1E602800, 0x1E603800, 0x1E600800, 0x1E601800, 0x1E602000):
        a, b = _double(fp[rn]), _double(fp[rm])
        if triple == 0x1E602000:
            if rd:
                return False
            if math.isnan(a) or math.isnan(b):
                return False, False, True, True
            return a < b, a == b, a >= b, False
        if triple == 0x1E602800:
            value = a + b
        elif triple == 0x1E603800:
            value = a - b
        elif triple == 0x1E600800:
            value = a * b
        elif b == 0.0:
            value = math.nan if not a or math.isnan(a) else math.copysign(math.inf, a * b)
        else:
            value = a / b
        fp[rd] = _bits(value)
    else:
        return False
    return True
