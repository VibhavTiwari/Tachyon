"""ARM64 collection operations on immutable, heap-allocated values.

A header contains three words: logical length, address of data, reserved (0).
A map entry spans two words (key then value). Bytes stores one unsigned byte
per item. Every other slot spans one word. Views share their source's storage
until their last owner releases it. These primitives write only fresh objects.

Inputs arrive in x0..x2 and results leave in x0. These routines use x3..x14
as scratch. rt_alloc rounds up the byte count in x0 and preserves
x1..x15. Lengths come from allocated objects or checked subranges, so scaling
them by the element width cannot overflow the address space.
"""

from .arm64 import Assembler


ZR = 31
BYTE = 1
WORD = 8
PAIR = 16
HEADER = 24


def _enter(a, saved_lr=13):
    # Keep the return address off the stack. The caller may be using the
    # last available frame. Only rt_heap_push nests two non-leaf routines.
    a.mov(saved_lr, 30)


def _leave(a, saved_lr=13):
    a.mov(30, saved_lr)
    a.ret()


def _alloc(a, width=WORD):
    """Allocate x3 entries and leave the new header in x0, data in x5."""
    if width == BYTE:
        a.add_imm(0, 3, HEADER)
    else:
        a.mov_imm(5, width)
        a.mul(0, 3, 5)
        a.add_imm(0, 0, HEADER)
    a.bl("rt_alloc")
    a.add_imm(5, 0, HEADER)
    a.str(3, 0)
    a.str(5, 0, 8)
    a.str(ZR, 0, 16)


def _index(a, width):
    """Advance the data pointer in x4 by the index in x1."""
    if width == BYTE:
        a.add(4, 4, 1)
    else:
        a.mov_imm(5, width)
        a.mul(5, 1, 5)
        a.add(4, 4, 5)


def _access(a, width):
    prefix, local, load = (("rt_byte_", ".byte.", a.ldrb) if width == BYTE
                           else ("rt_", ".seq.", a.ldr))

    a.label(prefix + "get_or")
    a.ldr(3, 0)
    a.cmp(1, 3)
    a.b_cond("cc", local + "read")  # unsigned < rejects negative indices too
    a.mov(0, 2)
    a.ret()

    a.label(prefix + "last")
    a.ldr(1, 0)
    a.sub_imm(1, 1, 1)  # unsigned index check below rejects an empty input
    a.label(prefix + "get")
    a.ldr(3, 0)
    a.cmp(1, 3)
    a.b_cond("cs", "err_bounds")
    a.label(local + "read")
    a.ldr(4, 0, 8)
    _index(a, width)
    load(0, 4)
    a.ret()

    # Dropping either end is just a slice. The same unsigned checks
    # also catch the underflow of len - 1 on an empty sequence.
    a.label(prefix + "pop")
    a.mov_imm(1, 0)
    a.ldr(2, 0)
    a.sub_imm(2, 2, 1)
    a.b(prefix + "slice")
    a.label(prefix + "pop_front")
    a.mov_imm(1, 1)
    a.ldr(2, 0)
    a.label(prefix + "slice")
    a.ldr(3, 0)
    a.cmp(2, 3)
    a.b_cond("hi", "err_bounds")
    a.cmp(1, 2)
    a.b_cond("hi", "err_bounds")
    a.sub(3, 2, 1)
    a.ldr(4, 0, 8)
    _index(a, width)
    _enter(a)
    a.mov_imm(0, HEADER)
    a.bl("rt_alloc")
    a.str(3, 0)
    a.str(4, 0, 8)
    a.str(ZR, 0, 16)
    _leave(a)

    a.label(prefix + "sum")
    a.ldr(3, 0)
    a.ldr(4, 0, 8)
    a.mov_imm(0, 0)
    a.label(local + "sum")
    a.cmp(3, ZR)
    a.b_cond("eq", local + "sum_done")
    load(5, 4)
    a.adds(0, 0, 5)
    a.b_cond("vs", "err_overflow")
    a.add_imm(4, 4, width)
    a.sub_imm(3, 3, 1)
    a.b(local + "sum")
    a.label(local + "sum_done")
    a.ret()


