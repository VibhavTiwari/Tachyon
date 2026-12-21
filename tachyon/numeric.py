"""Native numeric conversions and arithmetic for scalar and tensor code.

A value always occupies one machine word. Floats use finite binary64 bits,
rounded to the element type at each operation or explicit conversion. This
keeps all dtypes compatible with the function and collection calling convention.
All operations except printing preserve x1..x15 for use inside tight kernels.
"""

import math
import struct


DTYPE = {
    "Int": 0, "Int8": 1, "Int16": 2, "Int32": 3,
    "UInt8": 4, "UInt16": 5, "UInt32": 6,
    "Float64": 7, "Float32": 8, "Float16": 9, "BFloat16": 10, "Float8": 11,
}
# Binary exponent bits, explicit fraction bits. Float8 is E5M2.
_NARROW = {
    "Float32": (8, 23), "Float16": (5, 10), "BFloat16": (8, 7), "Float8": (5, 2),
}
_FIRST_FLOAT = DTYPE["Float64"]
_ZR = 31


def _bits(value):
    return struct.unpack("<Q", struct.pack("<d", value))[0]


def float_bits(text):
    """Parse one source literal. No Python operations run in the binary."""
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("This decimal is too large. Use a smaller finite value.")
    return _bits(value)


def emit_numeric(a):
    _conversions(a)
    _arithmetic(a)
    _comparisons(a)
    _printing(a)



def _compare(a, reg, constant):
    a.mov_imm(17, constant)
    a.cmp(reg, 17)


def _double(a, dd, value):
    a.mov_imm(17, _bits(value))
    a.fmov_dx(dd, 17)


def _conversions(a):
    # x0 value, x1 source type, x2 target type. Conversion to integral types
    # discards any fractional part, then checks the target's range.
    a.label("rt_num_cast")
    _compare(a, 1, _FIRST_FLOAT)
    a.b_cond("ge", ".num.from_float")
    _compare(a, 2, _FIRST_FLOAT)
    a.b_cond("lt", ".num.check")
    a.scvtf(0, 0)
    a.fmov_xd(0, 0)
    a.b(".num.check")

    a.label(".num.from_float")
    _compare(a, 2, _FIRST_FLOAT)
    a.b_cond("ge", ".num.check")
    # FCVTZS saturates out-of-range values. Check the bounds before the
    # instruction, using the first double above INT64_MAX as upper limit.
    a.fmov_dx(0, 0)
    _double(a, 1, 1 << 63)
    a.fcmp(0, 1)
    a.b_cond("ge", "err_numeric")
    a.fneg(1, 1)
    a.fcmp(0, 1)
    a.b_cond("lt", "err_numeric")
    a.fcvtzs(0, 0)

    a.label(".num.check")
    a.mov(16, 2)
    a.label(".num.check_type")
    a.cmp(16, _ZR)
    a.b_cond("eq", ".num.done")
    for name, code in DTYPE.items():
        if code:
            _compare(a, 16, code)
            a.b_cond("eq", ".num.to_" + name)
    a.b("err_numeric")
    a.label(".num.done")
    a.ret()

    for width in (8, 16, 32):
        # A signed value fits if all the extra bits repeat the top kept bit.
        a.label(".num.to_Int" + str(width))
        a.asr(16, 0, width - 1)
        a.asr(17, 0, 63)
        a.cmp(16, 17)
        a.b_cond("ne", "err_numeric")
        a.ret()
        a.label(".num.to_UInt" + str(width))
        # Treat negative values as large unsigned numbers.
        _compare(a, 0, 1 << width)
        a.b_cond("hs", "err_numeric")
        a.ret()

    a.label(".num.to_Float64")
    a.fmov_dx(0, 0)
    a.fabs(1, 0)
    a.fmov_xd(16, 1)
    _compare(a, 16, _bits(math.inf))
    a.b_cond("hs", "err_numeric")
    a.ret()
    for name, (exponent, fraction) in _NARROW.items():
        _round_float(a, name, exponent, fraction)


