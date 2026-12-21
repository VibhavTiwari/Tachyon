"""Check owner counts, release order and bounded stack use in emitted code."""

import struct
import unittest

from tachyon.arm64 import Assembler
from tachyon.drop import FIELDS, LEAF, MAP, SEQUENCE, VIEW, emit_drop
from tachyon.runtime import emit_runtime
from tests.emulator import run


def program():
    a = Assembler()
    emit_runtime(a)
    emit_drop(a)
    a.label("fn_main")
    a.stp_pre(29, 30, 31, -16)
    return a


def allocate(a, layout=LEAF, count=0, capacity=0):
    a.mov_imm(0, 24 + 8 * capacity)
    a.bl("rt_alloc")
    a.mov_imm(1, count)
    a.str(1, 0)
    a.add_imm(1, 0, 24)
    a.str(1, 0, 8)
    a.sub_imm(1, 0, 32)
    a.mov_imm(2, layout)
    a.str(2, 1, 8)


def expect_count(a, pointer, count):
    a.sub_imm(16, pointer, 32)
    a.ldr(16, 16)
    a.mov_imm(17, count)
    a.cmp(16, 17)
    a.b_cond("ne", "err_bounds")


def finish(a):
    a.mov_imm(0, 42)
    a.ldp_post(29, 30, 31, 16)
    a.ret()
    a.literal(bytes(-a.pos % 8))
    a.label("layout")
    a.literal(struct.pack("<QQQ", 2, 0, 16))
    return a.finish()


class DropTests(unittest.TestCase):
    def check_released(self, a, count):
        stats = {}
        self.assertEqual(run(finish(a), symbols=a.labels, stats=stats), (0, b"42\n", b""))
        self.assertEqual(stats["allocations"], count)
        self.assertEqual(stats["frees"], count)
        self.assertEqual(stats["live_objects"], 0)
        return stats

    def test_retain_preserves_the_arguments_and_drop_preserves_owners(self):
        a = program()
        allocate(a)
        a.mov(19, 0)
        for reg in range(1, 16):
            a.mov_imm(reg, reg)
        a.bl("rt_retain")
        a.cmp(0, 19)
        a.b_cond("ne", "err_bounds")
        for reg in range(1, 16):
            a.mov_imm(16, reg)
            a.cmp(16, reg)
            a.b_cond("ne", "err_bounds")
        expect_count(a, 19, 2)
        a.bl("rt_drop")
        expect_count(a, 19, 1)
        a.mov(0, 19)
        a.bl("rt_drop")
        self.check_released(a, 1)

    def test_copied_children_are_kept_until_last_owner(self):
        for layout in (SEQUENCE, MAP, VIEW, FIELDS):
            with self.subTest(layout=layout):
                a = program()
                allocate(a)
                a.mov(19, 0)
                allocate(a, layout, 3 if layout == FIELDS else 2, 4)
                a.mov(20, 0)
                # Invalid pointer values catch following map keys, scalar
                # record fields or a view's elements as owned pointers.
                a.mov_imm(2, 777)
                for offset in range(24, 56, 8):
                    a.str(2, 0, offset)
                if layout == VIEW:
                    a.str(19, 1, 16)
                else:
                    if layout == FIELDS:
                        a.adr(2, "layout")
                        a.str(2, 1, 16)
                    for offset in {SEQUENCE: (24, 32), MAP: (32, 48), FIELDS: (24, 40)}[layout]:
                        a.str(19, 0, offset)
                a.bl("rt_adopt")
                a.cmp(0, 20)
                a.b_cond("ne", "err_bounds")
                expect_count(a, 19, 2 if layout == VIEW else 3)
                a.bl("rt_drop")
                expect_count(a, 19, 1)
                a.mov(0, 19)
                a.bl("rt_drop")
                self.check_released(a, 2)

    def test_two_views_pointing_at_the_same_child(self):
        a = program()
        allocate(a)
        a.mov(19, 0)
        for dest in (20, 21):
            allocate(a, VIEW)
            a.str(19, 1, 16)
            a.bl("rt_adopt")
            a.mov(dest, 0)
        expect_count(a, 19, 3)
        a.mov(0, 19)
        a.bl("rt_drop")
        # Move both views into the root. Neither move copies an owner.
        allocate(a, SEQUENCE, 2, 2)
        a.str(20, 0, 24)
        a.str(21, 0, 32)
        a.bl("rt_drop")
        self.check_released(a, 4)

    def test_iterative_destruction_at_the_stack_floor(self):
        a = program()
        allocate(a)
        a.mov_imm(20, 2048)
        a.mov_imm(19, 123)
        a.label("make_views")
        a.mov(21, 0)
        allocate(a, VIEW)
        a.str(21, 1, 16)
        a.sub_imm(20, 20, 1)
        a.cmp(20, 31)
        a.b_cond("ne", "make_views")
        # A single scratch frame must suffice, regardless of nesting.
        a.sub_imm(28, 31, 16)
        a.bl("rt_drop")
        a.mov_imm(16, 123)
        a.cmp(19, 16)
        a.b_cond("ne", "err_bounds")
        stats = self.check_released(a, 2049)
        self.assertGreater(stats["unmaps"], 0)

    def test_moved_slots_and_empty_ranges_have_no_children(self):
        a = program()
        for routine in ("rt_retain", "rt_adopt", "rt_drop"):
            a.mov_imm(0, 0)
            a.bl(routine)
        for layout in (SEQUENCE, MAP):
            allocate(a, layout)
            a.bl("rt_adopt")
            a.bl("rt_drop")
        allocate(a, SEQUENCE, 2, 2)
        a.str(31, 0, 24)
        a.str(31, 0, 32)
        a.bl("rt_adopt")
        a.bl("rt_drop")
        self.check_released(a, 3)

    def test_stack_guard_precedes_the_scratch_frame(self):
        a = program()
        allocate(a, SEQUENCE)
        a.add_imm(28, 31, 0)
        a.bl("rt_drop")
        status, output, error = run(finish(a))
        self.assertEqual((status, output), (1, b""))
        self.assertIn(b"Too many calls", error)
