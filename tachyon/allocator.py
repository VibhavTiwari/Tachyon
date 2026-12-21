"""Emit the single-threaded Darwin/ARM64 allocator used by generated drop code.

Objects have a 16-byte allocator prefix followed by the 32-byte ownership
header and a 16-byte aligned payload. Small allocations use slots in 16 KiB
slabs. Each size class links only slabs with room. A completely idle class
keeps one spare slab to avoid a syscall on every loop iteration. Other empty
slabs and individual large allocations go straight back to the OS on free.

x27 points into the program's initial stack frame. Its first 32 bytes are the
runtime's output buffer. Next come the class heads and scratch registers saved
across mmap. No heap storage is mapped before the first allocation.
"""

from .arm64 import Assembler


_SLAB = 16 * 1024
_CLASSES = (80, 96, 128, 192, 256, 512, 1024, 2048, 4096)
_HEADS = 32
_SAVE = _HEADS + 8 * len(_CLASSES)
_SAVED = (1, 2, 3, 4, 5)
_TEMP = _SAVE + 8 * len(_SAVED)
RUNTIME_BYTES = (_TEMP + 16 + 15) & ~15
_PREFIX = 48
_ZR = 31
# Publicly visible block p. p-48 is the slab or zero for a private mapping.
# p-40 holds the mapping length or next free block. p-32..p-8 belong to drop.
# Slab header. BACK is the address of the link pointing here, zero when full.
_HEAD, _NEXT, _BACK, _FREE, _CURSOR, _END, _LIVE = range(0, 56, 8)


def init_heap(a: Assembler) -> None:
    for index in range(len(_CLASSES)):
        a.str(_ZR, 27, _HEADS + 8 * index)


def _map(a):
    # mmap(NULL, length, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0)
    # x1 already contains length. Never rely on x1 surviving a Darwin trap.
    a.mov_imm(0, 0)
    a.mov_imm(2, 3)
    a.mov_imm(3, 0x1002)
    a.mov_imm(4, -1)
    a.mov_imm(5, 0)
    a.mov_imm(16, 197)
    a.svc(0x80)
    a.b_cond("cs", "err_arena")


def _allocate(a):
    a.label("rt_alloc")
    for i, reg in enumerate(_SAVED):
        a.str(reg, 27, _SAVE + i * 8)
    for width in _CLASSES:
        a.mov_imm(16, width - _PREFIX)
        a.cmp(0, 16)
        a.b_cond("ls", f".allocator.class.{width}")

    # Large object. The unsigned comparison rejects negative lengths too.
    # Leave room for Darwin to round the mapping size up to a page.
    a.mov_imm(16, (1 << 63) - _PREFIX - _SLAB)
    a.cmp(0, 16)
    a.b_cond("hi", "err_arena")
    a.add_imm(1, 0, _PREFIX)
    a.str(1, 27, _TEMP)
    _map(a)
    a.ldr(1, 27, _TEMP)
    a.str(_ZR, 0)
    a.str(1, 0, 8)
    a.b(".allocator.prepare")

    for index, width in enumerate(_CLASSES):
        a.label(f".allocator.class.{width}")
        a.add_imm(16, 27, _HEADS + 8 * index)
        a.mov_imm(17, width)
        a.b(".allocator.small")

    a.label(".allocator.small")
    a.ldr(1, 16)
    a.cmp(1, _ZR)
    a.b_cond("ne", ".allocator.take")
    a.str(16, 27, _TEMP)
    a.str(17, 27, _TEMP + 8)
    a.mov_imm(1, _SLAB)
    _map(a)
    # A fresh anonymous mapping is zeroed, including NEXT, FREE and LIVE.
    a.mov(1, 0)
    a.ldr(16, 27, _TEMP)
    a.ldr(17, 27, _TEMP + 8)
    a.str(1, 16)
    a.str(16, 1, _HEAD)
    a.str(16, 1, _BACK)
    a.add_imm(2, 1, 64)
    a.str(2, 1, _CURSOR)
    # END is the last address from which a full slot will fit.
    a.mov_imm(2, _SLAB)
    a.add(2, 1, 2)
    a.sub(2, 2, 17)
    a.str(2, 1, _END)

    a.label(".allocator.take")
    a.ldr(2, 1, _LIVE)
    a.add_imm(2, 2, 1)
    a.str(2, 1, _LIVE)
    a.ldr(0, 1, _FREE)
    a.cmp(0, _ZR)
    a.b_cond("eq", ".allocator.bump")
    a.ldr(2, 0, 8)
    a.str(2, 1, _FREE)
    a.cmp(2, _ZR)
    a.b_cond("ne", ".allocator.prepare")
    a.ldr(2, 1, _CURSOR)
    a.b(".allocator.full_check")

    a.label(".allocator.bump")
    a.ldr(0, 1, _CURSOR)
    a.str(1, 0)
    a.add(2, 0, 17)
    a.str(2, 1, _CURSOR)
    a.label(".allocator.full_check")
    a.ldr(3, 1, _END)
    a.cmp(2, 3)
    a.b_cond("ls", ".allocator.prepare")
    # This was the last free slot in the head slab. Detach it.
    a.ldr(2, 1, _NEXT)
    a.str(2, 16)
    a.str(_ZR, 1, _BACK)
    a.cmp(2, _ZR)
    a.b_cond("eq", ".allocator.prepare")
    a.str(16, 2, _BACK)

    a.label(".allocator.prepare")
    a.mov_imm(16, 1)
    a.str(16, 0, 16)
    for offset in (24, 32, 40):
        a.str(_ZR, 0, offset)
    a.add_imm(0, 0, _PREFIX)
    for i, reg in enumerate(_SAVED):
        a.ldr(reg, 27, _SAVE + i * 8)
    a.label("rt_alloc_ready")
    a.ret()


