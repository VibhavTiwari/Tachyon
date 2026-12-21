"""Dense row-major tensor kernels emitted directly as A64 instructions.

The common sequence prefix is the number of elements and a data pointer.
Next come the rank and its dimension sizes. An owned tensor includes one
word per cell after the shape. Views keep their source alive via the same
ownership code as slices. Cell types are statically known. Only arithmetic
and numeric conversions need runtime information about their precision.

Arguments and results follow the ordinary native calling convention. The
outer routines save their return address in x15, allocation helpers in x14.
The allocator and numeric helpers preserve x1..x15.
"""

from .arm64 import Assembler


TENSOR_LABELS = frozenset({
    "rt_tensor", "rt_reshape", "rt_fill", "rt_flatten", "rt_shape", "rt_rank",
    "rt_dim", "rt_rows", "rt_cols", "rt_at", "rt_tensor_require", "rt_permute",
    "rt_transpose", "rt_tensor_add", "rt_tensor_sum", "rt_tensor_cast", "rt_matmul",
})
ZR, SP, LR = 31, 31, 30


def _product(a, out, left, right, error):
    """The high word of a valid signed product repeats the low word's sign."""
    a.smulh(16, left, right)
    a.mul(out, left, right)
    a.asr(17, out, 63)
    a.cmp(16, 17)
    a.b_cond("ne", error)


def _if_zero(a, value, target):
    a.cmp(value, ZR)
    a.b_cond("eq", target)


def _repeat(a, counter, label):
    a.sub_imm(counter, counter, 1)
    a.cmp(counter, ZR)
    a.b_cond("ne", label)


