"""Native ARM64 kernels for immutable, dense, two-dimensional integer tensors.

The header holds an element count, a pointer to row-major data, and a column
count. Constructors establish positive dimensions with rows * cols == length.
No element or address calculation depends on Python at execution time.
"""

from .arm64 import Assembler


def _product(a, out, left, right, error):
    """A signed product fits in one word iff its high bits repeat its sign."""
    a.smulh(16, left, right)
    a.mul(out, left, right)
    a.asr(17, out, 63)
    a.cmp(16, 17)
    a.b_cond("ne", error)


def _require_positive(a, reg):
    a.cmp(reg, 31)
    a.b_cond("le", "err_shape")


def _repeat(a, counter, label):
    """Loop over a strictly positive count."""
    a.sub_imm(counter, counter, 1)
    a.cmp(counter, 31)
    a.b_cond("ne", label)


def _allocate(a):
    # The leaf allocator preserves x14. Keep the return address there so
    # a tensor allocation never pushes beyond the caller's stack guard.
    a.mov(14, 30)
    a.bl("rt_alloc")
    a.mov(30, 14)


def _matrix(a):
    """x1 length, x2 columns. Return header x0, write cursor x14, word size x15."""
    # Check the byte count before including the header and calling the allocator.
    a.mov_imm(15, 8)
    _product(a, 0, 1, 15, "err_arena")
    a.mov_imm(16, 24)
    a.adds(0, 0, 16)
    a.b_cond("vs", "err_arena")
    _allocate(a)
    a.add_imm(14, 0, 24)
    a.str(1, 0)
    a.str(14, 0, 8)
    a.str(2, 0, 16)


def _constructors(a):
    # Validate every row before allocating the dense output.
    a.label("rt_tensor")
    a.ldr(3, 0)
    _require_positive(a, 3)
    a.ldr(4, 0, 8)
    a.ldr(5, 4)
    a.ldr(2, 5)
    _require_positive(a, 2)
    a.mov(6, 3)
    a.mov(7, 4)
    a.label(".tensor.check_rows")
    a.ldr(5, 7)
    a.ldr(8, 5)
    a.cmp(8, 2)
    a.b_cond("ne", "err_shape")
    a.add_imm(7, 7, 8)
    _repeat(a, 6, ".tensor.check_rows")
    _product(a, 1, 2, 3, "err_shape")
    _matrix(a)
    a.label(".tensor.row")
    a.ldr(5, 4)
    a.ldr(5, 5, 8)
    a.mov(6, 2)
    a.label(".tensor.copy")
    a.ldr(7, 5)
    a.str(7, 14)
    a.add_imm(5, 5, 8)
    a.add_imm(14, 14, 8)
    _repeat(a, 6, ".tensor.copy")
    a.add_imm(4, 4, 8)
    _repeat(a, 3, ".tensor.row")
    a.ret()

    # Both view operations only allocate a header. The underlying words are
    # immutable and stay alive for the duration of the program.
    a.label("rt_reshape")
    _require_positive(a, 1)
    _require_positive(a, 2)
    _product(a, 3, 1, 2, "err_shape")
    a.ldr(1, 0)
    a.cmp(1, 3)
    a.b_cond("ne", "err_shape")
    a.b(".tensor.view")
    a.label("rt_flatten")
    a.ldr(1, 0)
    a.mov_imm(2, 0)
    a.label(".tensor.view")
    a.ldr(3, 0, 8)
    a.mov_imm(0, 24)
    _allocate(a)
    a.str(1, 0)
    a.str(3, 0, 8)
    a.str(2, 0, 16)
    a.ret()