def _round_float(a, name, exponent, fraction):
    """Round from binary64 directly, without a binary32 intermediary.

    No optional device-specific instructions are needed. Rounding by adding
    the half-ULP minus one plus the low kept bit also handles significand
    carry into the exponent. Subnormals share one fixed spacing per format.
    """
    bias = (1 << (exponent - 1)) - 1
    prefix = ".num.to_" + name
    a.label(prefix)
    a.fmov_dx(0, 0)
    a.fabs(1, 0)
    a.fmov_xd(16, 1)
    # First magnitude that would round to infinity, including a midpoint tie.
    _compare(a, 16, _bits((2 - 2 ** (-fraction - 1)) * 2 ** bias))
    a.b_cond("hs", "err_numeric")
    _compare(a, 16, _bits(2 ** (1 - bias)))
    a.b_cond("lo", prefix + ".subnormal")
    shift = 52 - fraction
    a.asr(16, 0, shift)
    a.asr(17, 16, 1)
    a.sub(16, 16, 17)
    a.sub(16, 16, 17)  # x16 = low kept bit
    a.mov_imm(17, (1 << (shift - 1)) - 1)
    a.add(0, 0, 16)
    a.add(0, 0, 17)
    a.asr(16, 0, shift)
    a.mov_imm(17, 1 << shift)
    a.mul(0, 16, 17)
    a.ret()

    a.label(prefix + ".subnormal")
    # Shift to a double binade with the target subnormal spacing. The
    # addition rounds to even, the subtraction is exact. Preserve -0.0.
    _double(a, 2, 2 ** (1 - bias + shift))
    a.fadd(1, 1, 2)
    a.fsub(1, 1, 2)
    a.cmp(0, _ZR)
    a.b_cond("ge", prefix + ".positive")
    a.fneg(1, 1)
    a.label(prefix + ".positive")
    a.fmov_xd(0, 1)
    a.ret()


def _arithmetic(a):
    # Unary minus uses x1 as the type selector. Other operations use x2.
    a.label("rt_num_neg")
    _compare(a, 1, _FIRST_FLOAT)
    a.b_cond("ge", ".num.neg_float")
    a.subs(0, _ZR, 0)
    a.b_cond("vs", "err_overflow")
    a.mov(16, 1)
    a.b(".num.check_type")
    a.label(".num.neg_float")
    a.fmov_dx(0, 0)
    a.fneg(0, 0)
    a.fmov_xd(0, 0)
    a.ret()

    for op in ("add", "sub", "mul", "div", "mod"):
        a.label("rt_num_" + op)
        _compare(a, 2, _FIRST_FLOAT)
        floating = ".num.float_" + op
        a.b_cond("ge", "err_numeric" if op == "mod" else floating)
        if op in ("add", "sub"):
            (a.adds if op == "add" else a.subs)(0, 0, 1)
            a.b_cond("vs", "err_overflow")
        elif op == "mul":
            a.smulh(16, 0, 1)
            a.mul(0, 0, 1)
            a.asr(17, 0, 63)
            a.cmp(16, 17)
            a.b_cond("ne", "err_overflow")
        else:
            a.cmp(1, _ZR)
            a.b_cond("eq", "err_divzero")
            if op == "div":
                _compare(a, 0, -(1 << 63))
                a.b_cond("ne", ".num.divide")
                _compare(a, 1, -1)
                a.b_cond("eq", "err_overflow")
                a.label(".num.divide")
                a.sdiv(0, 0, 1)
            else:
                a.sdiv(16, 0, 1)
                a.msub(0, 16, 1, 0)
        a.b(".num.check")
        if op != "mod":
            a.label(floating)
            a.fmov_dx(0, 0)
            a.fmov_dx(1, 1)
            if op == "div":
                a.fmov_dx(2, _ZR)
                a.fcmp(1, 2)
                a.b_cond("eq", "err_divzero")
            getattr(a, "f" + op)(0, 0, 1)
            a.fmov_xd(0, 0)
            a.b(".num.check")


def _comparisons(a):
    # Inputs are finite. FCMP correctly treats both signs of zero as equal.
    for op in ("eq", "ne", "gt", "ge", "lt", "le"):
        a.label("rt_num_" + op)
        prefix = ".num.compare_" + op
        _compare(a, 2, _FIRST_FLOAT)
        a.b_cond("ge", prefix + ".float")
        a.cmp(0, 1)
        a.b(prefix + ".test")
        a.label(prefix + ".float")
        a.fmov_dx(0, 0)
        a.fmov_dx(1, 1)
        a.fcmp(0, 1)
        a.label(prefix + ".test")
        a.mov_imm(0, 1)
        a.b_cond(op, ".num.done")
        a.mov_imm(0, 0)
        a.ret()



def _char(a, char):
    a.mov_imm(17, ord(char))
    a.strb(17, 12)
    a.add_imm(12, 12, 1)


def _digit(a, value):
    a.add_imm(17, value, ord("0"))
    a.strb(17, 12)
    a.add_imm(12, 12, 1)