def _free(a):
    # x0 is a payload whose last owner has already destroyed its children.
    a.label("rt_free")
    a.sub_imm(0, 0, _PREFIX)
    a.ldr(2, 0)
    a.ldr(1, 0, 8)
    a.cmp(2, _ZR)
    a.b_cond("eq", ".allocator.unmap")
    a.ldr(3, 2, _FREE)
    a.str(3, 0, 8)
    a.str(0, 2, _FREE)
    a.ldr(3, 2, _LIVE)
    a.sub_imm(3, 3, 1)
    a.str(3, 2, _LIVE)
    a.ldr(4, 2, _BACK)
    a.cmp(4, _ZR)
    a.b_cond("ne", ".allocator.partial")
    # Formerly full slabs are now the head of the partial list.
    a.ldr(4, 2, _HEAD)
    a.ldr(5, 4)
    a.str(2, 4)
    a.str(4, 2, _BACK)
    a.str(5, 2, _NEXT)
    a.cmp(5, _ZR)
    a.b_cond("eq", ".allocator.return")
    a.add_imm(6, 2, _NEXT)
    a.str(6, 5, _BACK)
    a.ret()

    a.label(".allocator.partial")
    a.cmp(3, _ZR)
    a.b_cond("ne", ".allocator.return")
    # An empty slab stays cached only if it is the sole available slab of
    # this class. Otherwise unlink it in constant time and unmap it.
    a.ldr(5, 2, _NEXT)
    a.cmp(5, _ZR)
    a.b_cond("ne", ".allocator.has_next")
    a.ldr(6, 2, _HEAD)
    a.cmp(4, 6)
    a.b_cond("eq", ".allocator.return")
    a.b(".allocator.unlink")
    a.label(".allocator.has_next")
    a.str(4, 5, _BACK)
    a.label(".allocator.unlink")
    a.str(5, 4)
    a.mov(0, 2)
    a.mov_imm(1, _SLAB)
    a.label(".allocator.unmap")
    a.mov_imm(16, 73)  # munmap(base, length)
    a.svc(0x80)
    a.b_cond("cs", "err_free")
    a.label(".allocator.return")
    a.ret()


def emit_allocator(a: Assembler) -> None:
    """rt_alloc preserves x1..x15. rt_free may clobber x0..x17."""
    _allocate(a)
    _free(a)
    a.label("rt_allocator_end")