def _access(a):
    a.label("rt_rows")
    a.ldr(1, 0, 16)
    a.ldr(0, 0)
    a.udiv(0, 0, 1)
    a.ret()

    a.label("rt_cols")
    a.ldr(0, 0, 16)
    a.ret()

    a.label("rt_at")
    a.ldr(3, 0, 16)
    a.ldr(4, 0)
    a.udiv(4, 4, 3)
    # Unsigned comparisons also reject negative indices.
    a.cmp(1, 4)
    a.b_cond("hs", "err_bounds")
    a.cmp(2, 3)
    a.b_cond("hs", "err_bounds")
    a.mul(1, 1, 3)
    a.add(1, 1, 2)
    a.mov_imm(4, 8)
    a.mul(1, 1, 4)
    a.ldr(0, 0, 8)
    a.add(0, 0, 1)
    a.ldr(0, 0)
    a.ret()


def _transpose(a):
    a.label("rt_transpose")
    a.ldr(1, 0)
    a.ldr(3, 0, 16)
    a.udiv(2, 1, 3)
    a.ldr(4, 0, 8)
    _matrix(a)
    # Copy one old column into each new row. x15 is the old row stride.
    a.mul(15, 3, 15)
    a.label(".transpose.column")
    a.mov(5, 4)
    a.mov(6, 2)
    a.label(".transpose.copy")
    a.ldr(7, 5)
    a.str(7, 14)
    a.add(5, 5, 15)
    a.add_imm(14, 14, 8)
    _repeat(a, 6, ".transpose.copy")
    a.add_imm(4, 4, 8)
    _repeat(a, 3, ".transpose.column")
    a.ret()


def _add(a):
    a.label("rt_tensor_add")
    a.ldr(3, 0, 8)
    a.ldr(4, 1, 8)
    a.ldr(5, 1)
    a.ldr(6, 1, 16)
    a.ldr(1, 0)
    a.ldr(2, 0, 16)
    a.cmp(5, 1)
    a.b_cond("ne", "err_shape")
    a.cmp(6, 2)
    a.b_cond("ne", "err_shape")
    _matrix(a)
    a.label(".tensor_add.next")
    a.ldr(5, 3)
    a.ldr(6, 4)
    a.adds(5, 5, 6)
    a.b_cond("vs", "err_overflow")
    a.str(5, 14)
    for cursor in (3, 4, 14):
        a.add_imm(cursor, cursor, 8)
    _repeat(a, 1, ".tensor_add.next")
    a.ret()


def _matmul(a):
    a.label("rt_matmul")
    # For A[m,k] and B[k,n], x4=m, x3=k, x2=n. Check k before reading
    # either payload. Reserve space for the result A @ B of shape [m,n].
    a.ldr(2, 1, 16)
    a.ldr(3, 0, 16)
    a.ldr(4, 0)
    a.udiv(4, 4, 3)
    a.ldr(5, 0, 8)
    a.ldr(6, 1, 8)
    a.ldr(7, 1)
    a.udiv(7, 7, 2)
    a.cmp(7, 3)
    a.b_cond("ne", "err_shape")
    _product(a, 1, 4, 2, "err_shape")
    _matrix(a)
    a.mul(15, 2, 15)  # B row stride in bytes

    a.label(".matmul.row")
    a.mov(7, 2)
    a.mov(8, 6)  # beginning of current column of B
    a.label(".matmul.column")
    a.mov(9, 5)  # traverse A across the row
    a.mov(10, 8)  # traverse B down the column
    a.mov(11, 3)
    a.mov_imm(12, 0)
    a.label(".matmul.dot")
    a.ldr(13, 9)
    a.ldr(1, 10)
    _product(a, 13, 13, 1, "err_overflow")
    a.adds(12, 12, 13)
    a.b_cond("vs", "err_overflow")
    a.add_imm(9, 9, 8)
    a.add(10, 10, 15)
    _repeat(a, 11, ".matmul.dot")
    a.str(12, 14)
    a.add_imm(14, 14, 8)
    a.add_imm(8, 8, 8)
    _repeat(a, 7, ".matmul.column")
    a.mov(5, 9)  # the last dot product reached the next A row
    _repeat(a, 4, ".matmul.row")
    a.ret()


def emit_tensors(a: Assembler) -> None:
    """Emit all tensor routines, expecting the standard Tachyon runtime."""
    _constructors(a)
    _access(a)
    _transpose(a)
    _add(a)
    _matmul(a)
