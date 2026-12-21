"""Check lifetimes in generated programs, including all ordinary scope exits."""

import unittest

from tachyon.compiler import compile_source
from tests.emulator import run
from tests.test_programs import APPLE_SILICON, native


class OwnershipTests(unittest.TestCase):
    def program(self, source, output, *, limit=None, peak=None, large=False):
        for release in (False, True):
            with self.subTest(release=release):
                image = compile_source(source, release=release)
                stats = {}
                expected = (0, (output + "\n").encode(), b"")
                result = run(image.code, symbols=image.symbols, stats=stats,
                             heap_limit=limit, max_steps=2_000_000)
                self.assertEqual(result, expected)
                # Inspect before process teardown. OS cleanup on exit would
                # otherwise mask owners that survived their lexical scope.
                self.assertGreater(stats["allocations"], 0)
                self.assertEqual(stats["frees"], stats["allocations"], stats)
                self.assertEqual(stats["live_objects"], 0, stats)
                self.assertEqual(stats["live_bytes"], 0, stats)
                if peak is not None:
                    self.assertLessEqual(stats["peak_live_objects"], peak, stats)
                if large:
                    self.assertGreater(stats["unmaps"], 0, stats)
                if APPLE_SILICON:
                    self.assertEqual(native(image.binary), expected)

    def test_returned_views_and_reassignment(self):
        self.program("""
            fn tail(xs: List[Int]) -> Slice[Int] {
                xs[1 until xs.len()]
            }
            fn main() {
                var data = [1, 2, 3, 4]
                let kept = data
                let view = tail(data).slice(1, 3)
                data = [9, 9, 9, 9]
                data = data
                print(data.sum())
                print(kept.sum())
                print(view.sum())
                tail([5, 6, 7]).sum()
            }
        """, "36\n10\n7\n13")

    def test_map_entries_copied_replaced_removed_and_projected(self):
        self.program("""
            fn main() {
                let m = {"a": [1], "a": [4], "b": [9]}
                var updated = m.delete("missing")
                updated = updated.put("b", [12])
                let values = updated.values()
                updated = updated.delete("a")
                print(m.at("b").first())
                print(updated.get_or("a", [42]).first())
                print(values.at(1).first())
                match m["a"] { Some(xs) => xs.first(), None => -1 }
            }
        """, "9\n42\n12\n4")

    def test_set_operations_that_return_the_original_set(self):
        self.program("""
            fn main() {
                var s = set([7, 8])
                for n in 1 to 40 {
                    s = s.insert(7)
                    s = s.remove(9)
                }
                s.sum()
            }
        """, "15", peak=8)

    def test_mixed_fields_and_enum_payloads(self):
        self.program("""
            type Item { id: Int, amounts: List[Int], name: String }
            enum Choice { Empty, Full(Item, Int, List[Int]) }
            fn choose(xs: List[Int]) -> Choice {
                let item = Item(id: 3, amounts: xs, name: "tea")
                Full(item, 5, xs)
            }
            fn main() {
                let data = (choose([2, 3]), Empty, 99)
                let (first, _, n) = data
                match first {
                    Empty => 0,
                    Full(item, amount, alias) => {
                        print(item.name)
                        n + item.id + item.amounts.sum() + amount + alias.sum()
                    }
                }
            }
        """, "tea\n117")

    def test_callbacks_returning_heap_values(self):
        self.program("""
            fn keep(xs: List[Int]) -> Bool { xs.first() != 0 }
            fn append_one(xs: List[Int]) -> List[Int] { xs.push(1) }
            fn combine(acc: List[Int], xs: List[Int]) -> List[Int] {
                acc.push(xs.sum())
            }
            fn main() {
                let rows = [[0], [3], [2, 4]]
                let result = rows.filter(keep).map(append_one).fold([], combine)
                print(rows.at(2).len())
                print(result.len())
                result.sum()
            }
        """, "2\n2\n11")

    def test_break_continue_and_iteration_while_rebinding(self):
        self.program("""
            fn main() {
                var total = 0
                for i in 1 to 40 {
                    var source = [[1], [2], [3]]
                    for row in source {
                        let local = row.push(i)
                        source = [[100]]
                        if row.first() == 1 { continue }
                        if row.first() == 3 { break }
                        total = total + local.sum()
                    }
                }
                total
            }
        """, "900", peak=20)

    def test_loop_exit_while_evaluating_an_argument_or_element(self):
        self.program("""
            fn use_first(xs: List[Int], n) { xs.first() + n }
            fn main() {
                var total = 0
                for i in 1 to 20 {
                    let n = use_first([i], if true {
                        if i % 2 == 0 { continue }
                        1
                    } else { 0 })
                    let pair = ([n], if true {
                        if i == 7 { break }
                        2
                    } else { 0 })
                    total = total + pair[0].sum()
                }
                total
            }
        """, "12")

    def test_owning_values_across_calls_and_recursion(self):
        self.program("""
            fn loop(xs: List[Int], n) -> List[Int] {
                if n == 0 { xs } else { loop(xs.update(0, n), n - 1) }
            }
            fn main() {
                let original = [5, 2]
                let result = loop(original, 32)
                print(original.sum())
                result.sum()
            }
        """, "7\n3")

    def test_tensor_views_with_non_numeric_entries(self):
        self.program("""
            type Item { value: List[Int] }
            fn main() {
                let source = Item(value: [3, 4])
                let items = fill(source, [1, 2, 2])
                let reshaped = items.reshape([2, 2]).transpose().flatten()
                let selected = reshaped.at(3)
                print(selected.value.sum())
                tensor([[source]]).at(0, 0).value.first()
            }
        """, "7\n3")

    def test_storage_scales_with_live_data_not_total_allocations(self):
        # The loop requests over 384 KiB cumulatively with only 128 KiB
        # available to the simulated kernel. Each old tensor must be freed.
        self.program("""
            fn main() {
                var total = 0
                for n in 1 to 25 {
                    let values = fill(n, [64, 32])
                    total = total + values.at(63, 31)
                }
                total
            }
        """, "325", limit=128 * 1024, peak=8, large=True)

    def test_exclusive_replacement_reuses_buffer_and_aliases_do_not(self):
        for release in (False, True):
            for make, allocations in (("[1, 2]", 1), ("array([1, 2])", 1), ("bytes([1, 2])", 2)):
                source = f"""
                    fn main() {{
                        var xs = {make}
                        for n in 1 to 200 {{ xs = xs.update(0, n) }}
                        xs.sum()
                    }}
                """
                image = compile_source(source, release=release)
                stats = {}
                self.assertEqual(run(image.code, symbols=image.symbols, stats=stats),
                                 (0, b"202\n", b""))
                self.assertEqual(stats["allocations"], allocations)
                self.assertEqual(stats["frees"], allocations)
        self.program("""
            fn main() {
                var xs = [7, 3, 1]
                let alias = xs
                let view = xs[0 until 2]
                xs = xs.update(0, 6)
                var tail = xs.pop_front()
                tail = tail.update(0, 0)
                print(alias.first())
                print(view.first())
                print(tail.first())
                xs.sum()
            }
        """, "7\n7\n0\n10")

    def test_replacement_while_borrowed_and_during_index_evaluation(self):
        self.program("""
            fn main() {
                var xs = [4, 5]
                for n in xs {
                    xs = xs.update(1, 6)
                    print(n)
                }
                xs = xs.update(if true { xs = [8, 9]; 0 } else { 1 }, 3)
                xs.sum()
            }
        """, "4\n5\n9")

    def test_in_place_bounds_and_byte_checks(self):
        for release in (False, True):
            for data, args, error in (("[0]", "-1, 2", b"bounds"),
                                      ("[0]", "1, 2", b"bounds"),
                                      ("bytes([1])", "0, 256", b"255")):
                source = "fn main() { var xs = " + data + "; xs = xs.update(" + args + ") }"
                image = compile_source(source, release=release)
                status, _, message = run(image.code, symbols=image.symbols)
                self.assertEqual(status, 1)
                self.assertIn(error, message)
