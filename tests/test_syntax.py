"""Source-level rules, independent of optimisation and machine-code generation."""

import unittest

from tachyon.frontend import CompileError, Parser


def parse_steps(body):
    return Parser("fn main() {\n" + body + "\n}").program()["main"][2].args


class SyntaxTests(unittest.TestCase):
    def test_lines_end_complete_expressions_regardless_of_indentation(self):
        for indent in ("", "    ", "\t"):
            nodes = parse_steps(f"let x = 5\n{indent}-x")
            self.assertEqual([n.kind for n in nodes], ["let", "negate"])
            nodes = parse_steps(f"f\n{indent}(1)\n{indent}[2]")
            self.assertEqual([n.kind for n in nodes], ["variable", "integer", "list"])
        with self.assertRaisesRegex(CompileError, "previous line"):
            parse_steps("3\n+ 2")
        with self.assertRaisesRegex(CompileError, "new line"):
            parse_steps("print(1) print(2)")
        self.assertEqual(len(parse_steps("print(1); print(2)")), 2)

    def test_operators_open_groups_and_leading_dots_continue(self):
        for src in ("3 * // note\n\n 2", "(3\n * 2)", "identity(3\n * 2)", "[3\n * 2]"):
            with self.subTest(src=src):
                value, = parse_steps(src)
                if value.kind in ("call", "list"):
                    value, = value.args
                self.assertEqual((value.kind, value.token.text), ("binary", "*"))
        call, = parse_steps("3 // note\n.add(1)\n  .square()")
        self.assertEqual(call.token.text, "square")
        self.assertEqual(call.args[0].token.text, "add")
        self.assertEqual([v.token.text for v in call.args[0].args], ["3", "1"])
        # A block nested inside parentheses has its own statement boundaries.
        call, = parse_steps("f(if true { let x = 1\n -x } else { 2 })")
        self.assertEqual(call.args[0].args[1].args[-1].kind, "negate")

    def test_continuation_through_comments_and_nested_collections(self):
        for newline in ("\n", "\r\n"):
            source = newline.join([
                "var n = // initial value", "  4", "n = // update", " n +",
                " // another comment", " 3", 'let data = [{"a": n', " - 1}]",
                'data[0]["a"] // a complete result', "-n",
            ])
            initial, update, data, index, result = parse_steps(source)
            self.assertEqual(initial.args[0].token.text, "4")
            self.assertEqual(update.args[0].token.text, "+")
            self.assertEqual(data.args[0].args[0].args[1].kind, "binary")
            self.assertEqual((index.kind, result.kind), ("index", "negate"))

    def test_truncated_lines_point_to_the_unfinished_expression(self):
        for line, following, token, hint in [
            ("n =", "", "=", "Give 'n' a value"),
            ("let (x, y) =", "for n in [1] { n }", "=", "tuple"),
            ("if true { 2 *", "} else { 1 }", "*", "Add a value"),
            ("let x = not", "while true { break }", "not", "Add a value"),
            ("n = 1 +", "continue", "+", "Add a value"),
            ("1.", "let n = 2", ".", "after the dot"),
            ("f(2,", "let n = 2", "(", "no matching"),
            ("[1,", "var n = 3", "[", "no matching"),
            ("1 + (", "fn other() { 2 }", "(", "no matching"),
        ]:
            with self.subTest(line=line), self.assertRaisesRegex(CompileError, hint) as failure:
                parse_steps(line + " // unfinished\n\n// comment\n" + following)
            self.assertEqual((failure.exception.token.text, failure.exception.token.line), (token, 2))
        with self.assertRaisesRegex(CompileError, "same line"):
            parse_steps("n // complete\n = 1")

    def test_ranges_and_sequence_loops(self):
        inclusive, exclusive, each = parse_steps("""
            for i in 1 to 5 { print(i) }
            for j in 7 until 0 step -2 { if j == 3 { break } }
            for x in [3, 5] { continue }
        """)
        self.assertEqual((inclusive.kind, inclusive.args[2].token.text), ("for_to", "1"))
        self.assertEqual((exclusive.kind, exclusive.args[2].kind), ("for_until", "negate"))
        self.assertEqual((each.kind, each.args[0].kind), ("for_in", "list"))
        with self.assertRaisesRegex(CompileError, "1 to 5"):
            parse_steps("for i in 1..=5 { print(i) }")

    def test_annotations_record_construction_and_enums(self):
        tree = Parser("""
            type Order {
                paid: Bool
                amounts: List[Int]
            }
            enum Status { Pending, Paid, Failed(String) }
            fn read(data: List[Order]) -> Int { data[0].amounts[0] }
            fn main() {
                let a: Order = Order(paid: true, amounts: [9])
                let b = Order(..a, paid: false)
                match Status.Paid {
                    Pending => 0,
                    Failed(reason) => 1,
                    Paid => read([b])
                }
            }
        """).program()
        self.assertEqual(tree.declarations["Order"].line, 2)
        self.assertEqual(tree.records["Order"], {"paid": "Bool", "amounts": "List[Int]"})
        self.assertEqual(tree.enums["Status"]["Failed"], ("String",))
        name, (param,), _ = tree["read"]
        a, b, match = tree["main"][2].args
        self.assertEqual(tree.annotations, {name: "Int", param: "List[Order]", a.token: "Order"})
        self.assertEqual([arg.kind for arg in b.args[0].args], ["spread", "named"])
        self.assertEqual(match.args[0].kind, "field")
        self.assertEqual(match.args[2].args[0].token.text, "reason")

    def test_literal_patterns_retain_their_source_spelling(self):
        for literal in ["0", "-9223372036854775808", '"ok"', "true", "false"]:
            match, = parse_steps("match x { " + literal + " => 1, _ => 0 }")
            self.assertEqual(match.args[1].token.text, literal)
            self.assertEqual(match.args[2].token.text, "_")
        with self.assertRaisesRegex(CompileError, "out of range"):
            parse_steps("match x { -9223372036854775809 => 1, _ => 0 }")

    def test_tuples_maps_slices_and_strings(self):
        values, unpack, result = parse_steps("""
            let values = {"https://a": [4, 5, 6], "b": [1, 3]}
            let (a, b) = (values["https://a"][0..2], values["b"][0 until 2])
            a[0] + b[0]
        """)
        self.assertEqual(values.args[0].args[0].token.text, '"https://a"')
        self.assertEqual(unpack.kind, "unpack")
        self.assertEqual([n.kind for n in unpack.args[-1].args], ["slice", "slice"])
        self.assertEqual([n.kind for n in result.args], ["index", "index"])

    def test_malformed_inputs_are_compile_errors(self):
        for src in [
            'let x = "unclosed', r'"\q"', "[] = 0", "let (a) = 2", "a[1", "[1, 2",
            "fn", "match x {}", "f(1 2)", "x.()", "x[0..]", "{1 2}", "for i 1 to 5 { i }",
        ]:
            with self.subTest(src=src), self.assertRaises(CompileError):
                parse_steps(src)
        for declaration in ["type A {x: Int, x: Int}", "enum A {X, X}", "enum A {}"]:
            with self.subTest(declaration=declaration), self.assertRaises(CompileError):
                Parser(declaration + "fn main() { 0 }").program()
