"""Compare native tensor kernels with small, independently calculated answers."""

import unittest

from tachyon.compiler import compile_source
from tests.emulator import run
from tests.test_programs import APPLE_SILICON, native


class TensorTests(unittest.TestCase):
    def check_kernel(self, body, expected, *, max_steps=1_000_000, declarations=""):
        source = declarations + "\nfn main() {\n" + body + "\n}"
        for release in (False, True):
            with self.subTest(source=source, release=release):
                image = compile_source(source, release=release)
                stats = {}
                actual = run(image.code, max_steps=max_steps, symbols=image.symbols, stats=stats)
                if isinstance(expected, int):
                    self.assertEqual(actual, (0, f"{expected}\n".encode(), b""))
                    self.assertEqual(stats["live_objects"], 0, stats)
                    self.assertEqual(stats["allocations"], stats["frees"], stats)
                else:
                    status, output, message = actual
                    self.assertEqual((status, output), (1, b""))
                    self.assertIn(expected, message)
                if APPLE_SILICON:
                    self.assertEqual(native(image.binary), actual)

    def test_layout_and_views(self):
        self.check_kernel("""
            let a = tensor([[1, 2, 3], [4, 5, 6]])
            let b = a.transpose()
            1000 * rows(a) + 100 * a.cols() + 10 * b.rows() + cols(b)
        """, 2332)
        self.check_kernel("""
            let a = reshape([1, 2, 3, 4, 5, 6], 2, 3)
            let b = a.transpose().flatten()
            b.at(1) * 100 + b.at(3) * 10 + b.at(5)
        """, 456)
        self.check_kernel("""
            let a = tensor([[1, 2], [3, 4]])
            a.flatten().reshape(1, 4).at(0, 2) * 10 + a.at(0, 1)
        """, 32)

    def test_addition_and_immutability(self):
        self.check_kernel("""
            let a = tensor([[1, -2], [3, -4]])
            let b = tensor([[4, 2], [7, 3]])
            let c = a.add(b)
            a.at(1, 1) * 10 + c.at(1, 1)
        """, -41)
        self.check_kernel("tensor_add(tensor([[1]]), tensor([[-2]])).at(0, 0)", -1)

    def test_rectangular_matmul(self):
        self.check_kernel("""
            let a = tensor([[1, 2], [3, 4]])
            let b = tensor([[5], [6]])
            a.matmul(b).at(1, 0)
        """, 39)
        # Encode every output cell, catching swapped axes and stride errors.
        left = [[-1, 2, 3], [4, -5, 6]]
        right = [[2, 3, 0, -1], [-1, 4, 2, 1], [6, 0, 1, 2]]
        result = [sum(x * y for x, y in zip(row, col))
                  for row in left for col in zip(*right)]
        scalar = " + ".join(f"c.at({i // 4}, {i % 4}) * {101 ** i}" for i in range(8))
        self.check_kernel(
            f"let c = matmul(tensor({left}), tensor({right}))\n{scalar}",
            sum(x * 101 ** i for i, x in enumerate(result)),
        )

    def test_shape_checks(self):
        for expr in [
            "tensor([[1, 2], [3]]).rows()",
            "reshape([1, 2], 0, 2).cols()",
            "reshape([1, 2], -1, -2).rows()",
            "reshape([1, 2], 2, 2).rows()",
            # Low 64 bits of this product are 4. A wrapping check would pass.
            "reshape([1, 2, 3, 4], 4611686018427387905, 4).rows()",
            "tensor([[1, 2]]).matmul(tensor([[3, 4]])).rows()",
            "tensor([[1, 2]]).add(tensor([[1], [2]])).rows()",
        ]:
            self.check_kernel(expr, b"shape")

    def test_bounds_checked_on_both_axes(self):
        for r, c in [(-1, 0), (0, -1), (0, 2), (2, 0), (1 << 62, 1)]:
            self.check_kernel(f"tensor([[2, 3], [4, 5]]).at({r}, {c})", b"bounds")

    def test_outer_product_over_previous_stack_limit(self):
        # Access the final cell in a 405,000-byte output on the dynamic heap.
        self.check_kernel(
            f"let row = reshape({[1] * 225}, 1, 225)\n"
            "row.transpose().matmul(row).at(224, 224)", 1, max_steps=3_000_000,
        )

    def test_checked_products_and_accumulation(self):
        self.check_kernel(
            "tensor([[-9223372036854775808]]).matmul(tensor([[1]])).at(0, 0)",
            -(1 << 63),
        )
        for expr in [
            "tensor([[9223372036854775807]]).add(tensor([[1]]))",
            "tensor([[-9223372036854775808]]).matmul(tensor([[-1]]))",
            "tensor([[4611686018427387904, 4611686018427387904]]).matmul(tensor([[1], [1]]))",
        ]:
            self.check_kernel(expr + ".at(0, 0)", b"out of range")

    def test_scalar_vector_and_dynamic_axes(self):
        self.check_kernel("tensor(5).rank()", 0)
        self.check_kernel("tensor(5).add(tensor(8)).at()", 13)
        self.check_kernel("reshape([5], []).transpose().at([])", 5)
        self.check_kernel("tensor([5, 6, 7]).at(2)", 7)
        self.check_kernel("""
            let axes = [1, 2].push(3).push(2)
            let t = reshape([0,1,2,3,4,5,6,7,8,9,10,11], axes)
            let index = [0, 1, 2].push(1)
            t.rank() * 100 + t.shape().sum() * 10 + t.at(index)
        """, 491)
        self.check_kernel("""
            var dims = []
            var indices = []
            for n in 1 to 20 {
                dims = dims.push(1)
                indices = indices.push(0)
            }
            let t = fill(13, dims)
            t.rank() * 100 + t.at(indices)
        """, 2013)

    def test_nested_shapes_and_permutation(self):
        self.check_kernel("""
            let x = tensor([[[0,1,2],[3,4,5]], [[6,7,8],[9,10,11]]])
            let y = x.permute([1,2,0])
            let z = x.transpose()
            y.at(1, 2, 0) * 100 + z.at(0, 1, 1) * 10 + y.dim(1)
        """, 593)
        self.check_kernel("""
            let x = reshape([1,2,3,4,5,6,7,8], [2,2,2])
            let y = x.transpose().transpose()
            x.add(y).sum()
        """, 72)
        self.check_kernel("tensor([[[1]], [[2,3]]]).sum()", b"shape")
        self.check_kernel("tensor([[], [1]]).len()", b"shape")
        self.check_kernel("tensor([[[]], [[], []]]).len()", b"shape")
        self.check_kernel("tensor([1]).rows()", b"shape")
        self.check_kernel("tensor([1]).at(0, 0)", b"shape")
        self.check_kernel("tensor([1]).dim(-1)", b"bounds")
        self.check_kernel("tensor([1]).dim(1)", b"bounds")
        self.check_kernel("fill(1, [2,2,2]).permute([0,0,2]).len()", b"shape")
        self.check_kernel("fill(1, [2,2,2]).permute([-1,1,2]).len()", b"shape")
        self.check_kernel("fill(1, [2,2,2]).permute([0,2]).len()", b"shape")
        self.check_kernel("fill(1, [2,2,2]).add(fill(1, [4,2])).sum()", b"shape")

    def test_empty_dimensions(self):
        self.check_kernel("tensor([[], []]).shape().sum()", 2)
        self.check_kernel("reshape([], [2,0,3]).transpose().dim(0)", 3)
        self.check_kernel("fill(1, [2,0,3]).sum()", 0)
        self.check_kernel("fill(1, [2,0,3]).at(0,0,0)", b"bounds")
        self.check_kernel("fill(2, [2,0]).matmul(fill(3, [0,4])).at(1,3)", 0)
        self.check_kernel("fill(2, [2,3]).matmul(fill(3, [3,0])).len()", 0)
        self.check_kernel("fill(2, [0,3]).matmul(fill(3, [3,4])).len()", 0)
        self.check_kernel("fill(5, [0,-1]).len()", b"shape")

    def test_element_types_and_arithmetic(self):
        for dtype in ("Int8", "Int16", "Int32", "UInt8", "UInt16", "UInt32",
                      "Float64", "Float32", "Float16", "BFloat16", "Float8"):
            self.check_kernel(f"""
                let t = {dtype}(tensor([[[1, 2], [1, 2]]]))
                Int(t.add(t).at(0,1,1)) * 10 + Int(t.sum())
            """, 46)
        self.check_kernel("""
            let a = Float32(tensor([[1,2],[3,4]]))
            let b = Float32(tensor([[3],[4]]))
            Int(a.matmul(b).at(1,0))
        """, 25)
        self.check_kernel("Int(Int8(tensor([128])).at(0))", b"numeric")
        self.check_kernel("Int(UInt8(tensor([-1])).at(0))", b"numeric")
        self.check_kernel("Int(Int8(tensor([127, 1])).sum())", b"numeric")
        self.check_kernel('if tensor(["tea","milk"]).at(1) == "milk" { 1 } else { 0 }', 1)
        self.check_kernel("if fill(true, 2, 3, 4).at(1,2,3) { 8 } else { 0 }", 8)
        self.check_kernel("""
            let t = tensor([(1, "tea"), (2, "milk")])
            t.transpose().at(1)[0]
        """, 2)

    def test_shared_views_and_element_lifetimes(self):
        self.check_kernel("""
            let x = reshape([1,2,3,4,5,6], 3,2).reshape(6)
            let y = x.flatten().reshape(2,1,3)
            y.at(1,0,2) + x.at(2)
        """, 9)
        self.check_kernel("""
            let v = fill([10, 20], [2, 3]).transpose().flatten()
            let item = v.at(1)
            v.at(3).sum() + item.at(1)
        """, 50)

    def test_shape_annotations_and_custom_data(self):
        self.check_kernel("""
            let sales: Tensor[Sale, 2, 1] = tensor([
                [Sale(amounts: [1, 2])],
                [Sale(amounts: [4, 5])]
            ])
            sales.transpose().at(0, 1).amounts.sum()
        """, 9, declarations="type Sale { amounts: List[Int] }")
        self.check_kernel("""
            let t: Tensor[Cell, 3, 4, 2] = fill(Group([1,4]), [3,4,2])
            let values = t.permute([1, 2, 0]).reshape(24)
            match values.at(23) {
                Group(items) => items.sum(),
                Missing => -1
            }
        """, 5, declarations="enum Cell { Missing, Group(List[Int]) }")
        self.check_kernel("""
            let row: Tensor[Int, 1, 3] = reshape([1,2,3], [3,1])
            row.sum()
        """, b"shape")
        self.check_kernel("""
            let t: Tensor[Float32, 2, 2] = tensor([[1.5,2.5],[3.5,4.5]])
            Int(t.matmul(t).at(0,1))
        """, 15)
