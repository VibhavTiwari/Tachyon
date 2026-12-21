"""Vulcan's rewrites, including cases where folding would hide a trap."""

import unittest

from tachyon.frontend import Parser
from tachyon.vulcan import optimise


MIN = -(1 << 63)
MAX = (1 << 63) - 1


def folded(expr):
    return optimise(Parser(f"fn main() {{ {expr} }}").program())["main"][2]


class VulcanTests(unittest.TestCase):
    def test_integer_folding(self):
        for expr, expected in [
            ("let x = -3 let y = x * x y + x - 1", 5),
            ("-7 / 3", -2), ("7 / -3", -2), ("-7 / -3", 2),
            ("-7 % 3", -1), ("7 % -3", 1), ("-7 % -3", -1),
            (f"{MIN} % -1", 0), (f"{MAX} / 3", MAX // 3),
            (f"-{MAX} - 1", MIN), ("0" * 5000 + "3 + 4", 7),
        ]:
            with self.subTest(expr=expr):
                node = folded(expr)
                self.assertEqual((node.kind, node.token.text), ("integer", str(expected)))

    def test_comparisons_and_branch_removal(self):
        for op in ("==", "!=", "<", "<=", ">", ">="):
            with self.subTest(op=op):
                expr = f"let x = 5 - 7 let ok = x {op} -2 if ok {{ 9 }} else {{ 6 }}"
                self.assertEqual(folded(expr).token.text, "9" if op in ("==", "<=", ">=") else "6")

    def test_identity_rules_keep_only_input(self):
        program = Parser("fn f(x) { 1 * (0 + x + 0 - 0) * 1 / 1 } fn main() { f(2) }").program()
        node = optimise(program)["f"][2]
        self.assertEqual((node.kind, node.token.text), ("variable", "x"))

    def test_traps_are_deferred_to_runtime(self):
        for expr in [f"{MAX} + 1", f"{MIN} - 1", f"-({MIN})", f"{MAX} * 2",
                     f"{MIN} / -1", "1 / 0", "1 % 0", "0 * (1 / 0)", "(1 / 0) % 1"]:
            with self.subTest(expr=expr):
                self.assertIn(folded(expr).kind, ("binary", "negate"))

    def test_eager_bindings_keep_source_order(self):
        block = folded(f"let x = 1 / 0 let y = {MAX} + 1 let z = 2 z")
        self.assertEqual(block.kind, "block")
        self.assertEqual([n.token.text for n in block.args], ["x", "y", "2"])

    def test_reachable_calls_after_folding(self):
        program = Parser("""
            fn a(x) { if x == 0 { 0 } else { b(x - 1) } }
            fn dead() { dead() }
            fn main() { let unused = if 1 > 2 { dead() } else { a(2) } 7 }
            fn b(x) { a(x) }
        """).program()
        live = optimise(program)
        self.assertEqual(list(live), ["a", "main", "b"])
        self.assertEqual(live["main"][2].args[0].args[0].token.text, "a")
        self.assertIn("dead", program)
        self.assertEqual(optimise(live), live)

    def test_callbacks_and_declarations_survive(self):
        program = Parser("""
            type Order { amount: Int }
            enum Status { Pending, Paid, Failed(String) }
            fn square(x: Int) -> Int { x * x }
            fn unused() { 0 }
            fn add(x, y) { x + y }
            fn positive(x) { x > 0 }
            fn main() {
                let numbers: List[Int] = [1, 2, 3]
                numbers.filter(positive).map(square).fold(0, add)
            }
        """).program()
        live = optimise(program)
        self.assertEqual(list(live), ["square", "add", "positive", "main"])
        self.assertIn("unused", program)
        for attr in ("annotations", "records", "enums", "declarations"):
            self.assertEqual(getattr(live, attr), getattr(program, attr))
        self.assertEqual(optimise(live), live)

    def test_mutation_and_loop_control_stay_in_blocks(self):
        body = folded("""
            var total = 0
            let bound = 2 + 3
            for n in 1 to bound {
                if n == 3 { continue }
                if n == 4 { break } else { total = total + n }
            }
            while total < 10 { total = total + 1 }
            total
        """)
        self.assertEqual([x.kind for x in body.args], ["var", "for_to", "while", "variable"])
        _, loop, repeat, result = body.args
        self.assertEqual(loop.args[1].token.text, "5")
        guard, branch = loop.args[-1].args
        self.assertEqual(len(guard.args), 2)
        self.assertEqual(guard.args[1].args[0].kind, "continue")
        self.assertEqual(branch.args[1].args[0].kind, "break")
        update = branch.args[2].args[0]
        self.assertEqual(update.kind, "assign")
        self.assertEqual([v.kind for v in update.args[0].args], ["variable", "variable"])
        self.assertEqual(repeat.args[1].args[0].kind, "assign")
        self.assertEqual(result.token.text, "total")

    def test_pattern_bindings_and_loop_items_are_names(self):
        body = folded("""
            let offset = 4
            let (a, b) = (offset, 8)
            for item in [a, b] { print(item + offset) }
            match Some(a) { Some(x) => x + offset, None => b }
        """)
        unpack, loop, match = body.args
        self.assertEqual([x.kind for x in unpack.args], ["variable", "variable", "tuple"])
        self.assertEqual(unpack.args[2].args[0].token.text, "4")
        self.assertEqual(loop.args[-1].args[0].args[0].args[0].token.text, "item")
        bound, value = match.args[1].args
        self.assertEqual((bound.kind, bound.token.text), ("variable", "x"))
        self.assertEqual([x.token.text for x in value.args], ["x", "4"])

    def test_boolean_short_circuit_keeps_left_effects(self):
        self.assertEqual(folded("not true and (1 / 0 == 0)").token.text, "0")
        self.assertEqual(folded("true or (1 / 0 == 0)").token.text, "1")
        for expr in ("(1 / 0 == 0) and false", "(1 / 0 == 0) or true"):
            self.assertEqual(folded(expr).args[0].args[0].token.text, "/")

    def test_else_can_infer_its_type_from_then(self):
        for expr in ('if false { ["abc"] } else { [] }', "if false { Some(1) } else { None }"):
            self.assertEqual(folded(expr).kind, "if")

    def test_checked_access_and_output_stay_in_order(self):
        body = folded("""
            let xs = [1, 2]
            print("first")
            let n = xs[9]
            print("last")
            7
        """)
        self.assertEqual([x.token.text for x in body.args], ["xs", "print", "n", "print", "7"])
        self.assertEqual(body.args[2].args[0].kind, "index")
