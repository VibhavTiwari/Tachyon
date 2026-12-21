"""Observable collection behaviour in development and optimised ARM64 binaries."""

import unittest

from tachyon.compiler import compile_source
from tachyon.frontend import CompileError
from tests.emulator import run
from tests.test_programs import APPLE_SILICON, MAX, MIN, native


class StructureTests(unittest.TestCase):
    def check_program(self, body, expected):
        source = "fn main() {\n" + body + "\n}"
        for release in (False, True):
            with self.subTest(source=source, release=release):
                image = compile_source(source, release=release)
                actual = run(image.code)
                if isinstance(expected, int):
                    self.assertEqual(actual, (0, f"{expected}\n".encode(), b""))
                else:
                    status, output, message = actual
                    self.assertEqual((status, output), (1, b""))
                    self.assertIn(expected, message)
                if APPLE_SILICON:
                    self.assertEqual(native(image.binary), actual)

    def test_list_edits_preserve_the_source(self):
        self.check_program("""
            let original = [1, 4, 2]
            let alias = original
            let grown = original.push(9)
            let shortened = grown.pop().pop()
            1000 * alias.len() + 100 * alias.at(2) + 10 * grown.at(3) + shortened.sum()
        """, 3295)
        self.check_program("[1].pop().len()", 0)
        self.check_program("[1].pop().push(7).at(0)", 7)
        self.check_program("if [2, 4, 6].contains(4) { 1 } else { 0 }", 1)
        self.check_program("if [2, 4, 6].contains(3) { 1 } else { 0 }", 0)
        self.check_program("[[2, 3], [4, 5]].at(1).at(0)", 4)

    def test_array_update_and_slice_aliases(self):
        self.check_program("""
            let a = array([1, 2])
            let view = a[0 until 2]
            let b = a.update(0, 10)
            100 * view.at(0) + 10 * a.len() + b.sum()
        """, 132)
        self.check_program("[2, 3, 5, 7][1..4][1 until 3].sum()", 12)
        self.check_program("[2, 3][2 until 2].len()", 0)
        self.check_program("[2, 3][0..0].sum()", 0)

    def test_slices_share_the_backing_store(self):
        # Copying 128 words 500 times would exhaust the 384 KiB arena.
        self.check_program(f"""
            let items = {list(range(128))}
            var total = 0
            for n in 1 to 500 {{
                let view = items[0 until 128]
                total = total + view.at(127)
            }}
            total
        """, 500 * 127)

    def test_bracket_lookup_returns_some_or_none(self):
        for access, expected in [
            ("[7, 0][0]", 7), ("[7, 0][1]", 0), ("[7, 0][-1]", 42),
            ("[7, 0][2]", 42), (f"[7, 0][{MAX}]", 42), ("[][0]", 42),
            ('{"tea": 0}["tea"]', 0), ('{"tea": 5}["coffee"]', 42),
            ('{"tea": 5}["tea"]', 5),
        ]:
            self.check_program(f"match {access} {{ Some(value) => value, None => 42 }}", expected)

    def test_checked_access_and_fallbacks(self):
        for index, expected in [(-1, 42), (0, 7), (1, 3), (2, 42), (MAX, 42)]:
            self.check_program(f"[7, 3].get_or({index}, 42)", expected)
        for expr in [
            "[1].at(-1)", "[1].at(1)", f"[1].at({MAX})", "[1, 2][-1..1].len()",
            "[1, 2][2 until 1].len()", "[1, 2][0..3].len()",
            "[1, 2][0..1].at(1)", "array([1, 2]).update(2, 99).sum()",
            "array([1]).update(-1, 5).len()",
        ]:
            self.check_program(expr, b"bounds")
        for expr in [f"[{MAX}, 1].sum()", f"[{MIN}, -1].sum()"]:
            self.check_program(expr, b"out of range")

    def test_byte_validation_on_creation_and_edits(self):
        self.check_program("bytes([0, 255]).sum()", 255)
        self.check_program("bytes([0, 255]).update(0, 8).push(12).sum()", 275)
        for expr in [
            "bytes([-1]).len()", "bytes([0, 256]).len()",
            "bytes([1]).push(256).len()", "bytes([1]).update(0, -1).at(0)",
        ]:
            self.check_program(expr, b"255")

    def test_map_lookup_replacement_and_removal(self):
        self.check_program("""
            let prices = {"tea": 20, "coffee": 30}
            let changed = prices.put("tea", 25).put("milk", 10)
            let smaller = changed.delete("coffee").delete("unknown")
            if smaller.has("coffee") { 0 } else {
                prices.at("tea") + changed.at("coffee") + smaller.at("tea") + smaller.at("milk")
            }
        """, 85)
        self.check_program('{"a": 1, "b": 2, "a": 3}.at("a")', 3)
        self.check_program('{"a": 0}.get_or("a", 90)', 0)
        self.check_program('{"a": 0}.get_or("b", 90)', 90)
        self.check_program('{"a": 1}.at("absent")', b"missing")
        self.check_program('{"a": 1}.delete("a").put("b", 7).at("b")', 7)

    def test_map_projections_keep_keys_and_values_paired(self):
        self.check_program("""
            let m = {8: 3, 2: 5, 7: 4}.delete(2).put(8, 6).put(1, 9)
            let ks = m.keys()
            let vs = m.values()
            var total = 0
            for i in 0 until m.len() {
                total = total + ks.at(i) * vs.at(i)
            }
            total
        """, 8 * 6 + 7 * 4 + 1 * 9)

    def test_set_uniqueness_and_immutable_edits(self):
        self.check_program("""
            let a = set([1, 2, 2])
            let b = a.insert(3).insert(3).remove(2).remove(99)
            if a.contains(2) and b.contains(3) and not b.contains(2) {
                10 * a.len() + b.len()
            } else { 0 }
        """, 22)
        self.check_program('set(["tea", "tea", "coffee"]).len()', 2)

    def test_deque_both_ends(self):
        self.check_program("""
            let a = deque([1])
            let b = a.push_back(2).push_front(0)
            let c = b.pop_front().pop_back()
            a.len() * 1000 + b.front() * 100 + b.back() * 10 + c.front()
        """, 1021)
        self.check_program("deque([4]).pop_back().push_front(7).back()", 7)

    def test_min_heap_preserves_duplicates_and_signed_order(self):
        self.check_program("heap([3, 1, 2]).push(4).pop().peek()", 2)
        self.check_program("""
            let original = heap([5, -1, 3, -1, 2])
            var h = original.push(-4)
            var result = 0
            while h.len() > 0 {
                result = result * 10 + (h.peek() + 4)
                h = h.pop()
            }
            result * 10 + original.peek()
        """, 33679 * 10 - 1)
        self.check_program(f"heap([{MAX}, 1, 0, {MIN}]).peek()", MIN)
        self.check_program(f"heap([{MAX}, 1, 0, {MIN}]).pop().peek()", 0)

    def test_reject_mixed_types_and_invalid_operations(self):
        for body in [
            "[1, true].len()", '[1, "two"].len()', "[0].push(true).len()",
            "[1].at(false)", "let x = [1][false]\n0", "array([1, 2]).push(3).len()",
            'array([1, 2]).update(0, "three").len()', "bytes([true]).len()",
            '{"a": 1}.at(1)', 'let x = {"a": 1}[1]\n0',
            '{"a": 1, 3: 4}.len()', '{"a": 1}.put("b", true).len()',
            'set([1]).insert("two").len()', 'deque([1]).push_back("two").len()',
            "heap([1, 2]).push(true).peek()",
        ]:
            for release in (False, True):
                with self.subTest(body=body, release=release), self.assertRaises(CompileError):
                    compile_source("fn main() {\n" + body + "\n}", release=release)
