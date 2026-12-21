"""Exercise the ARM64 lowering contract independently of parser rewrites."""

import unittest

from tachyon.arm64 import Assembler
from tachyon.backend import Function, slots
from tachyon.frontend import CompileError, Node, Token
from tachyon.runtime import emit_runtime
from tests.emulator import run


def node(kind, text="", *args):
    return Node(kind, Token(str(text), 1, 1), args)


def number(n):
    return node("integer", n)


def execute(body, functions=()):
    a = Assembler()
    emit_runtime(a)
    a.append_section(Function("main").lower((), body))
    for name, inputs, result in functions:
        params = tuple(Token(param, 1, 1) for param in inputs)
        a.append_section(Function(name).lower(params, result))
    return run(a.finish())


class LoweringTests(unittest.TestCase):
    def test_frame_scales_with_live_bindings_only(self):
        value = node("variable", "x")
        add = node("binary", "+", value, number(1))
        updates = [node("assign", "x", add)] * 600
        body = node("block", "{", node("var", "x", number(0)), *updates, value)
        self.assertEqual(slots(body), 2)
        self.assertEqual(execute(body), (0, b"600\n", b""))
        locals_ = [node("let", f"x{i}", number(i)) for i in range(511)]
        with self.assertRaisesRegex(CompileError, "too many values"):
            execute(node("block", "{", *locals_, number(0)))

    def test_pack_exceeds_both_frame_and_immediate_offset_ranges(self):
        # Data item 4096 is 32768 bytes from the start of the payload.
        packed = node("pack", "[", *[number(i) for i in range(4097)])
        self.assertEqual(slots(packed), 1)
        self.assertEqual(execute(node("read", 4096, packed)), (0, b"4096\n", b""))

    def test_packed_expressions_evaluate_once_from_left_to_right(self):
        def item(n):
            return node("block", "{", node("native", "rt_print", number(n)), number(n))

        inner = node("pack", "[", item(20), item(30))
        packed = node("pack", "[", item(10), inner, item(40))
        result = node("read", 0, node("read", 1, packed))
        self.assertEqual(execute(result), (0, b"10\n20\n30\n40\n20\n", b""))

    def test_for_in_keeps_original_sequence_across_rebinding(self):
        items = node("pack", "[", number(1), number(2), number(3))
        body = node("block", "{",
                    node("assign", "items", node("pack", "[", number(9))),
                    node("native", "rt_print", node("variable", "n")))
        program = node("block", "{", node("var", "items", items),
                       node("for_in", "n", node("variable", "items"), body),
                       node("read", 0, node("variable", "items")))
        self.assertEqual(execute(program), (0, b"1\n2\n3\n9\n", b""))

    def test_boolean_short_circuit_skips_traps(self):
        trap = node("binary", "==", node("binary", "/", number(1), number(0)), number(0))
        for op, bit in [("and", 0), ("or", 1)]:
            expr = node("binary", op, node("boolean", bit), trap)
            result = node("if", "if", node("not", "not", expr), number(7), number(8))
            self.assertEqual(execute(result), (0, f"{7 + bit}\n".encode(), b""))

    def test_filter_then_map_then_noncommutative_fold(self):
        x, y = node("variable", "x"), node("variable", "y")
        callbacks = (
            ("positive", ["x"], node("binary", ">", x, number(0))),
            ("double", ["x"], node("binary", "*", x, number(2))),
            ("digit", ["x", "y"], node("binary", "+", node("binary", "*", x, number(10)), y)),
        )
        original = node("pack", "[", number(-1), number(2), number(0), number(4))
        accepted = node("filter", "positive", original)
        doubled = node("map", "double", accepted)
        initial = node("binary", "+", number(5), number(2))
        result = node("fold", "digit", doubled, initial)
        self.assertEqual(execute(result, callbacks), (0, b"748\n", b""))

    def test_empty_input_skips_all_callbacks_but_evaluates_initial(self):
        trap = node("binary", "/", number(1), number(0))
        callbacks = (("boom", ["x"], trap), ("bad", ["x", "y"], trap))
        empty = node("filter", "boom", node("map", "boom", node("pack", "[")))
        initial = node("block", "{", node("native", "rt_print", number(5)), number(6))
        result = node("fold", "bad", empty, initial)
        self.assertEqual(execute(result, callbacks), (0, b"5\n6\n", b""))
