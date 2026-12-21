"""Execute loop and newline examples in both modes, also natively on Apple Silicon."""

import unittest

from tachyon.compiler import compile_source
from tachyon.frontend import CompileError
from tests.emulator import run
from tests.test_programs import APPLE_SILICON, MAX, MIN, native


class LoopTests(unittest.TestCase):
    def check_output(self, source, values, *, error=None):
        stdout = b"".join(f"{value}\n".encode() for value in values)
        for release in (False, True):
            with self.subTest(source=source, release=release):
                image = compile_source(source, release=release)
                actual = run(image.code)
                if error is None:
                    self.assertEqual(actual, (0, stdout, b""))
                else:
                    self.assertEqual(actual[:2], (1, stdout))
                    self.assertIn(error, actual[2])
                if APPLE_SILICON:
                    self.assertEqual(native(image.binary), actual)

    def test_range_direction_endpoints_and_overshoot(self):
        for start, end, step in [
            (1, 5, 1), (1, 10, 2), (5, 1, -1), (3, -4, -2),
            (2, 2, 1), (2, 2, -1), (1, 3, -1), (3, 1, 1),
            (MAX - 1, MAX, 1), (MIN + 1, MIN, -1),
            (MAX - 1, MAX, 3), (MIN + 1, MIN, -3),
            (MAX, MIN, MIN), (MIN, MAX, MAX),
        ]:
            # Python's unbounded integer range provides an independent oracle
            # even when incrementing the last index would exceed 64 bits.
            for keyword in ("to", "until"):
                stop = end + (1 if step > 0 else -1) if keyword == "to" else end
                bounds = f"{start} {keyword} {end} step {step}"
                self.check_output(f"fn main() {{ for n in {bounds} {{ print(n) }} }}",
                                  range(start, stop, step))

    def test_accumulate_and_return_only_the_final_value(self):
        self.check_output("""
            fn main() {
                var total = 0
                for n in 1 to 5 {
                    let next = total + n
                    total = next
                }
                total
            }
        """, [15])

    def test_bounds_are_evaluated_once_in_source_order(self):
        self.check_output("""
            fn trace(x) {
                print(x)
                x
            }
            fn main() {
                var limit = 5
                var stride = 2
                for n in trace(1) to trace(limit) step trace(stride) {
                    limit = 0
                    stride = 0
                    print(n)
                }
            }
        """, [1, 5, 2, 1, 3, 5])

    def test_zero_step_fails_before_the_body(self):
        self.check_output("""
            fn bad_step(x) { x - x }
            fn main() {
                print(9)
                for n in 1 to 3 step bad_step(5) { print(n) }
            }
        """, [9], error=b"step can't be zero")

    def test_nested_break_and_continue_target_innermost_loop(self):
        self.check_output("""
            fn main() {
                for i in 1 to 4 {
                    if i == 2 { continue }
                    if i == 4 { break }
                    var j = 0
                    while j < 5 {
                        j = j + 1
                        if j == 2 { continue }
                        if j == 4 { break }
                        print(i * 10 + j)
                    }
                    print(i)
                }
            }
        """, [11, 13, 1, 31, 33, 3])

    def test_collection_loop_and_guard(self):
        self.check_output("""
            fn main() {
                for n in [7, 1, 7, 5, 9] {
                    if n == 1 { continue }
                    if n == 5 { break }
                    print(n)
                }
            }
        """, [7, 7])

    def test_print_and_final_loop_do_not_add_an_implicit_zero(self):
        self.check_output("fn main() { print(8) }", [8])
        self.check_output("fn main() { while 1 > 2 { print(8) } }", [])
        self.check_output("fn main() { for n in 1 until 1 { print(n) } }", [])

    def test_complete_lines_start_new_expressions_without_indentation_rules(self):
        self.check_output("""
            fn main() {
                let value = 6
                let copy = value
            (copy + 4)
            }
        """, [10])
        self.check_output("fn main() {\nvar n = 2\nn = n + 1\n-n\n}", [-3])

    def test_continuations_after_operators_inside_groups_and_before_dots(self):
        self.check_output("""
            fn twice(n) { n * 2 }
            fn main() {
                let x = 2 * // calculation continues
                    3
                let y = (x
                    - 1)
                let values = [
                    y,
                    8
                    - 4
                ]
                for n in values {
                    let result = n // call continues
                        .twice()
                        .twice()
                    print(result)
                }
            }
        """, [20, 16])

    def test_bad_assignments_and_control_flow_never_compile(self):
        for body in [
            "let n = 1\nn = 2\nn",
            "for i in 1 to 3 { i = 0 }",
            "for i in [1, 2] { i = 0 }",
            "for i in 1 to 3 { print(i) }\ni",
            "break",
            "continue",
            "if 1 > 2 { break }\n0",
            "while 1 { break }",
            "for n in 1 to 2 step (2 == 3) { print(n) }",
            "for n in 42 { print(n) }",
        ]:
            for release in (False, True):
                with self.subTest(body=body, release=release), self.assertRaises(CompileError):
                    compile_source("fn main() {\n" + body + "\n}", release=release)
