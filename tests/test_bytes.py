"""Packed Bytes representation and operations in both compiler modes."""

import unittest

from tachyon.arm64 import Assembler
from tachyon.compiler import compile_source
from tachyon.containers import emit_containers
from tachyon.runtime import emit_runtime
from tests.emulator import run
from tests.test_programs import APPLE_SILICON, MAX, native


class ByteTests(unittest.TestCase):
    def check_program(self, body, expected, declarations=""):
        source = declarations + "\nfn main() {\n" + body + "\n}"
        for release in (False, True):
            with self.subTest(source=source, release=release):
                image = compile_source(source, release=release)
                actual = run(image.code)
                if isinstance(expected, int):
                    self.assertEqual(actual, (0, f"{expected}\n".encode(), b""))
                else:
                    self.assertEqual(actual[:2], (1, b""))
                    self.assertIn(expected, actual[2])
                if APPLE_SILICON:
                    self.assertEqual(native(image.binary), actual)

    def test_eight_bytes_fit_one_word_after_the_header(self):
        # Check physical layout independently of the compiler's byte reads.
        payload = bytes([0, 255, 128, 1, 2, 3, 4, 5])
        a = Assembler()
        emit_runtime(a)
        emit_containers(a)
        a.label("fn_main")
        a.stp_pre(29, 30, 31, -16)
        a.mov_imm(0, 24 + 8 * len(payload))
        a.bl("rt_alloc")
        a.mov_imm(1, len(payload))
        a.str(1, 0)
        a.add_imm(1, 0, 24)
        a.str(1, 0, 8)
        a.str(31, 0, 16)
        for i, b in enumerate(payload):
            a.mov_imm(2, b)
            a.str(2, 1, i * 8)
        a.bl("rt_bytes")
        a.ldr(1, 0, 8)
        a.ldr(0, 1)
        a.bl("rt_print")
        a.ldp_post(29, 30, 31, 16)
        a.ret()
        expected = f"{int.from_bytes(payload, 'little')}\n0\n".encode()
        stats = {}
        self.assertEqual(run(a.finish(), symbols=a.labels, stats=stats), (0, expected, b""))
        # Payload sizes exclude the allocator's private metadata and padding.
        self.assertEqual(stats["live_bytes"], 24 + len(payload) * 8 + 24 + len(payload))

    def test_checked_reads_and_optional_indexing(self):
        for i, expected in [(-1, 999), (0, 0), (1, 255), (2, 128), (3, 999), (MAX, 999)]:
            self.check_program(f"bytes([0, 255, 128]).get_or({i}, 999)", expected)
            self.check_program(f"""
                match bytes([0, 255, 128])[{i}] {{ Some(n) => n, None => 999 }}
            """, expected)
        self.check_program("bytes().push(255).first()", 255)
        self.check_program("bytes([1, 2, 255]).last()", 255)
        self.check_program("""
            let b = bytes([4, 255, 6])
            if b.has(255) and not b.contains(511) { b.at(2) } else { 0 }
        """, 6)

    def test_immutable_edits_at_both_ends(self):
        self.check_program("""
            let original = bytes([0, 1, 2, 3, 4, 5, 6, 7])
            let changed = original.pop_front().update(6, 255).push_front(128).push_back(0)
            original.last() + changed.pop_back().back() + changed.front() + changed.len()
        """, 7 + 255 + 128 + 9)
        self.check_program("bytes([5]).pop().prepend(8).append(250).sum()", 258)

    def test_word_slices_and_collection_conversions(self):
        self.check_program("bytes([0, 128, 255, 4])[1 until 3].update(0, 1000).sum()", 1255)
        self.check_program("bytes([1, 2])[2 until 2].len()", 0)
        self.check_program("""
            let b = bytes([255, 128, 255, 3])
            let items = list(b).push(256)
            let queue = deque(b).pop_front()
            let data = array(b).update(1, 257)
            heap(b).peek() + set(b).sum() + items.last() + queue.first() + data.at(1) + bytes(b).sum()
        """, 3 + 386 + 256 + 128 + 257 + 641)

    def test_loops_and_callbacks(self):
        self.check_program("""
            let b = bytes([0, 128, 255])
            var total = 0
            for n in b { total = total + n }
            total + b.map(inc).sum() + b.filter(high).len() + b.fold(1, plus)
        """, 383 + 386 + 2 + 384, """
            fn inc(n) { n + 1 }
            fn high(n) { n > 127 }
            fn plus(a, b) { a + b }
        """)

    def test_invalid_offsets_and_values_stop_before_access(self):
        for expr in ("bytes().first()", "bytes().back()", "bytes().pop().len()",
                     "bytes().pop_front().len()", "bytes([8]).at(-1)",
                     "bytes([8]).at(1)", "bytes([8]).update(1, 0).sum()",
                     "bytes([8])[1 until 0].len()", "bytes([8])[0 until 2].len()"):
            self.check_program(expr, b"bounds")
        for expr in ("bytes().push_front(-1).len()", "bytes().append(256).len()",
                     "bytes([8]).update(0, 256).len()", f"bytes([{MAX}]).len()"):
            self.check_program(expr, b"255")
