"""Check what a developer actually sees for mistakes in source files."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tachyon.compiler import compile_source
from tachyon.frontend import CompileError


class DiagnosticTests(unittest.TestCase):
    def report(self, source):
        messages = []
        for release in (False, True):
            with self.assertRaises(CompileError) as problem:
                compile_source(source, release=release)
            messages.append(problem.exception.render("tickets.ty", source))
        self.assertEqual(messages[0], messages[1])
        return messages[0]

    def test_specific_name_and_location(self):
        text = self.report("fn main() {\n    let price = 100\n    prcie * 2\n}")
        self.assertEqual(text, "tickets.ty:3:5\n    prcie * 2\n    ^^^^^\n"
                         "'prcie' isn't defined here. Did you mean 'price'?")

    def test_hints_are_scoped_and_conservative(self):
        for src in [
            "fn calc(price) { price } fn main() { prcie }",
            "fn main() { let price = 1 let prize = 2 prine }",
            "fn main() { let price = 1 made_up }",
        ]:
            self.assertNotIn("Did you mean", self.report(src))
        self.assertIn("Did you mean 'square'?",
                      self.report("fn square(n) { n*n } fn main() { 5.sqare() }"))

    def test_explain_what_is_missing(self):
        for src, hint in [
            ("fn main() { 5 *\n}", "Add a value after '*'"),
            ("fn main() { let x = }", "Give 'x' a value"),
            ("fn main() { 2", "no matching '}'"),
            ("fn main() { square(5 }", "no matching ')'"),
            ("fn main() { add(3 4) }", "Add a comma"),
            ("fn main() { if 2 = 2 { 1 } else { 0 } }", "Use '=='"),
            ("fn main() { if 3 > 2 { 1 } }", "needs an 'else'"),
            ("fn main() { 3.5 }", "whole numbers"),
            ("fn main() { for i in 1 to 5 { i } }", "doesn't support loops yet"),
            ("fn main() { let x = 2 }", "block needs a result"),
            ("fn main() { 5. }", "after the dot"),
            ("fn main() { 1; }", "Remove this semicolon"),
            ("fn main() { 4 |> double }", "Use 'f(x)' or 'x.f()'"),
            ("fn main() { 1 }\nfn main() { 2 }", "defined 'main' on line 1"),
        ]:
            with self.subTest(src=src):
                self.assertIn(hint, self.report(src))

    def test_call_shows_the_real_signature(self):
        prefix = "fn discount(price, percent) { price - price*percent/100 }\n"
        for call in ("discount(500)", "500.discount()"):
            text = self.report(prefix + "fn main() { " + call + " }")
            self.assertIn("needs 2 inputs. You gave it 1. Use 'discount(price, percent)'.", text)

    def test_tab_alignment_and_long_lines(self):
        text = self.report("fn main() {\n\tmissing\n}")
        self.assertIn("    missing\n    ^^^^^^^", text)
        text = self.report("fn main() { " + "9" * 5000 + " }")
        self.assertLess(len(text), 300)
        self.assertIn("out of range", text)

    def test_cli_modes_show_the_same_help(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "broken.ty"
            path.write_text("fn main() {\n    30 +\n}", encoding="utf-8")
            out = path.with_suffix(".out")
            for mode in ("--check", "--dev", "--production"):
                p = subprocess.run([sys.executable, "-m", "tachyon", str(path), mode, "-o", str(out)],
                                   capture_output=True, text=True)
                self.assertEqual(p.returncode, 1)
                self.assertEqual(p.stdout, "")
                self.assertEqual(p.stderr, f"{path}:2:8\n    30 +\n       ^\n"
                                 "Add a value after '+' or remove the operator.\n")
                self.assertFalse(out.exists())
