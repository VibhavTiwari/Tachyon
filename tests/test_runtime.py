"""Exercise runtime procedures directly, independently of the parser."""

import struct
import unittest

from tachyon.arm64 import Assembler
from tachyon.runtime import emit_runtime
from tests.test_programs import APPLE_SILICON, native
from tachyon.macho import build_executable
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
            for heap in (False, True):
                with self.subTest(mode=mode, value=value, heap=heap):
                    a = program(print_result=mode, use_heap=heap)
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

    def check_heap(self, a, output, **options):
        code = finish(a)
        stats = {}
        actual = run(code, symbols=a.labels, stats=stats, **options)
        self.assertEqual(actual, (0, output, b""))
        if APPLE_SILICON:
            self.assertEqual(native(build_executable(code)), actual)
        return stats

    def test_large_object_unmaps_and_does_not_overlap_print_scratch(self):
        size = 8 * 1024 * 1024
        a = program()
        allocate(a, size)
        a.mov(19, 0)
        a.mov_imm(9, size - 8)
        a.add(20, 19, 9)
        a.mov_imm(9, 42)
        a.str(9, 20)
        a.mov_imm(0, -(1 << 63))
        a.bl("rt_print")
        a.ldr(20, 20)
        a.mov(0, 19)
        a.bl("rt_free")
        a.mov(0, 20)
        stats = self.check_heap(a, b"-9223372036854775808\n42\n")
        self.assertEqual(stats["unmaps"], 1)
        self.assertEqual(stats["mapped_bytes"], 0)
        self.assertEqual(stats["peak_live_bytes"], size)

    def test_allocate_preserves_live_registers(self):
        a = program()
        live = [*range(1, 16), *range(19, 27)]
        for reg in live:
            a.mov_imm(reg, reg)
        for size in (1, 8, 12345):
            allocate(a, size)
            for reg in live:
                a.mov_imm(16, reg)
                a.cmp(reg, 16)
                a.b_cond("ne", "err_bounds")
        a.mov_imm(0, 42)
        self.check_heap(a, b"42\n")

    def test_recycling_resets_ownership_header(self):
        a = program()
        allocate(a, 32)
        a.mov(19, 0)
        a.sub_imm(2, 0, 32)
        for offset in range(0, 32, 8):
            a.str(19, 2, offset)
        a.bl("rt_free")
        allocate(a, 32)
        a.cmp(19, 0)
        a.b_cond("ne", "err_bounds")
        a.sub_imm(2, 0, 32)
        for offset in range(0, 32, 8):
            a.ldr(3, 2, offset)
            a.mov_imm(4, int(offset == 0))
            a.cmp(3, 4)
            a.b_cond("ne", "err_bounds")
        a.bl("rt_free")
        a.mov_imm(0, 1)
        stats = self.check_heap(a, b"1\n")
        self.assertEqual((stats["maps"], stats["allocations"], stats["frees"]), (1, 2, 2))
        self.assertEqual(stats["live_bytes"], 0)

    def test_multi_slab_reuse_and_release(self):
        # Allocate enough live values to span several slabs. Free in a
        # different order, interleaving allocations from partial slabs.
        a = program()
        a.sub_imm(31, 31, 16 * 8)
        for i in range(16):
            allocate(a, 4000)
            a.str(0, 31, i * 8)
            a.mov_imm(1, i)
            a.str(1, 0, 3992)
        for i in (1, 5, 9):
            a.ldr(0, 31, 8 * i)
            a.bl("rt_free")
        for i in (1, 5, 9):
            allocate(a, 4000)
            a.str(0, 31, i * 8)
            a.mov_imm(1, i)
            a.str(1, 0, 3992)
        for i in (1, 5, 9, 0, 2, 3, 4, 7, 6, 10, 8, 13, 14, 12, 11, 15):
            a.ldr(0, 31, 8 * i)
            a.ldr(1, 0, 3992)
            a.mov_imm(2, i)
            a.cmp(1, 2)
            a.b_cond("ne", "err_bounds")
            a.bl("rt_free")
        a.add_imm(31, 31, 16 * 8)
        a.mov_imm(0, 42)
        stats = self.check_heap(a, b"42\n", heap_limit=6 * 16384)
        self.assertEqual((stats["maps"], stats["unmaps"]), (6, 5))
        self.assertEqual((stats["peak_live_objects"], stats["live_objects"]), (16, 0))

    def test_large_mapping_budget_can_be_reused(self):
        a = program()
        for _ in range(3):
            allocate(a, 1000000)
            a.bl("rt_free")
        a.mov_imm(0, 3)
        stats = self.check_heap(a, b"3\n", heap_limit=1024 * 1024)
        self.assertEqual((stats["maps"], stats["unmaps"]), (3, 3))
        self.assertLessEqual(stats["peak_mapped_bytes"], 1024 * 1024)

    def test_simulator_catches_use_after_free_and_padding_access(self):
        for released in (False, True):
            with self.subTest(released=released):
                a = program()
                allocate(a, 9)
                a.mov(19, 0)
                if released:
                    a.bl("rt_free")
                a.ldr(0, 19, 0 if released else 8)
                with self.assertRaisesRegex(AssertionError, "outside a live value"):
                    run(finish(a), symbols=a.labels)

    def test_out_of_memory_and_wrapping_allocations(self):
        for size in (1, 512000, -1, 1 << 63, (1 << 63) - 1):
            with self.subTest(size=size):
                a = program()
                allocate(a, size)
                status, out, err = run(finish(a), heap_limit=0)
                self.assertEqual((status, out), (1, b""))
                self.assertIn(b"enough memory", err)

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