def _edits(a, width):
    if width == BYTE:
        prefix, local, load, store = "rt_byte_", ".byte.", a.ldrb, a.strb
    else:
        prefix, local, load, store = "rt_", ".seq.", a.ldr, a.str
    # Copy x6 items from x4 to x5 and advance both cursors. Clobbers x7.
    a.label(local + "copy")
    a.cmp(6, ZR)
    a.b_cond("eq", local + "copied")
    load(7, 4)
    store(7, 5)
    a.add_imm(4, 4, width)
    a.add_imm(5, 5, width)
    a.sub_imm(6, 6, 1)
    a.b(local + "copy")
    a.label(local + "copied")
    a.ret()

    for name, front in (("push", False), ("prepend", True)):
        a.label(prefix + name)
        if width == BYTE:
            a.mov_imm(3, 255)
            a.cmp(1, 3)
            a.b_cond("hi", "err_byte")
        _enter(a)
        a.ldr(6, 0)
        a.ldr(4, 0, 8)
        a.add_imm(3, 6, 1)
        _alloc(a, width)
        if front:
            store(1, 5)
            a.add_imm(5, 5, width)
        a.bl(local + "copy")
        if not front:
            store(1, 5)
        _leave(a)

    a.label(prefix + "update")
    if width == BYTE:
        a.mov_imm(3, 255)
        a.cmp(2, 3)
        a.b_cond("hi", "err_byte")
    a.ldr(3, 0)
    a.cmp(1, 3)
    a.b_cond("cs", "err_bounds")
    _enter(a)
    a.ldr(4, 0, 8)
    _alloc(a, width)
    a.mov(6, 3)
    a.bl(local + "copy")
    a.ldr(4, 0, 8)
    _index(a, width)
    store(2, 4)
    _leave(a)


def _convert_bytes(a):
    """Convert between word-sized Int items and packed unsigned bytes."""
    for name, src, dst in (("rt_bytes", WORD, BYTE), ("rt_unbytes", BYTE, WORD)):
        a.label(name)
        _enter(a)
        a.ldr(3, 0)
        a.ldr(4, 0, 8)
        _alloc(a, dst)
        if dst == BYTE:
            a.mov_imm(7, 255)
        a.label(name + ".next")
        a.cmp(3, ZR)
        a.b_cond("eq", name + ".done")
        if dst == BYTE:
            a.ldr(6, 4)
            a.cmp(6, 7)
            a.b_cond("hi", "err_byte")  # unsigned comparison catches negatives
            a.strb(6, 5)
        else:
            a.ldrb(6, 4)
            a.str(6, 5)
        a.add_imm(4, 4, src)
        a.add_imm(5, 5, dst)
        a.sub_imm(3, 3, 1)
        a.b(name + ".next")
        a.label(name + ".done")
        _leave(a)


def _search(a):
    # Find x1 at the start of each x5-byte entry. x3 returns the
    # remaining count (including a match), x4 the match or end pointer.
    for local, load in ((".seq.", a.ldr), (".byte.", a.ldrb)):
        a.label(local + "find")
        a.ldr(3, 0)
        a.ldr(4, 0, 8)
        a.label(local + "find_next")
        a.cmp(3, ZR)
        a.b_cond("eq", local + "found")
        load(6, 4)
        a.cmp(6, 1)
        a.b_cond("eq", local + "found")
        a.add(4, 4, 5)
        a.sub_imm(3, 3, 1)
        a.b(local + "find_next")
        a.label(local + "found")
        a.ret()

    a.label("rt_byte_contains")
    a.mov_imm(5, BYTE)
    _enter(a)
    a.bl(".byte.find")
    a.b(".seq.match")
    a.label("rt_contains")
    a.mov_imm(5, WORD)
    a.b(".seq.contains")
    a.label("rt_has")
    a.mov_imm(5, PAIR)
    a.label(".seq.contains")
    _enter(a)
    a.bl(".seq.find")
    a.label(".seq.match")
    a.cmp(3, ZR)
    a.mov_imm(0, 0)
    a.b_cond("eq", ".seq.contains_done")
    a.mov_imm(0, 1)
    a.label(".seq.contains_done")
    _leave(a)

    a.label("rt_lookup")
    a.mov_imm(7, 0)
    a.b(".seq.lookup")
    a.label("rt_lookup_or")
    a.mov_imm(7, 1)
    a.label(".seq.lookup")
    _enter(a)
    a.mov_imm(5, PAIR)
    a.bl(".seq.find")
    a.cmp(3, ZR)
    a.b_cond("ne", ".seq.read_value")
    a.cmp(7, ZR)
    a.b_cond("eq", "err_missing")
    a.mov(0, 2)
    a.b(".seq.lookup_done")
    a.label(".seq.read_value")
    a.ldr(0, 4, 8)
    a.label(".seq.lookup_done")
    _leave(a)