def _allocators(a):
    """x1 count, x2 rank. Result x0 owner, x4 first element.

    .blank leaves the axes for its caller. .copy reads axes from x3.
    .view takes its data address from x4. .permute reserves another
    rank-sized scratch area after the cells for the source byte strides.
    """
    for mode in ("blank", "copy", "view", "permute"):
        a.label(".tensor." + mode)
        a.mov(14, LR)
        a.mov_imm(16, ((1 << 63) - 1 - 24) // 8)
        a.cmp(2, 16)
        a.b_cond("hi", "err_arena")
        a.sub(16, 16, 2)
        if mode == "permute":
            a.cmp(2, 16)
            a.b_cond("hi", "err_arena")
            a.sub(16, 16, 2)
            a.add(0, 2, 2)
        else:
            a.mov(0, 2)
        if mode != "view":
            a.cmp(1, 16)
            a.b_cond("hi", "err_arena")
            a.add(0, 0, 1)
        a.mov_imm(17, 8)
        a.mul(0, 0, 17)
        a.add_imm(0, 0, 24)
        a.bl("rt_alloc")
        a.mov(LR, 14)
        a.str(1, 0)
        a.str(2, 0, 16)
        a.add_imm(16, 0, 24)
        if mode != "view":
            a.mov_imm(17, 8)
            a.mul(4, 2, 17)
            a.add(4, 16, 4)
        a.str(4, 0, 8)
        if mode in ("view", "copy"):
            loop = ".tensor." + mode + "_axis"
            a.mov(17, 2)
            _if_zero(a, 17, loop + "_end")
            a.label(loop)
            a.ldr(14, 3)
            a.str(14, 16)
            a.add_imm(3, 3, 8)
            a.add_imm(16, 16, 8)
            _repeat(a, 17, loop)
            a.label(loop + "_end")
        a.ret()


def _nested(a):
    """Convert a tree of equally sized lists into one contiguous tensor."""
    a.label("rt_tensor")  # x0 nested sequence, x1 number of list levels
    a.mov(15, LR)
    a.mov(5, 0)
    a.mov(2, 1)
    a.mov(6, 2)
    a.mov_imm(1, 1)
    a.cmp(6, ZR)
    a.b_cond("le", "err_shape")  # scalar constructors use fill(value, [])

    # Infer the shape from the first path before allocating. Only the
    # innermost list may be empty here. Other empty shapes use reshape.
    a.label(".nested.infer")
    a.ldr(7, 0)
    _product(a, 1, 1, 7, "err_shape")
    a.sub_imm(6, 6, 1)
    _if_zero(a, 6, ".nested.reserve")
    _if_zero(a, 7, "err_shape")
    a.ldr(0, 0, 8)
    a.ldr(0, 0)
    a.b(".nested.infer")
    a.label(".nested.reserve")
    a.bl(".tensor.blank")
    a.add_imm(3, 0, 24)
    a.mov(6, 2)
    a.mov(7, 5)
    a.label(".nested.axes")
    a.ldr(8, 7)
    a.str(8, 3)
    a.sub_imm(6, 6, 1)
    _if_zero(a, 6, ".nested.start")
    a.add_imm(3, 3, 8)
    a.ldr(7, 7, 8)
    a.ldr(7, 7)
    a.b(".nested.axes")

    # Iterative DFS. One checked pair on the call stack per open parent
    # holds its remaining count and cursor. x3 points to the corresponding
    # expected length. Validate every list before reading any of its items.
    a.label(".nested.start")
    a.mov(11, 3)  # address of last dimension
    a.add_imm(3, 0, 24)
    a.mov(7, 5)
    a.label(".nested.enter")
    a.ldr(8, 7)
    a.ldr(10, 3)
    a.cmp(8, 10)
    a.b_cond("ne", "err_shape")
    a.ldr(9, 7, 8)
    _if_zero(a, 8, ".nested.up")
    a.cmp(3, 11)
    a.b_cond("eq", ".nested.cells")
    a.label(".nested.down")
    a.sub_imm(10, SP, 16)
    a.cmp(10, 28)
    a.b_cond("lo", "err_stack")
    a.ldr(7, 9)
    a.add_imm(9, 9, 8)
    a.sub_imm(8, 8, 1)
    a.stp_pre(8, 9, SP, -16)
    a.add_imm(3, 3, 8)
    a.b(".nested.enter")
    a.label(".nested.cells")
    a.ldr(10, 9)
    a.str(10, 4)
    a.add_imm(9, 9, 8)
    a.add_imm(4, 4, 8)
    _repeat(a, 8, ".nested.cells")
    a.label(".nested.up")
    a.add_imm(10, 0, 24)
    a.cmp(3, 10)
    a.b_cond("eq", ".nested.done")
    a.ldp_post(8, 9, SP, 16)
    a.sub_imm(3, 3, 8)
    _if_zero(a, 8, ".nested.up")
    a.b(".nested.down")
    a.label(".nested.done")
    a.mov(LR, 15)
    a.ret()


def _constructors(a):
    # Both constructors take a list of dimensions. Rank zero has a single
    # value, the empty product. Negative dimensions always fail.
    for mode in ("reshape", "fill"):
        label = ".tensor." + mode
        a.label("rt_" + mode)
        a.mov(15, LR)
        a.mov(5, 0)
        a.ldr(2, 1)
        a.ldr(3, 1, 8)
        a.mov_imm(1, 1)
        a.mov(6, 2)
        a.mov(7, 3)
        _if_zero(a, 6, label + "_alloc")
        a.label(label + "_count")
        a.ldr(8, 7)
        a.cmp(8, ZR)
        a.b_cond("lt", "err_shape")
        _product(a, 1, 1, 8, "err_shape")
        a.add_imm(7, 7, 8)
        _repeat(a, 6, label + "_count")
        a.label(label + "_alloc")
        if mode == "reshape":
            a.ldr(6, 5)
            a.cmp(1, 6)
            a.b_cond("ne", "err_shape")
            a.ldr(4, 5, 8)
            a.bl(".tensor.view")
        else:
            a.bl(".tensor.copy")
            _if_zero(a, 1, label + "_done")
            a.label(label + "_store")
            a.str(5, 4)
            a.add_imm(4, 4, 8)
            _repeat(a, 1, label + "_store")
            a.label(label + "_done")
        a.mov(LR, 15)
        a.ret()

    a.label("rt_flatten")
    a.ldr(1, 0)
    a.ldr(4, 0, 8)
    a.mov_imm(2, 0)
    a.b(".tensor.view")  # rank-zero header is also the standard list prefix

    a.label("rt_shape")
    a.mov(15, LR)
    a.ldr(1, 0, 16)
    a.mov_imm(2, 0)
    a.add_imm(3, 0, 24)
    a.bl(".tensor.blank")
    _if_zero(a, 1, ".shape.done")
    a.label(".shape.copy")
    a.ldr(5, 3)
    a.str(5, 4)
    a.add_imm(3, 3, 8)
    a.add_imm(4, 4, 8)
    _repeat(a, 1, ".shape.copy")
    a.label(".shape.done")
    a.mov(LR, 15)
    a.ret()


def _rank_two(a, reg):
    a.ldr(16, reg, 16)
    a.mov_imm(17, 2)
    a.cmp(16, 17)
    a.b_cond("ne", "err_shape")


def _same_shape(a, other_is_list):
    """Check rank and all axes. Keep x0..x2 available for the caller."""
    a.ldr(3, 0, 16)
    a.ldr(4, 1, 0 if other_is_list else 16)
    a.cmp(3, 4)
    a.b_cond("ne", "err_shape")
    a.add_imm(5, 0, 24)
    if other_is_list:
        a.ldr(6, 1, 8)
    else:
        a.add_imm(6, 1, 24)
    label = ".shape.require" if other_is_list else ".shape.add"
    _if_zero(a, 3, label + "_done")
    a.label(label)
    a.ldr(7, 5)
    a.ldr(8, 6)
    a.cmp(7, 8)
    a.b_cond("ne", "err_shape")
    a.add_imm(5, 5, 8)
    a.add_imm(6, 6, 8)
    _repeat(a, 3, label)
    a.label(label + "_done")


def _access(a):
    a.label("rt_tensor_require")
    _same_shape(a, True)
    a.ret()

    a.label("rt_rank")
    a.ldr(0, 0, 16)
    a.ret()

    for name, offset in (("rows", 24), ("cols", 32)):
        a.label("rt_" + name)
        _rank_two(a, 0)
        a.ldr(0, 0, offset)
        a.ret()

    a.label("rt_dim")
    a.ldr(2, 0, 16)
    a.cmp(1, 2)
    a.b_cond("hs", "err_bounds")
    a.mov_imm(3, 8)
    a.mul(3, 1, 3)
    a.add(0, 0, 3)
    a.ldr(0, 0, 24)
    a.ret()

    # Each validated coordinate extends the preceding row-major offset
    # by one axis. The constructor already checked the product of axes.
    a.label("rt_at")
    a.ldr(2, 0, 16)
    a.ldr(3, 1)
    a.cmp(2, 3)
    a.b_cond("ne", "err_shape")
    a.ldr(3, 1, 8)
    a.add_imm(4, 0, 24)
    a.mov_imm(5, 0)
    _if_zero(a, 2, ".tensor.read")
    a.label(".tensor.index")
    a.ldr(6, 3)
    a.ldr(7, 4)
    a.cmp(6, 7)
    a.b_cond("hs", "err_bounds")
    a.mul(5, 5, 7)
    a.add(5, 5, 6)
    a.add_imm(3, 3, 8)
    a.add_imm(4, 4, 8)
    _repeat(a, 2, ".tensor.index")
    a.label(".tensor.read")
    a.mov_imm(6, 8)
    a.mul(5, 5, 6)
    a.ldr(0, 0, 8)
    a.add(0, 0, 5)
    a.ldr(0, 0)
    a.ret()


def _permute(a):
    # A missing axis-order list means reverse the axes (transpose).
    a.label("rt_transpose")
    a.mov_imm(7, 0)
    a.b(".permute.begin")
    a.label("rt_permute")
    a.ldr(3, 1)
    a.ldr(4, 0, 16)
    a.cmp(3, 4)
    a.b_cond("ne", "err_shape")
    a.ldr(7, 1, 8)
    a.label(".permute.begin")
    a.mov(15, LR)
    a.ldr(1, 0)
    a.ldr(2, 0, 16)
    a.add_imm(5, 0, 24)
    a.ldr(6, 0, 8)
    a.bl(".tensor.permute")
    a.add_imm(3, 0, 24)  # output dims
    a.mov_imm(14, 8)
    a.mul(13, 1, 14)
    a.add(13, 4, 13)  # scratch strides after the last value
    a.mov(8, 2)
    a.mov_imm(10, 8)
    _if_zero(a, 8, ".permute.copy")
    a.label(".permute.axis")
    a.sub_imm(8, 8, 1)
    # Find each source axis in the requested order. Exactly rank entries
    # containing each axis at least once implies a valid permutation.
    a.mov_imm(11, 0)
    a.sub(9, 2, 8)
    a.sub_imm(9, 9, 1)
    _if_zero(a, 7, ".permute.reverse")
    a.label(".permute.find")
    a.add(12, 7, 11)
    a.ldr(12, 12)
    a.cmp(12, 8)
    a.b_cond("eq", ".permute.write")
    a.add_imm(11, 11, 8)
    a.mul(12, 2, 14)
    a.cmp(11, 12)
    a.b_cond("lo", ".permute.find")
    a.b("err_shape")
    a.label(".permute.reverse")
    a.mul(11, 9, 14)
    a.label(".permute.write")
    a.mul(12, 8, 14)
    a.add(12, 5, 12)
    a.ldr(12, 12)
    a.add(9, 3, 11)
    a.str(12, 9)
    a.add(9, 13, 11)
    a.str(10, 9)
    a.mul(10, 10, 12)
    a.cmp(8, ZR)
    a.b_cond("ne", ".permute.axis")

    # Decode each output position from the innermost dimension out.
    # Multiplying by the corresponding source strides gives its address.
    a.label(".permute.copy")
    _if_zero(a, 1, ".permute.done")
    a.mov_imm(8, 0)
    a.label(".permute.cell")
    a.mul(9, 2, 14)
    a.mov(10, 8)
    a.mov(11, 6)
    _if_zero(a, 9, ".permute.store")
    a.label(".permute.decode")
    a.sub_imm(9, 9, 8)
    a.add(12, 3, 9)
    a.ldr(12, 12)
    a.udiv(16, 10, 12)
    a.msub(17, 16, 12, 10)
    a.mov(10, 16)
    a.add(12, 13, 9)
    a.ldr(12, 12)
    a.mul(17, 17, 12)
    a.add(11, 11, 17)
    a.cmp(9, ZR)
    a.b_cond("ne", ".permute.decode")
    a.label(".permute.store")
    a.ldr(12, 11)
    a.str(12, 4)
    a.add_imm(4, 4, 8)
    a.add_imm(8, 8, 1)
    a.cmp(8, 1)
    a.b_cond("lo", ".permute.cell")
    a.label(".permute.done")
    a.mov(LR, 15)
    a.ret()


def _sum(a):
    a.label("rt_tensor_sum")
    a.mov(15, LR)
    a.mov(2, 1)
    a.ldr(3, 0)
    a.ldr(4, 0, 8)
    a.mov_imm(0, 0)
    _if_zero(a, 3, ".tensor.sum_done")
    a.label(".tensor.sum_loop")
    a.ldr(1, 4)
    a.bl("rt_num_add")
    a.add_imm(4, 4, 8)
    _repeat(a, 3, ".tensor.sum_loop")
    a.label(".tensor.sum_done")
    a.mov(LR, 15)
    a.ret()


def _elementwise(a):
    for mode in ("add", "cast"):
        label = ".tensor." + mode
        a.label("rt_tensor_" + mode)
        a.mov(15, LR)
        if mode == "add":
            _same_shape(a, False)
            a.ldr(5, 1, 8)
        else:
            a.mov(5, 1)   # source dtype
        a.mov(6, 2)       # result dtype
        a.ldr(7, 0, 8)
        a.ldr(1, 0)
        a.ldr(2, 0, 16)
        a.add_imm(3, 0, 24)
        a.bl(".tensor.copy")
        a.mov(8, 1)       # remaining cells
        a.mov(2, 6)
        a.mov(9, 0)
        _if_zero(a, 8, label + "_done")
        a.label(label + "_loop")
        a.ldr(0, 7)
        if mode == "add":
            a.ldr(1, 5)
            a.add_imm(5, 5, 8)
        else:
            a.mov(1, 5)
        a.bl("rt_num_" + mode)
        a.str(0, 4)
        a.add_imm(7, 7, 8)
        a.add_imm(4, 4, 8)
        _repeat(a, 8, label + "_loop")
        a.label(label + "_done")
        a.mov(0, 9)
        a.mov(LR, 15)
        a.ret()


def _matmul(a):
    """A[m,k] @ B[k,n]. A zero inner dimension yields m*n zeros."""
    a.label("rt_matmul")
    a.mov(15, LR)
    _rank_two(a, 0)
    _rank_two(a, 1)
    a.ldr(3, 0, 24)    # m
    a.ldr(4, 1, 32)    # n
    a.ldr(7, 0, 32)    # k
    a.ldr(8, 1, 24)
    a.cmp(8, 7)
    a.b_cond("ne", "err_shape")
    a.ldr(5, 0, 8)
    a.ldr(6, 1, 8)
    a.mov(8, 2)
    _product(a, 1, 3, 4, "err_shape")
    a.mov_imm(2, 2)
    a.mov(9, 4)
    a.bl(".tensor.blank")
    a.str(3, 0, 24)
    a.str(9, 0, 32)
    a.mov(14, 4)       # destination cursor
    a.mov_imm(4, 8)
    a.mul(4, 4, 9)     # B row stride
    a.mov(3, 1)        # remaining output cells
    a.mov(2, 8)
    a.mov_imm(8, 0)    # column displacement
    a.mov(13, 0)       # result owner
    _if_zero(a, 3, ".matmul.done")

    # A column times a row needs one multiplication per result, with no
    # accumulation or repeated setup of the inner dot-product loop.
    a.cmp(2, ZR)
    a.b_cond("ne", ".matmul.cell")
    a.mov_imm(9, 1)
    a.cmp(7, 9)
    a.b_cond("ne", ".matmul.cell")
    a.add(12, 6, 4)
    a.label(".matmul.outer_row")
    a.ldr(9, 5)
    a.add_imm(5, 5, 8)
    a.mov(8, 6)
    a.label(".matmul.outer_col")
    a.ldr(10, 8)
    _product(a, 11, 9, 10, "err_overflow")
    a.str(11, 14)
    a.add_imm(8, 8, 8)
    a.add_imm(14, 14, 8)
    a.sub_imm(3, 3, 1)
    a.cmp(8, 12)
    a.b_cond("ne", ".matmul.outer_col")
    a.cmp(3, ZR)
    a.b_cond("ne", ".matmul.outer_row")
    a.b(".matmul.done")

    a.label(".matmul.cell")
    a.add(9, 6, 8)
    a.mov(10, 5)
    a.mov(11, 7)
    a.mov_imm(12, 0)
    _if_zero(a, 11, ".matmul.store")
    _if_zero(a, 2, ".matmul.int")
    a.label(".matmul.numeric")
    a.ldr(0, 10)
    a.ldr(1, 9)
    a.bl("rt_num_mul")
    a.mov(1, 12)
    a.bl("rt_num_add")
    a.mov(12, 0)
    a.add_imm(10, 10, 8)
    a.add(9, 9, 4)
    _repeat(a, 11, ".matmul.numeric")
    a.b(".matmul.store")

    # Common signed 64-bit path avoids two dtype dispatches per pair.
    a.label(".matmul.int")
    a.ldr(0, 10)
    a.ldr(1, 9)
    _product(a, 0, 0, 1, "err_overflow")
    a.adds(12, 12, 0)
    a.b_cond("vs", "err_overflow")
    a.add_imm(10, 10, 8)
    a.add(9, 9, 4)
    _repeat(a, 11, ".matmul.int")

    a.label(".matmul.store")
    a.str(12, 14)
    a.add_imm(14, 14, 8)
    a.add_imm(8, 8, 8)
    a.cmp(8, 4)
    a.b_cond("ne", ".matmul.next")
    a.mov_imm(8, 0)
    a.mov(5, 10)
    a.label(".matmul.next")
    _repeat(a, 3, ".matmul.cell")
    a.label(".matmul.done")
    a.mov(0, 13)
    a.mov(LR, 15)
    a.ret()


def emit_tensors(a: Assembler) -> None:
    """Require the native allocator, runtime error labels and numeric kernels."""
    _allocators(a)
    _nested(a)
    _constructors(a)
    _access(a)
    _permute(a)
    _elementwise(a)
    _sum(a)
    _matmul(a)
