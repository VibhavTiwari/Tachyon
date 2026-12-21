"""Cross-feature checks for the typed front end and both native pipelines."""

import unittest

from tachyon.compiler import compile_source
from tachyon.frontend import CompileError
from tests.emulator import run
from tests.test_programs import APPLE_SILICON, native


class ValueTests(unittest.TestCase):
    def program(self, source, output):
        for release in (False, True):
            with self.subTest(release=release, source=source):
                image = compile_source(source, release=release)
                expected = (0, output.encode(), b"")
                self.assertEqual(run(image.code), expected)
                if APPLE_SILICON:
                    self.assertEqual(native(image.binary), expected)

    def test_records_preserve_inputs_and_field_order(self):
        self.program("""
            type Point { x: Int, y: Int }
            fn show(n) { print(n); n }
            fn main() {
                let p = Point(y: show(2), x: show(1))
                let q = Point(..p, x: show(3))
                print(p.x)
                q.x * 10 + q.y
            }
        """, "2\n1\n3\n1\n32\n")

    def test_record_callbacks_and_chains(self):
        self.program("""
            type Order { total: Int, paid: Bool }
            fn paid(o: Order) { o.paid }
            fn total(o: Order) { o.total }
            fn add(a, b) { a + b }
            fn main() {
                let orders = [
                    Order(total: 120, paid: true),
                    Order(total: 250, paid: false),
                    Order(total: 180, paid: true)
                ]
                let totals = orders
                    .filter(paid)
                    .map(total)
                print(totals.sum())
                fold(totals, 10, add)
            }
        """, "300\n310\n")

    def test_removing_a_function_preserves_inferred_return_types(self):
        self.program("""
            fn dead() { go(1) }
            fn check(n) { go(n) == 3 }
            fn go(n) {
                if n == 0 { 3 }
                else { if check(n - 1) { 1 } else { 0 } }
            }
            fn main() { check(2) }
        """, "false\n")

    def test_tuple_and_nested_options(self):
        self.program("""
            fn get() -> Option[Tuple[Int, String]] {
                print("Called")
                Some((7, "seven"))
            }
            fn main() {
                match get() {
                    Some(pair) => {
                        let (n, _) = pair
                        print(pair[1])
                        n
                    },
                    None => 0
                }
            }
        """, "Called\nseven\n7\n")
        self.program("""
            fn main() {
                let x: Option[Option[Int]] = Some(None)
                match x {
                    Some(inner) => match inner { Some(n) => n, None => 42 },
                    None => 0
                }
            }
        """, "42\n")

    def test_lookup_evaluates_both_inputs_in_source_order_once(self):
        self.program("""
            fn menu() { print(1); {"tea": 0} }
            fn key() { print(2); "tea" }
            fn main() {
                match menu()[key()] {
                    Some(price) => price,
                    None => -1
                }
            }
        """, "1\n2\n0\n")

    def test_enum_tags_and_payloads(self):
        self.program("""
            enum Status { Pending, Paid, Failed(String, Int) }
            fn show(s: Status) {
                match s {
                    Pending => print("Wait"),
                    Paid => print("Ship"),
                    Failed(why, n) => { print(why); print(n) }
                }
            }
            fn main() {
                for s in [Pending, Status.Paid, Status.Failed("Declined", 3)] {
                    show(s)
                }
            }
        """, "Wait\nShip\nDeclined\n3\n")
        self.program("""
            enum Light { Red, Green }
            fn main() { if Light.Green != Red { Green == Green } else { false } }
        """, "true\n")

    def test_result_and_empty_collections_in_context(self):
        self.program("""
            fn prices() -> Result[List[String], String] { Ok([]) }
            fn main() {
                let xs: Set[String] = set([])
                let ys: Deque[Bool] = deque()
                let zs = if false { set(["unused"]) } else { set() }
                print(xs.insert("tea").contains("tea"))
                print(ys.push_front(false).back())
                print(zs.insert("coffee").len())
                match prices() {
                    Ok(names) => names.push("done").first(),
                    Err(reason) => reason
                }
            }
        """, "true\nfalse\n1\ndone\n")

    def test_text_interning_and_patterns(self):
        self.program(r'''
            fn main() {
                let word = "\u091a\u093e\u092f"
                print(word == "चाय")
                print("line\n\"quoted\"\u0000")
                match word {
                    "चाय" => "₹20",
                    _ => "?"
                }
            }
        ''', 'true\nline\n"quoted"\x00\n₹20\n')

    def test_no_double_print_and_short_circuit(self):
        self.program("""
            fn main() {
                var n = 0
                if true { n = n + 3 }
                if n == 3 or 10 / 0 == 0 { print(n) }
            }
        """, "3\n")
        self.program("""
            fn main() {
                let b = false
                match b { true => -1, false => match -2 { -2 => 4, _ => 0 } }
            }
        """, "4\n")

    def test_diagnostics_even_in_unreachable_code(self):
        for source, message in [
            ("enum State { On, Off } fn main() { match On { On => 1 } }", "Off"),
            ("fn main() { match true { true => 1, true => 0 } }", "already"),
            ("fn main() { match Some(1) { None => 2, Some(n) => false } }", "earlier"),
            ("fn main() { [1][0] + 1 }", "missing"),
            ("fn main() { let x = 1; x = 2 }", "var"),
            ("fn main() { var x = 1; x = false }", "whole number"),
            ("fn main() { let (a, b) = (1, 2, 3); a }", "each item"),
            ("fn main() { (1, true)[2] }", "index"),
            ("fn main() { let n = 0; (1, true)[n] }", "fixed"),
            ("fn main() { let x: Map[List[Int], Int] = {}; x.len() }", "keys"),
            ("type X { n: Int } fn main() { X().n }", "value"),
            ("type X { n: Int } fn main() { X(n: 4, n: 5).n }", "two values"),
            ("type X { n: Int } fn main() { X(m: 0).n }", "field"),
            ("fn f(n) { n } fn main() { [1].filter(f).len() }", "yes or no"),
            ("fn main() { if true { 1 } else { [1, false].sum() } }", "whole number"),
        ]:
            for release in (False, True):
                with self.subTest(source=source, release=release):
                    with self.assertRaisesRegex(CompileError, message):
                        compile_source(source, release=release)

    def test_repeated_byte_iteration_is_allocation_free(self):
        # Revisit the same packed bytes and exit before reading a second item.
        self.program("""
            fn main() {
                let data = bytes([1, 2, 3, 4, 5, 6, 7, 8])
                var n = 0
                for pass in 1 to 4600 {
                    for byte in data { n = n + byte; break }
                }
                n
            }
        """, "4600\n")

    def test_linker_selects_only_required_libraries(self):
        for release in (False, True):
            scalar = compile_source('fn main() { "hello" }', release=release)
            self.assertNotIn("rt_alloc", scalar.symbols)
            self.assertNotIn("rt_matmul", scalar.symbols)
            self.assertNotIn("rt_heap", scalar.symbols)
            seq = compile_source("fn main() { [1].sum() }", release=release)
            self.assertIn("rt_sum", seq.symbols)
            self.assertNotIn("rt_matmul", seq.symbols)
            grid = compile_source("fn main() { tensor([[1]]).rows() }", release=release)
            self.assertIn("rt_tensor", grid.symbols)
            self.assertNotIn("rt_heap", grid.symbols)
