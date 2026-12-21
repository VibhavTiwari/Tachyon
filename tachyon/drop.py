"""Deterministic destruction of immutable values on Apple Silicon.

The compiler moves new values into owner slots. Duplicating a shared owner
requires a retain. Replacing a slot or leaving its scope requires a drop.
Only a value losing its last owner releases children. No roots are scanned.
The language cannot build cycles because published aggregates are immutable.

The allocator reserves four words before each payload:

    -32   owner count, initially 1
    -24   child layout (below), initially LEAF
    -16   borrowed view's owner or address of static field table
     -8   work-list link, used only after the last owner is gone

Each field table contains a count followed by byte offsets from the data
pointer. Inline integers, tags, static text and unused slots are excluded.
"""

from .arm64 import Assembler

LEAF, SEQUENCE, MAP, VIEW, FIELDS = range(5)
ZR = SP = 31
LR = 30
FLOOR = 28
PENDING = 19


def _increment(a, pointer):
    """Preserve all registers except x16 and x17."""
    a.sub_imm(16, pointer, 32)
    a.ldr(17, 16)
    a.add_imm(17, 17, 1)
    a.cmp(17, ZR)
    a.b_cond("eq", "err_overflow")
    a.str(17, 16)


def _decrement(a, pointer, still_owned):
    """Fall through only for the owner responsible for destruction."""
    a.sub_imm(16, pointer, 32)
    a.ldr(17, 16)
    a.cmp(17, ZR)
    a.b_cond("eq", "err_overflow")
    a.sub_imm(17, 17, 1)
    a.str(17, 16)
    a.cmp(17, ZR)
    a.b_cond("ne", still_owned)


def _children(a, prefix, *, adopt):
    """Visit owned children of x0. On release, queue final drops in x19."""
    a.sub_imm(1, 0, 32)
    a.ldr(2, 1, 8)
    a.cmp(2, ZR)
    a.b_cond("eq", prefix + "done")
    a.mov_imm(5, VIEW)
    a.cmp(2, 5)
    a.b_cond("eq", prefix + "view")
    a.b_cond("hi", prefix + "fields")

    # The length counts items for a sequence and key/value pairs for a map.
    # Map keys are scalar. Only the second word of a pair may be owned.
    a.ldr(3, 0)
    a.ldr(4, 0, 8)
    a.mov_imm(5, 8)
    a.mov_imm(6, MAP)
    a.cmp(2, 6)
    a.b_cond("ne", prefix + "run")
    a.add_imm(4, 4, 8)
    a.mov_imm(5, 16)
    a.b(prefix + "run")

    # A view owns the backing object once, regardless of its item count.
    a.label(prefix + "view")
    a.mov_imm(3, 1)
    a.add_imm(4, 1, 16)
    a.mov_imm(5, 8)
    a.b(prefix + "run")

    # Mixed records, tuples and enum payloads use a static offset table.
    # A zero stride signals that each position comes from that table.
    a.label(prefix + "fields")
    a.ldr(4, 0, 8)
    a.mov_imm(5, 0)
    a.ldr(6, 1, 16)
    a.ldr(3, 6)

    a.label(prefix + "run")
    a.cmp(3, ZR)
    a.b_cond("eq", prefix + "done")
    a.label(prefix + "each")
    a.cmp(5, ZR)
    a.b_cond("eq", prefix + "offset")
    a.ldr(7, 4)
    a.add(4, 4, 5)
    a.b(prefix + "visit")
    a.label(prefix + "offset")
    a.add_imm(6, 6, 8)
    a.ldr(8, 6)
    a.add(8, 4, 8)
    a.ldr(7, 8)
    a.label(prefix + "visit")
    a.cmp(7, ZR)
    a.b_cond("eq", prefix + "next")
    if adopt:
        _increment(a, 7)
    else:
        _decrement(a, 7, prefix + "next")
        # Dead nodes supply their own list links. No allocation or
        # recursive calls are needed, even if a value is deeply nested.
        a.str(PENDING, 16, 24)
        a.mov(PENDING, 7)
    a.label(prefix + "next")
    a.sub_imm(3, 3, 1)
    a.cmp(3, ZR)
    a.b_cond("ne", prefix + "each")
    a.label(prefix + "done")


def emit_drop(a: Assembler) -> None:
    """Emit rt_retain(x0), rt_adopt(x0) and rt_drop(x0)."""
    a.label("rt_retain")
    a.cmp(0, ZR)
    a.b_cond("eq", ".retain.done")
    _increment(a, 0)
    a.label(".retain.done")
    a.ret()

    # Called once on a fresh shallow copy. Retain the copied children
    # before dropping the input values from which the words were copied.
    a.label("rt_adopt")
    a.cmp(0, ZR)
    a.b_cond("eq", ".adopt.done")
    _children(a, ".adopt.", adopt=True)
    a.ret()

    a.label("rt_drop")
    a.cmp(0, ZR)
    a.b_cond("eq", ".drop.return")
    _decrement(a, 0, ".drop.return")
    a.ldr(17, 16, 8)
    a.cmp(17, ZR)
    a.b_cond("eq", "rt_free")
    a.sub_imm(16, SP, 16)
    a.cmp(16, FLOOR)
    a.b_cond("lo", "err_stack")
    a.stp_pre(PENDING, LR, SP, -16)
    a.mov_imm(PENDING, 0)
    a.label(".drop.process")
    _children(a, ".drop.", adopt=False)
    a.cmp(PENDING, ZR)
    a.b_cond("eq", ".drop.final")
    a.bl("rt_free")
    a.mov(0, PENDING)
    a.sub_imm(16, PENDING, 8)
    a.ldr(PENDING, 16)
    a.b(".drop.process")
    a.label(".drop.final")
    a.ldp_post(PENDING, LR, SP, 16)
    a.b("rt_free")
    a.label(".drop.return")
    a.ret()
