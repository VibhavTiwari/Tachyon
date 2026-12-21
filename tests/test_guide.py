"""Run all documented programs and the bundled getting-started examples."""

from pathlib import Path
import re
import unittest

from tachyon.compiler import compile_source
from tests.emulator import run
from tests.test_programs import APPLE_SILICON, native


ROOT = Path(__file__).resolve().parents[1]
FENCE = chr(96) * 3


class GuideTests(unittest.TestCase):
    def check_output(self, name, program, output):
        for release in (False, True):
            with self.subTest(name=name, release=release):
                image = compile_source(program, release=release)
                expected = (0, (output + "\n").encode(), b"")
                limit = 6_000_000 if name == "sum" else 1_000_000
                stats = {}
                result = run(image.code, max_steps=limit, symbols=image.symbols, stats=stats)
                self.assertEqual(result, expected)
                self.assertEqual(stats["live_objects"], 0, stats)
                self.assertEqual(stats["live_bytes"], 0, stats)
                if APPLE_SILICON:
                    self.assertEqual(native(image.binary), expected)

    def test_syntax_guide(self):
        text = (ROOT / "docs/syntax.md").read_text(encoding="utf-8")
        count = 0
        for section in text.split("\n### ")[1:]:
            title = section.splitlines()[0]
            if FENCE + "tachyon" not in section:
                continue
            blocks = re.findall(FENCE + r"(tachyon|text)\n(.*?)\n" + FENCE, section, re.S)
            self.assertEqual([kind for kind, _ in blocks], ["tachyon", "text"], title)
            self.check_output(title, blocks[0][1], blocks[1][1])
            count += 1
        self.assertGreaterEqual(count, 109)
        self.assertEqual(count, text.count(FENCE + "tachyon"))

    def test_examples(self):
        answers = {
            "chains": "110", "factorial": "120", "compact": "120", "fold": "930",
            "sum": "5000050000", "tickets": "960", "orders": "300", "gcd": "21",
            "loops": "25\n3\n2\n1", "jobs": "1\n2\n3",
            "typed_tensors": "9\n22.0", "ownership": "1\n100\n7",
            "collections": "Missing price\nwater\n50", "tensor": "130\n140",
        }
        self.assertEqual(set(answers), {p.stem for p in (ROOT / "examples").glob("*.ty")})
        for name, answer in answers.items():
            source = (ROOT / "examples" / (name + ".ty")).read_text(encoding="utf-8")
            self.check_output(name, source, answer)
