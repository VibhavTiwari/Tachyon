"""Scalar precision, typed tensor shapes and optional affine conversion."""

import unittest

from tachyon.compiler import compile_source
from tachyon.frontend import CompileError, Parser, check
from tests.emulator import run
from tests.test_programs import APPLE_SILICON, native


class TensorTypeTests(unittest.TestCase):
    def program(self, body, expected, declarations=""):
        source = declarations + "\nfn main() {\n" + body + "\n}"
        for release in (False, True):
            with self.subTest(program=source, release=release):
                image = compile_source(source, release=release)
                result = run(image.code)
                if isinstance(expected, bytes):
                    self.assertEqual(result[:2], (1, b""))
                    self.assertIn(expected, result[2])
                else:
                    self.assertEqual(result, (0, (expected + "\n").encode(), b""))
                if APPLE_SILICON:
                    self.assertEqual(native(image.binary), result)

    def test_shape_and_nested_type_annotations(self):
        source = """
            type Sample { code: String }
            fn code(xs: Tensor[Sample, 1, 1]) -> String { xs.at(0, 0).code }
            fn temperatures(xs: Tensor[Float32]) -> Tensor[Float32, 1, 2] { xs }
            fn main() {
                let samples: List[Tensor[Sample, 1, 1]] = [
                    tensor([[Sample(code: "ok")]])
                ]
                print(code(samples.first()))
                temperatures(tensor([[1.25, 2.5]])).sum()
            }
        """
        result = check(Parser(source).program())
        self.assertEqual(str(result.results["temperatures"]), "Tensor[Float32, 1, 2]")
        for release in (False, True):
            image = compile_source(source, release=release)
            self.assertEqual(run(image.code), (0, b"ok\n3.75\n", b""))
            if APPLE_SILICON:
                self.assertEqual(native(image.binary), (0, b"ok\n3.75\n", b""))

    def test_fixed_shape_is_checked_for_runtime_values(self):
        self.program("""
            let dims = [1].push(2)
            let m: Tensor[Float16, 1, 2] = reshape([1, 2], dims)
            m.sum()
        """, "3.0")
        self.program("let x: Tensor[Int, 2, 1] = tensor([[1, 2]]); x.len()", b"shape")
        self.program("""
            var x: Tensor[Bool, 1] = tensor([true])
            x = tensor([false, true])
            x.len()
        """, b"shape")
        self.program("n(tensor([1, 2]))", b"shape",
                     "fn n(x: Tensor[Int, 2, 1]) { x.len() }")

    def test_context_reaches_empty_and_mixed_literals(self):
        self.program("let x: Tensor[String, 0] = tensor([]); x.len()", "0")
        self.program("let x: Tensor[Bool, 2, 0] = tensor([[], []]); x.rank()", "2")
        self.program("let x: Tensor[Float32, 1, 2] = tensor([[1, 2.5]]); x.sum()", "3.5")
        self.program("let x: Tensor[Float16, 2] = reshape([1, 2.5], 2); x.sum()", "3.5")
        self.program("tensor([1, 2.5, -3]).sum()", "0.5")
        self.program("tensor([2.5, -3, 1]).sum()", "0.5")
        self.program("let row = [3, 5]; let t: Tensor[Float32] = tensor([row]); t.sum()", "8.0")
        self.program("reshape([[1.25], [2.5]], 2).at(1).first()", "2.5")
        self.program("""
            let items: Tensor[Option[Int]] = tensor([None, Some(3)])
            match items.at(1) { Some(v) => v, None => 0 }
        """, "3")

    def test_scalar_and_arbitrary_rank_data(self):
        self.program("let x: Tensor[String] = tensor(\"ok\"); x.at()", "ok")
        self.program("""
            let x: Tensor[Bool, 2, 0, 2] = fill(false, 2, 0, 2)
            x.transpose().rank()
        """, "3")
        self.program("""
            let dims = [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1]
            let x = fill(42, dims)
            x.at(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
        """, "42")
        self.program("let x: Tensor = tensor([[3, 5]]); x.sum()", "8")
        self.program("let x: Tensor[List[Int], 2] = fill([3, 5], 2); x.at(1).sum()", "8")

    def test_scalar_conversions_and_dots(self):
        self.program("""
            let x: Float = 1.25
            let y: Float32 = 2.5e-1
            let z: Int64 = Int(x + y)
            print(z)
            1.5.Float16() + y
        """, "1\n1.75")
        self.program("1e3 + 0.25", "1000.25")
        self.program("Int(-4.99)", "-4")
        self.program("1 / 0.5", "2.0")
        self.program("0.5 / 0", b"zero")
        self.program("Float32(0.25) == Float16(0.25)", "true")
        self.program("let s: List[Float32] = [1, 2.5]; s.sum()", "3.5")
        self.program("let x: Tensor[Int8, 2] = tensor([1, 2]); x.Float32().sum()", "3.0")

    def test_optimizer_preserves_implicit_checks_and_promotions(self):
        self.program("let ignored: Int8 = 128; 1", b"numeric")
        self.program("let ignored = if false { Int8(1) } else { 500 }; 1", b"numeric")
        self.program("let a = Int8(127) + 0; a + Int8(1)", "128")
        self.program("let x: Tensor[UInt8, 2] = tensor([1, -1]); 1", b"numeric")

    def test_quantization_clamps_and_rounds_even(self):
        self.program("""
            let xs = tensor([-9999.0, -1.25, -0.75, 0.25, 0.75, 9999.0])
            let q: Tensor[Int8, 6] = xs.quantize(0.5, 1)
            for code in q.flatten() { print(code) }
            q.dequantize(0.5, 1).at(4)
        """, "-128\n-1\n-1\n1\n3\n127\n1.0")
        self.program("""
            let q = tensor([[-2, 0], [1, 3]]).quantize(0.25)
            print(q.shape().sum())
            q.dequantize(0.25).at(1, 1)
        """, "4\n3.0")
        self.program("tensor(1e300).quantize(1e-300, 127).at()", "127")
        self.program("tensor(-1e300).quantize(1e-300, -128).at()", "-128")
        self.program("fill(7, [0,2]).quantize(1).dequantize(1).rank()", "2")

    def test_quantization_parameters(self):
        for args in ["0", "-1", "0.0", "1, 128", "1, -129"]:
            self.program(f"tensor([1]).quantize({args}).at(0)", b"scale")
            self.program(f"Int8(tensor([1])).dequantize({args}).at(0)", b"scale")
        self.program("Int8(tensor([127])).dequantize(1e308).at(0)", b"numeric")

    def test_reject_invalid_types(self):
        for body in [
            "let x: Tensor[3, 2] = tensor(1); x.rank()",
            "let x: Tensor[Int, -1] = tensor(1); x.rank()",
            "let x: Tensor[Unit] = tensor(1); x.rank()",
            "let x: Tensor[Int, Int] = tensor(1); x.rank()",
            "let x: Tensor[Int, 3.5] = tensor(1); x.rank()",
            "let x: Tensor[Bool] = tensor([1]); x.len()",
            "let x: Tensor[Int] = tensor([1.5]); x.len()",
            "let xs = tensor([1.5]); let x: Tensor[Int] = xs; x.len()",
            "tensor([true]).sum()", 'tensor(["tea"]).add(tensor(["milk"])).len()',
            "tensor([false]).quantize(1).len()", "tensor([0]).dequantize(1).len()",
            "tensor([1]).quantize(1, 0.5).len()", "tensor([1]).at([true])",
            "let n: Int = 1.5; n", "1.5 % 1", "2.0 and 3.0",
            "1e99999", "{2.0: 5}.len()", "set([0.5]).len()",
            "fill(print(1), [2]).rank()", 'Int("bad")', "tensor().rank()",
        ]:
            for release in (False, True):
                with self.subTest(body=body, release=release), self.assertRaises(CompileError):
                    compile_source("fn main() { " + body + " }", release=release)