def _unique(a, name, width):
    """Build dense entries with stable key order. Last map value wins."""
    a.label(name)
    _enter(a)
    a.ldr(3, 0)
    a.ldr(9, 0, 8)
    if width == PAIR:
        # Map input is a flat sequence of alternating keys and values.
        a.asr(6, 3, 1)
        a.add(7, 6, 6)
        a.cmp(7, 3)
        a.b_cond("ne", "err_bounds")
        a.mov(3, 6)
    a.mov(8, 3)  # entries remaining in the input
    _alloc(a, width)
    a.str(ZR, 0)  # only the filled prefix is visible to find
    a.mov_imm(5, width)
    a.label(name + ".next")
    a.cmp(8, ZR)
    a.b_cond("eq", name + ".done")
    a.ldr(1, 9)
    a.bl(".seq.find")
    a.cmp(3, ZR)
    a.b_cond("ne", name + ".existing")
    a.str(1, 4)
    a.ldr(6, 0)
    a.add_imm(6, 6, 1)
    a.str(6, 0)
    a.label(name + ".existing")
    if width == PAIR:
        a.ldr(2, 9, 8)
        a.str(2, 4, 8)
    a.add_imm(9, 9, width)
    a.sub_imm(8, 8, 1)
    a.b(name + ".next")
    a.label(name + ".done")
    _leave(a)


def _associative(a):
    _unique(a, "rt_set", WORD)
    _unique(a, "rt_map", PAIR)

    # Select alternating words from the same dense pair array in map order.
    a.label("rt_keys")
    a.ldr(4, 0, 8)
    a.b(".seq.project")
    a.label("rt_values")
    a.ldr(4, 0, 8)
    a.add_imm(4, 4, WORD)
    a.label(".seq.project")
    _enter(a)
    a.ldr(3, 0)
    _alloc(a)
    a.label(".seq.project_next")
    a.cmp(3, ZR)
    a.b_cond("eq", ".seq.project_done")
    a.ldr(6, 4)
    a.str(6, 5)
    a.add_imm(4, 4, PAIR)
    a.add_imm(5, 5, WORD)
    a.sub_imm(3, 3, 1)
    a.b(".seq.project_next")
    a.label(".seq.project_done")
    _leave(a)

    a.label("rt_insert")
    _enter(a)
    a.mov_imm(5, WORD)
    a.bl(".seq.find")
    a.mov(30, 13)  # tail-call rt_push on a miss
    a.cmp(3, ZR)
    a.b_cond("eq", "rt_push")
    a.ret()

    a.label("rt_put")
    _enter(a)
    a.mov_imm(5, PAIR)
    a.bl(".seq.find")
    a.ldr(6, 0)
    a.ldr(9, 0, 8)
    a.sub(8, 4, 9)  # destination offset equals old offset, or end for insert
    a.cmp(3, ZR)
    a.mov(3, 6)
    a.b_cond("ne", ".seq.replace")
    a.add_imm(3, 3, 1)
    a.label(".seq.replace")
    a.add(6, 6, 6)
    a.mov(4, 9)
    _alloc(a, PAIR)
    a.add(8, 5, 8)
    a.bl(".seq.copy")
    a.str(1, 8)
    a.str(2, 8, 8)
    _leave(a)

    # Delete copies a prefix and a suffix. A missing key leaves the
    # original value intact and incurs no allocation.
    for name, width in (("rt_remove", WORD), ("rt_delete", PAIR)):
        a.label(name)
        _enter(a)
        a.mov_imm(5, width)
        a.bl(".seq.find")
        a.cmp(3, ZR)
        a.b_cond("eq", name + ".done")
        a.sub_imm(8, 3, 1)  # suffix length
        a.ldr(4, 0, 8)
        a.ldr(3, 0)
        a.sub_imm(3, 3, 1)
        a.sub(6, 3, 8)
        if width == PAIR:
            a.add(6, 6, 6)
            a.add(8, 8, 8)
        _alloc(a, width)
        a.bl(".seq.copy")
        a.add_imm(4, 4, width)
        a.mov(6, 8)
        a.bl(".seq.copy")
        a.label(name + ".done")
        _leave(a)


