"""Compare native tensor kernels with small, independently calculated answers."""

import unittest

from tachyon.compiler import compile_source
from tests.emulator import run
from tests.test_programs import APPLE_SILICON, native


class TensorTests(unittest.TestCase):
    def check_kernel(self, body, expected):
        source = "fn main() {\n" + body + "\n}"
        for release in (False, True):
            with self.subTest(source=source, release=release):
                image = compile_source(source, release=release)
                actual = run(image.code)
                if isinstance(expected, int):
                    self.assertEqual(actual, (0, f"{expected}\n".encode(), b""))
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

    def test_output_must_fit_the_arena(self):
        # Each input fits easily. Their outer product needs over 384 KiB.
        self.check_kernel(
            f"let row = reshape({[1] * 225}, 1, 225)\n"
            "row.transpose().matmul(row).rows()", b"storage",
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
