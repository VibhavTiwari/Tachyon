"""Exercise runtime procedures directly, independently of the parser."""

import struct
import unittest

from tachyon.arm64 import Assembler
from tachyon.runtime import ARENA_SIZE, emit_runtime
from tests.emulator import run


def program(**options):
    a = Assembler()
    emit_runtime(a, **options)
    a.label("fn_main")
    a.stp_pre(29, 30, 31, -16)
    return a


def finish(a, text=None):
    a.ldp_post(29, 30, 31, 16)
    a.ret()
    if text is not None:
        a.label("text")
        payload = text.encode("utf-8") + b"\n"
        a.literal(struct.pack("<Q", len(payload)) + payload)
    return a.finish()


def allocate(a, size):
    a.mov_imm(0, size)
    a.bl("rt_alloc")


class RuntimeTests(unittest.TestCase):
    def test_main_result_modes(self):
        for mode, value, expected in [
            (True, -(1 << 63), b"-9223372036854775808\n"),
            (False, 23, b""),
            ("bool", 1, b"true\n"),
            ("bool", 0, b"false\n"),
            ("text", "₹450", "₹450\n".encode()),
        ]:
            for arena in (False, True):
                with self.subTest(mode=mode, value=value, arena=arena):
                    a = program(print_result=mode, use_arena=arena)
                    if mode == "text":
                        a.adr(0, "text")
                        code = finish(a, value)
                    else:
                        a.mov_imm(0, value)
                        code = finish(a)
                    self.assertEqual(run(code), (0, expected, b""))

    def test_explicit_print_retries_and_returns(self):
        a = program(print_result=False)
        a.mov_imm(0, -123)
        a.bl("rt_print")
        a.bl("rt_print_bool")  # previous call returned zero
        a.adr(0, "text")
        a.bl("rt_print_text")
        a.bl("rt_print")
        a.mov_imm(0, 1)
        a.bl("rt_print_bool")
        result = run(finish(a, "भारत"), write_limit=1, interrupt_once=True)
        self.assertEqual(result, (0, "-123\nfalse\nभारत\n0\ntrue\n".encode(), b""))

    def test_arena_boundary_and_print_scratch_are_separate(self):
        a = program()
        allocate(a, ARENA_SIZE)
        a.mov_imm(9, 42)
        a.sub_imm(19, 27, 8)
        a.str(9, 19)
        a.mov_imm(0, -(1 << 63))
        a.bl("rt_print")
        a.ldr(0, 19)
        self.assertEqual(run(finish(a)), (0, b"-9223372036854775808\n42\n", b""))

    def test_allocate_rounds_up_and_preserves_live_registers(self):
        a = program()
        live = [*range(1, 16), *range(19, 26), 29]
        for reg in live:
            a.mov_imm(reg, reg)
        allocate(a, 1)
        for reg in live:
            a.mov_imm(16, reg)
            a.cmp(reg, 16)
            a.b_cond("ne", "err_bounds")
        a.mov(19, 0)
        allocate(a, 8)
        a.sub(0, 0, 19)
        self.assertEqual(run(finish(a)), (0, b"8\n", b""))

    def test_rejects_oversize_and_wrapping_allocations(self):
        for sizes in [(ARENA_SIZE, 1), (ARENA_SIZE + 1,), (1, ARENA_SIZE), (-1,), (1 << 63,)]:
            with self.subTest(sizes=sizes):
                a = program()
                for size in sizes:
                    allocate(a, size)
                status, out, err = run(finish(a))
                self.assertEqual((status, out), (1, b""))
                self.assertIn(b"collection storage", err)

    def test_trap_labels_are_writable_after_normal_output(self):
        for label, phrase in [
            ("err_bounds", b"out of bounds"),
            ("err_missing", b"missing"),
            ("err_byte", b"255"),
            ("err_shape", b"dimensions"),
            ("err_step", b"zero"),
            ("err_empty", b"empty"),
        ]:
            with self.subTest(label=label):
                a = program()
                a.mov_imm(0, 7)
                a.bl("rt_print")
                a.b(label)
                code = finish(a)
                status, out, err = run(code, write_limit=2, interrupt_once=True)
                self.assertEqual((status, out), (1, b"7\n"))
                self.assertIn(phrase, err)
                self.assertTrue(err.endswith(b"\n"))
                self.assertEqual((status, out, err), run(code))