def _printing(a):
    """Format up to 15 significant digits into the runtime's 32-byte buffer.

    x12 advances through the buffer. x1 is the exponent, x2 counts positions
    before the decimal point and x3 records an optional exponent suffix.
    Scientific notation bounds text size even for the smallest subnormal.
    This display routine does not promise shortest round-trip serialization.
    """
    a.label("rt_num_print")
    _compare(a, 1, _FIRST_FLOAT)
    a.b_cond("lt", "rt_print")
    a.label("rt_num_print_float")
    a.mov(12, 27)
    a.fmov_dx(0, 0)
    a.cmp(0, _ZR)
    a.b_cond("ge", ".fmt.positive")
    _char(a, "-")
    a.fabs(0, 0)
    a.label(".fmt.positive")
    a.fmov_xd(0, 0)
    a.cmp(0, _ZR)
    a.b_cond("ne", ".fmt.scale")
    _char(a, "0")
    _char(a, ".")
    _char(a, "0")
    a.b(".fmt.end")

    # Scale into [1e14, 1e15) using at most nine operations. Form decimal
    # constants on the compiler host to avoid underflow at extreme exponents.
    a.label(".fmt.scale")
    a.mov_imm(1, 14)
    for step in (256, 128, 64, 32, 16, 8, 4, 2, 1):
        small, done = f".fmt.small{step}", f".fmt.done{step}"
        _double(a, 1, float(f"1e{14 + step}"))
        a.fcmp(0, 1)
        a.b_cond("lt", small)
        _double(a, 1, float(f"1e{step}"))
        a.fdiv(0, 0, 1)
        a.add_imm(1, 1, step)
        a.b(done)
        a.label(small)
        _double(a, 1, float(f"1e{15 - step}"))
        a.fcmp(0, 1)
        a.b_cond("ge", done)
        _double(a, 1, float(f"1e{step}"))
        a.fmul(0, 0, 1)
        a.sub_imm(1, 1, step)
        a.label(done)
    a.fcvtns(0, 0)
    a.mov_imm(6, 10 ** 14)
    _compare(a, 0, 10 ** 15)
    a.b_cond("lt", ".fmt.rounded")
    a.mov(0, 6)
    a.add_imm(1, 1, 1)

    a.label(".fmt.rounded")
    a.mov_imm(7, 10)
    _compare(a, 1, -4)
    a.b_cond("lt", ".fmt.scientific")
    _compare(a, 1, 15)
    a.b_cond("ge", ".fmt.scientific")
    a.mov_imm(3, 0)
    a.add_imm(2, 1, 1)
    a.cmp(2, _ZR)
    a.b_cond("gt", ".fmt.digit")
    _char(a, "0")
    _char(a, ".")
    a.label(".fmt.pad")
    a.cmp(2, _ZR)
    a.b_cond("eq", ".fmt.digit")
    _char(a, "0")
    a.add_imm(2, 2, 1)
    a.b(".fmt.pad")

    a.label(".fmt.scientific")
    a.mov(3, 1)
    a.mov_imm(2, 1)
    a.label(".fmt.digit")
    a.udiv(4, 0, 6)
    a.msub(0, 4, 6, 0)
    _digit(a, 4)
    a.udiv(6, 6, 7)
    a.sub_imm(2, 2, 1)
    a.cmp(2, _ZR)
    a.b_cond("gt", ".fmt.digit")
    a.b_cond("lt", ".fmt.fraction")
    _char(a, ".")
    a.cmp(0, _ZR)
    a.b_cond("ne", ".fmt.digit")
    _char(a, "0")
    a.label(".fmt.fraction")
    a.cmp(0, _ZR)
    a.b_cond("ne", ".fmt.digit")

    a.cmp(3, _ZR)
    a.b_cond("eq", ".fmt.end")
    _char(a, "e")
    a.b_cond("gt", ".fmt.plus")
    _char(a, "-")
    a.sub(3, _ZR, 3)
    a.b(".fmt.exponent")
    a.label(".fmt.plus")
    _char(a, "+")
    a.label(".fmt.exponent")
    _compare(a, 3, 100)
    a.b_cond("lt", ".fmt.under100")
    a.udiv(4, 3, 17)
    a.msub(3, 4, 17, 3)
    _digit(a, 4)
    a.b(".fmt.tens")
    a.label(".fmt.under100")
    a.cmp(3, 7)
    a.b_cond("lt", ".fmt.units")
    a.label(".fmt.tens")
    a.udiv(4, 3, 7)
    a.msub(3, 4, 7, 3)
    _digit(a, 4)
    a.label(".fmt.units")
    _digit(a, 3)

    a.label(".fmt.end")
    _char(a, "\n")
    a.mov(13, 27)
    a.sub(14, 12, 13)
    a.b("rt_stdout")
