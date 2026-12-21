"""Affine per-tensor Int8 quantization and dequantization on ARM64.

The result preserves the input shape. Scale and zero point are explicit
parameters, so a tensor of quantized codes remains an ordinary Tensor[Int8].
"""
from .arm64 import Assembler
from .numeric import DTYPE


QUANT_LABELS = frozenset({"rt_quantize", "rt_dequantize"})
ZR, LR = 31, 30


def _kernel(a, *, encode):
    # x0 tensor, x1 positive binary64 scale, x2 signed zero point,
    # x3 source dtype. All published operands are immutable.
    name = "quantize" if encode else "dequantize"
    prefix = "." + name
    a.label("rt_" + name)
    a.mov(15, LR)
    a.fmov_dx(0, 1)
    a.fmov_dx(1, ZR)
    a.fcmp(0, 1)
    a.b_cond("le", "err_quant")
    a.mov_imm(10, -128)
    a.mov_imm(11, 127)
    a.cmp(2, 10)
    a.b_cond("lt", "err_quant")
    a.cmp(2, 11)
    a.b_cond("gt", "err_quant")

    a.mov(6, 1)  # scale
    a.mov(7, 2)  # zero point
    a.mov(8, 3)  # input dtype
    a.ldr(5, 0, 8)  # input cursor
    a.ldr(1, 0)
    a.ldr(2, 0, 16)
    a.add_imm(3, 0, 24)
    a.bl(".tensor.copy")
    a.mov(9, 1)  # cells remaining
    a.mov(13, 0)  # output owner
    a.cmp(9, ZR)
    a.b_cond("eq", prefix + ".done")
    a.mov_imm(2, DTYPE["Float64"])
    if encode:
        a.mov(1, 8)
        # Clamp before adding the zero point. Even a saturated conversion
        # from a very large quotient must never wrap across the signed range.
        a.sub(10, 10, 7)
        a.sub(11, 11, 7)
    else:
        a.mov(1, 2)

    a.label(prefix + ".cell")
    a.ldr(0, 5)
    if encode:
        a.bl("rt_num_cast")
        a.fmov_dx(0, 0)
        a.fmov_dx(1, 6)
        a.fdiv(0, 0, 1)
        a.fcvtns(0, 0)  # nearest integer, halfway ties to even
        a.cmp(0, 10)
        a.b_cond("ge", prefix + ".floor")
        a.mov(0, 10)
        a.label(prefix + ".floor")
        a.cmp(0, 11)
        a.b_cond("le", prefix + ".ceiling")
        a.mov(0, 11)
        a.label(prefix + ".ceiling")
        a.add(0, 0, 7)
    else:
        a.sub(0, 0, 7)
        a.scvtf(0, 0)
        a.fmov_dx(1, 6)
        a.fmul(0, 0, 1)
        a.fmov_xd(0, 0)
        a.bl("rt_num_cast")  # reject nonfinite results as in scalar arithmetic
    a.str(0, 4)
    a.add_imm(4, 4, 8)
    a.add_imm(5, 5, 8)
    a.sub_imm(9, 9, 1)
    a.cmp(9, ZR)
    a.b_cond("ne", prefix + ".cell")
    a.label(prefix + ".done")
    a.mov(0, 13)
    a.mov(LR, 15)
    a.ret()


def emit_quantization(a: Assembler):
    _kernel(a, encode=True)
    _kernel(a, encode=False)
