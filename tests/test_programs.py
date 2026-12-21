"""Cross-check both compiler modes, including actual Mach-O execution on Apple Silicon."""

import platform
import subprocess
import tempfile
import unittest
from pathlib import Path

from tachyon.compiler import compile_source
from tests.emulator import run


APPLE_SILICON = platform.system() == "Darwin" and platform.machine() == "arm64"
MIN = -(1 << 63)
MAX = (1 << 63) - 1


def native(binary):
    # Each executable gets a fresh inode, including successive builds of the same source.
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "program"
        path.write_bytes(binary)
        path.chmod(0o700)
        result = subprocess.run([str(path)], capture_output=True, timeout=10)
        return result.returncode, result.stdout, result.stderr


class ProgramTests(unittest.TestCase):
    def check_program(self, source, expected, equivalent=None):
        for release in (False, True):
            with self.subTest(source=source, release=release):
                program = compile_source(source, release=release)
                if equivalent is not None:
                    other = compile_source(equivalent, release=release)
                    self.assertEqual(program.binary, other.binary)
                actual = run(program.code)
                self.assertEqual(actual, expected)
                if APPLE_SILICON:
                    self.assertEqual(native(program.binary), actual)

    def test_dot_calls_match_ordinary_calls(self):
        declarations = """
            fn identity(x) { x }
            fn square(x) { x * x }
            fn sub(a, b) { a - b }
            fn digits(a, b, c) { 100 * a + 10 * b + c }
            fn main() { let n = 3;
        """
        for chain, ordinary, value in [
            ("n.square()", "square(n)", 9),
            ("n.square().sub(2)", "sub(square(n), 2)", 7),
            ("n.digits(4, 5)", "digits(n, 4, 5)", 345),
            ("square(n).sub(4.sub(2))", "sub(square(n), sub(4, 2))", 7),
            ("2 + n.square()", "2 + square(n)", 11),
            ("(2 + n).square()", "square(2 + n)", 25),
            ("-2.square()", "-square(2)", -4),
            ("(-2).square()", "square(-2)", 4),
            (f"({MIN}).identity()", f"identity({MIN})", MIN),
        ]:
            self.check_program(declarations + chain + "}", (0, f"{value}\n".encode(), b""),
                               equivalent=declarations + ordinary + "}")

    def test_dot_calls_evaluate_receiver_before_arguments(self):
        prefix = "fn first(a, b) { a } fn main() { "
        for a, b, error in [
            ("1 / 0", f"{MAX} + 1", b"division by zero\n"),
            (f"{MAX} + 1", "1 / 0", b"integer overflow\n"),
            ("9", "1 / 0", b"division by zero\n"),
        ]:
            self.check_program(prefix + f"({a}).first({b}) }}", (1, b"", error),
                               equivalent=prefix + f"first({a}, {b}) }}")

    def test_values(self):
        for source, value in [
            ("fn main() { let n = 5 // initial value\n -n }", -5),
            ("fn main() { let n = (5\n - 2)\n -n }", -3),
            ("fn main() { let n = 5 -\n 2\n -n }", -3),
            ("fn inc(x){x + 1} fn main(){let n = 5\n .inc()\n -n.inc()}", -7),
            ("fn square(x){x*x}fn main(){4.square().square()}", 256),
            ("fn square(x) { x * x } fn main() { 4.square() // again\n .square() }", 256),
            ("fn main() { let x = 20 let y = 3 x + y * 4 }", 32),
            ("fn main() { diff(diff(10, 2), diff(8, 5)) } fn diff(a, b) { a - b }", 5),
            ("fn fib(n) { if n <= 1 { n } else { fib(n-1) + fib(n-2) } } fn main() { fib(10) }", 55),
            ("fn main() { if 0 == 0 { 42 } else { 1 / 0 } }", 42),
            ("fn pick(x) { if x < 0 { 1 / x } else { 9 } } fn main() { pick(0) }", 9),
            (f"fn main() {{ {MAX} - 1 + 1 }}", MAX),
            (f"fn main() {{ {MIN} }}", MIN),
            (f"fn main() {{ {MIN} % -1 }}", 0),
            (f"fn main() {{ if {MIN} < {MAX} {{ 1 }} else {{ 0 }} }}", 1),
            ("fn main() { -7 / 3 }", -2),
            ("fn main() { -7 % 3 }", -1),
            ("fn main() { -4611686018427387904 * 2 }", MIN),
        ]:
            self.check_program(source, (0, f"{value}\n".encode(), b""))

    def test_traps_and_evaluation_order(self):
        overflow = b"integer overflow\n"
        zero = b"division by zero\n"
        for expr, message in [
            (f"{MAX} + 1", overflow),
            (f"{MIN} - 1", overflow),
            (f"-({MIN})", overflow),
            ("4611686018427387904 * 2", overflow),
            (f"{MIN} / -1", overflow),
            ("1 / 0", zero),
            ("1 % 0", zero),
            ("0 * (1 / 0)", zero),
            ("let unused = 1 / 0 7", zero),
            (f"(1 / 0) + ({MAX} + 1)", zero),
            (f"({MAX} + 1) + (1 / 0)", overflow),
        ]:
            self.check_program(f"fn main() {{ {expr} }}", (1, b"", message))

    def test_stack_guard(self):
        source = "fn deep(n) { if n == 0 { 0 } else { deep(n - 1) + 1 } } fn main() { deep(50000) }"
        self.check_program(source, (1, b"", b"stack limit exceeded\n"))

    def test_interrupted_and_short_writes(self):
        for release in (False, True):
            with self.subTest(release=release):
                program = compile_source(f"fn main() {{ {MIN} }}", release=release)
                actual = run(program.code, interrupt_once=True, write_limit=2)
                self.assertEqual(actual, (0, f"{MIN}\n".encode(), b""))