def _heaps(a):
    # Sift a hole down a signed min-heap. x1 = index, x3 = size,
    # x5 = data, x12 = word size. Preserve x0 and the build cursor x11.
    a.label(".heap.down")
    a.mul(4, 1, 12)
    a.add(4, 5, 4)
    a.ldr(2, 4)
    a.label(".heap.children")
    a.add(6, 1, 1)
    a.add_imm(6, 6, 1)
    a.cmp(6, 3)
    a.b_cond("cs", ".heap.place")
    a.mul(7, 6, 12)
    a.add(7, 5, 7)
    a.ldr(8, 7)
    a.mov(1, 6)
    a.add_imm(6, 6, 1)
    a.cmp(6, 3)
    a.b_cond("cs", ".heap.selected")
    a.ldr(9, 7, 8)
    a.cmp(9, 8)
    a.b_cond("ge", ".heap.selected")
    a.mov(1, 6)
    a.add_imm(7, 7, WORD)
    a.mov(8, 9)
    a.label(".heap.selected")
    a.cmp(8, 2)
    a.b_cond("ge", ".heap.place")
    a.str(8, 4)
    a.mov(4, 7)
    a.b(".heap.children")
    a.label(".heap.place")
    a.str(2, 4)
    a.ret()

    # Bottom-up heap construction is linear, including the original copy.
    a.label("rt_heap")
    _enter(a)
    a.ldr(3, 0)
    a.ldr(4, 0, 8)
    _alloc(a)
    a.mov(6, 3)
    a.bl(".seq.copy")
    a.ldr(5, 0, 8)
    a.mov_imm(12, WORD)
    a.asr(11, 3, 1)
    a.label(".heap.build")
    a.cmp(11, ZR)
    a.b_cond("eq", ".heap.built")
    a.sub_imm(11, 11, 1)
    a.mov(1, 11)
    a.bl(".heap.down")
    a.b(".heap.build")
    a.label(".heap.built")
    _leave(a)

    # Copy all but the last entry. Fill the root with the old last entry
    # and repair the single affected path.
    a.label("rt_heap_pop")
    a.ldr(3, 0)
    a.cmp(3, ZR)
    a.b_cond("eq", "err_bounds")
    _enter(a)
    a.sub_imm(3, 3, 1)
    a.ldr(4, 0, 8)
    _alloc(a)
    a.cmp(3, ZR)
    a.b_cond("eq", ".heap.popped")
    a.mov(6, 3)
    a.bl(".seq.copy")
    a.ldr(5, 0, 8)
    a.ldr(2, 4)
    a.str(2, 5)
    a.mov_imm(12, WORD)
    a.mov_imm(1, 0)
    a.bl(".heap.down")
    a.label(".heap.popped")
    _leave(a)

    # Grow the immutable backing store, then sift up the added item.
    a.label("rt_heap_push")
    _enter(a, saved_lr=14)  # rt_push uses x13
    a.bl("rt_push")
    a.ldr(3, 0)
    a.ldr(5, 0, 8)
    a.mov_imm(12, WORD)
    a.sub_imm(1, 3, 1)
    a.mul(4, 1, 12)
    a.add(4, 5, 4)
    a.ldr(2, 4)
    a.label(".heap.up")
    a.cmp(1, ZR)
    a.b_cond("eq", ".heap.inserted")
    a.sub_imm(1, 1, 1)
    a.asr(1, 1, 1)
    a.mul(7, 1, 12)
    a.add(7, 5, 7)
    a.ldr(8, 7)
    a.cmp(8, 2)
    a.b_cond("le", ".heap.inserted")
    a.str(8, 4)
    a.mov(4, 7)
    a.b(".heap.up")
    a.label(".heap.inserted")
    a.str(2, 4)
    _leave(a, saved_lr=14)


def emit_containers(a: Assembler) -> None:
    """Append the collection library to an existing ARM64 image."""
    a.label("rt_len")
    a.ldr(0, 0)
    a.ret()
    for width in (WORD, BYTE):
        _access(a, width)
        _edits(a, width)
    _convert_bytes(a)
    _search(a)
    _associative(a)
    _heaps(a)
