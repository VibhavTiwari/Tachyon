"""Test scalar numeric helpers independently of tensor construction."""

import math
import struct
import unittest

from tachyon.arm64 import Assembler
from tachyon.compiler import compile_source
from tachyon.numeric import DTYPE, emit_numeric, float_bits
from tachyon.runtime import emit_runtime
from tests.emulator import run
from tests.test_programs import APPLE_SILICON, native


def evaluate(label, *operands, output=True, **run_options):
    a = Assembler()
    emit_runtime(a, use_heap=False, print_result=output)
    emit_numeric(a)
    a.label("fn_main")
    for i, value in enumerate(operands):
        a.mov_imm(i, value)
    a.b("rt_num_" + label)
    return run(a.finish(), **run_options)


def bits(value):
    return struct.unpack("<q", struct.pack("<d", value))[0]


def rounded(value, fmt):
    return struct.unpack(fmt, struct.pack(fmt, value))[0]


class NumericTests(unittest.TestCase):
    def check(self, expected, *inputs, **options):
        self.assertEqual(evaluate(*inputs, **options), (0, f"{expected}\n".encode(), b""))

    def error(self, label, *inputs, message=b"numeric type"):
        status, out, err = evaluate(label, *inputs)
        self.assertEqual((status, out), (1, b""))
        self.assertIn(message, err)

    def test_finite_decimal_literals(self):
        for text in ["1.5", "1e-15", "5e-324", "-0.5"]:
            self.assertEqual(float_bits(text), bits(float(text)) % (1 << 64))
        for text in ["-1e6000", "nan", "inf"]:
            with self.assertRaises(ValueError):
                float_bits(text)

    def test_integer_boundaries(self):
        for width in (8, 16, 32):
            for signed in (True, False):
                name = ("Int" if signed else "UInt") + str(width)
                dtype = DTYPE[name]
                lo = -(1 << (width - 1)) if signed else 0
                hi = (1 << (width - int(signed))) - 1
                with self.subTest(name=name):
                    self.check(lo, "cast", lo, 0, dtype)
                    self.check(hi, "cast", hi, 0, dtype)
                    self.error("cast", lo - 1, 0, dtype)
                    self.error("cast", hi + 1, 0, dtype)
                    self.error("add", hi, 1, dtype)
                    self.error("sub", lo, 1, dtype)
                    self.error("mul", hi, 2, dtype)
                    self.error("neg", lo if signed else hi, dtype)
        self.check(-3, "div", -7, 2, DTYPE["Int8"])
        self.check(-1, "mod", -7, 2, DTYPE["Int16"])
        self.error("div", -128, -1, DTYPE["Int8"])

    def test_float64_to_int_truncates_and_checks_range(self):
        f = DTYPE["Float64"]
        for value in [1.75, -2.25, -0.0, -(1 << 63), (1 << 63) - 1024]:
            self.check(int(value), "cast", bits(value), f, 0)
        self.error("cast", bits(1 << 63), f, 0)
        self.error("cast", bits(-1e20), f, 0)
        self.error("cast", bits(128), f, DTYPE["Int8"])
        self.check(bits(-1234.0), "cast", -1234, 0, f)

    def test_half_and_single_against_standard_ieee_packing(self):
        for dtype, fmt, p, emin in [("Float16", "<e", 10, -14), ("Float32", "<f", 23, -126)]:
            values = [0.0, 1/3, 1.0 + 2 ** (-p-1), 1.0 + 3 * 2 ** (-p-1),
                      2 ** (emin-p-1), 3 * 2 ** (emin-p-1), 2 ** emin,
                      2 ** emin - 2 ** (emin-p-1), 1.0 - 2 ** (-p-2), 65504.0]
            for sign in (1, -1):
                for value in values:
                    x = sign * value
                    with self.subTest(dtype=dtype, x=x):
                        self.check(bits(rounded(x, fmt)), "cast", bits(x),
                                   DTYPE["Float64"], DTYPE[dtype])

    def test_custom_precisions_nearest_even_and_overflow(self):
        for name, p, emin, emax in [("Float8", 2, -14, 15), ("BFloat16", 7, -126, 127)]:
            dtype = DTYPE[name]
            ulp = 2 ** -p
            for sign in (1, -1):
                for factor in [1.0, 2 ** emin, 2 ** emax]:
                    for steps in [0, 0.5, 1, 1.5, 2.49]:
                        source = sign * factor * (1 + steps * ulp)
                        result = sign * factor * (1 + round(steps) * ulp)
                        self.check(bits(result), "cast", bits(source), DTYPE["Float64"], dtype)
                for steps in [0.5, 1.5, 2.5, 3.5]:
                    unit = sign * 2 ** (emin - p)
                    self.check(bits(unit * round(steps)), "cast", bits(unit * steps),
                               DTYPE["Float64"], dtype)
                overflow = sign * (2 - ulp / 2) * 2 ** emax
                self.error("cast", bits(overflow), DTYPE["Float64"], dtype)

    def test_arithmetic_rounds_after_each_operation(self):
        self.check(bits(1.0), "add", bits(1.0), bits(0.125), DTYPE["Float8"])
        self.check(bits(1.5), "add", bits(1.25), bits(0.125), DTYPE["Float8"])
        self.check(bits(1.25), "mul", bits(0.5), bits(2.5), DTYPE["Float16"])
        self.check(bits(-1.75), "sub", bits(0.5), bits(2.25), DTYPE["Float32"])
        self.check(bits(0.25), "div", bits(2.0), bits(8.0), DTYPE["Float64"])
        self.check(bits(-1.5), "neg", bits(1.5), DTYPE["BFloat16"])
        self.error("div", bits(2), bits(-0.0), DTYPE["Float64"], message=b"zero")
        self.error("mul", bits(1e308), bits(2.0), DTYPE["Float64"])
        self.error("add", bits(65504.0), bits(16.0), DTYPE["Float16"])

    def test_comparisons(self):
        for label, expected in [("eq", 0), ("ne", 1), ("gt", 0), ("ge", 0), ("lt", 1), ("le", 1)]:
            self.check(expected, label, bits(-2.5), bits(0.5), DTYPE["Float64"])
            self.check(expected, label, -2, 1, DTYPE["Int8"])
        self.check(1, "eq", bits(-0.0), bits(0.0), DTYPE["Float32"])

    def test_output_decimal_and_scientific_notation(self):
        for x, text in [
            (0., "0.0"), (-0., "-0.0"), (2., "2.0"), (-15.625, "-15.625"),
            (0.0001, "0.0001"), (1e-5, "1.0e-5"), (1e15, "1.0e+15"),
            (1e-102, "1.0e-102"), (1e306, "1.0e+306"), (math.pi, "3.14159265358979"),
            (5e-324, "4.94065645841247e-324"),
        ]:
            self.check(text, "print", bits(x), DTYPE["Float64"], output=False,
                       write_limit=2, interrupt_once=True)
        self.check(-42, "print", -42, DTYPE["Int8"], output=False)

    def test_compile_scalar_program(self):
        source = """
            fn average(a: Float32, b: Float32) -> Float32 {
                (a + b) / Float32(2)
            }
            fn main() {
                print(average(1.25, 2.5))
                print(Float16(-2.75))
                print(Float8(1.125))
                print(BFloat16(1.5))
                print(Int8(-12.75))
                print(UInt32(4294967295))
                print(0.0 == -0.0)
                1.5 + 2.25
            }
        """
        expected = (0, b"1.875\n-2.75\n1.0\n1.5\n-12\n4294967295\ntrue\n3.75\n", b"")
        for release in (False, True):
            with self.subTest(release=release):
                program = compile_source(source, release=release)
                self.assertEqual(run(program.code), expected)
                if APPLE_SILICON:
                    self.assertEqual(native(program.binary), expected)

    def test_private_kernel_abi(self):
        a = Assembler()
        emit_runtime(a, use_heap=False)
        emit_numeric(a)
        a.label("fn_main")
        a.stp_pre(29, 30, 31, -16)
        inputs = [bits(1.25), bits(2), DTYPE["Float16"]] + list(range(103, 116))
        for i, word in enumerate(inputs):
            a.mov_imm(i, word)
        a.bl("rt_num_mul")
        for i, word in enumerate(inputs[1:], 1):
            a.mov_imm(16, word)
            a.cmp(i, 16)
            a.b_cond("ne", "err_numeric")
        a.ldp_post(29, 30, 31, 16)
        a.ret()
        self.assertEqual(run(a.finish()), (0, f"{bits(2.5)}\n".encode(), b""))
