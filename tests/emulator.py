"""Test-only A64 instruction simulator. No imports from the compiler.

Start at the first byte of the linked code, with a synthetic stack. This checks
machine words, flags, branches, arithmetic and the runtime's Darwin calls. It
does not load Mach-O files, check their signatures or model the Darwin kernel.
Unsupported instructions and out-of-range accesses must fail loudly.
"""

from bisect import bisect_right, insort
from struct import unpack_from


_MASK = (1 << 64) - 1
_BASE = 0x100004000
_TOP = 0x200000000


def _signed(value, bits=64):
    sign = 1 << (bits - 1)
    return (value ^ sign) - sign


def run(code: bytes, max_steps=1_000_000, *, write_limit=None, interrupt_once=False,
        heap_limit=None, stats=None, symbols=None):
    """Return (exit status, stdout, stderr), optionally recording heap usage.

    Passing compiler symbols also audits allocations. Every user access must
    stay inside a live block or its ownership header, even if the underlying
    slab is still mapped. Only allocator internals may access spare slots.
    """
    if write_limit is not None and write_limit < 1:
        raise ValueError("write_limit must be positive")
    if heap_limit is not None and heap_limit < 0:
        raise ValueError("heap_limit must be nonnegative")
    # Anonymous mappings read as zero until a page is touched. Keep guard
    # gaps between regions and never recycle virtual addresses in the model.
    page_size = 16384
    next_address = 0x400000000
    starts, regions = [], {}
    if stats is None:
        stats = {}
    stats.update(maps=0, unmaps=0, mapped_bytes=0, peak_mapped_bytes=0)
    trace = symbols is not None and "rt_alloc_ready" in symbols
    if symbols is not None:
        stats.update(allocations=0, frees=0, live_objects=0, peak_live_objects=0,
                     live_bytes=0, peak_live_bytes=0)
    if trace:
        request_pc = symbols["rt_alloc"]
        alloc_pc = symbols["rt_alloc_ready"]
        free_pc = symbols["rt_free"]
        allocator_end = symbols["rt_allocator_end"]
        live, pointers = {}, []
        requested = 0
    fp = [0] * 32
    stack = bytearray(1024 * 1024)
    streams = {1: bytearray(), 2: bytearray()}
    x = [0] * 32  # Slot 31 is the zero register. SP is stored separately.
    pc, sp = _BASE, _TOP
    n = z = c = v = False

    def memory(addr, size, value=None):
        if value is None and _BASE <= addr and addr + size <= _BASE + len(code):
            return code[addr - _BASE:addr - _BASE + size]
        if addr >= 0x400000000:
            if trace and not request_pc <= at < allocator_end:
                # Include the compiler's four ownership words preceding a
                # payload, excluding internal slot headers and padding.
                block = bisect_right(pointers, addr + 32) - 1
                if block < 0 or addr + size > pointers[block] + live[pointers[block]]:
                    raise AssertionError(
                        f"heap access outside a live value at {addr:#x} (code {at:#x})")
            index = bisect_right(starts, addr) - 1
            if index < 0:
                raise AssertionError(f"unmapped heap address {addr:#x}")
            region = starts[index]
            length, pages = regions[region]
            if addr + size > region + length:
                raise AssertionError(f"invalid {size}-byte heap access at {addr:#x}")
            number, offset = divmod(addr - region, page_size)
            if offset + size > page_size:
                raise AssertionError(f"unaligned cross-page access at {addr:#x}")
            if number not in pages:
                pages[number] = bytearray(page_size)
            page = pages[number]
            if value is None:
                return page[offset:offset + size]
            page[offset:offset + size] = value.to_bytes(8, "little")[:size]
            return
        start = addr - (_TOP - len(stack))
        if start < 0 or start + size > len(stack):
            raise AssertionError(f"invalid {size}-byte access at {addr:#x}")
        if value is None:
            return stack[start:start + size]
        stack[start:start + size] = value.to_bytes(8, "little")[:size]

    for _ in range(max_steps):
        at = pc - _BASE
        if at < 0 or at + 4 > len(code) or at % 4:
            raise AssertionError(f"invalid instruction address {pc:#x}")
        if trace and at == request_pc:
            requested = x[0]
        elif trace and at in (alloc_pc, free_pc):
            if at == alloc_pc:
                if x[0] in live:
                    raise AssertionError(f"allocation overlaps live block {x[0]:#x}")
                if x[0] % 16:
                    raise AssertionError("misaligned allocation")
                insort(pointers, x[0])
                live[x[0]] = requested
                stats["live_bytes"] += requested
                stats["peak_live_bytes"] = max(stats["peak_live_bytes"], stats["live_bytes"])
                stats["allocations"] += 1
                stats["peak_live_objects"] = max(stats["peak_live_objects"], len(live))
            else:
                if x[0] not in live:
                    raise AssertionError(f"free of unknown block {x[0]:#x}")
                del pointers[bisect_right(pointers, x[0]) - 1]
                stats["live_bytes"] -= live.pop(x[0])
                stats["frees"] += 1
            stats["live_objects"] = len(live)
        w, = unpack_from("<I", code, at)
        here, pc = pc, pc + 4
        rd, rn, rm, ra = w & 31, (w >> 5) & 31, (w >> 16) & 31, (w >> 10) & 31
        a, b = x[rn], x[rm]
        base = sp if rn == 31 else a
        imm12 = (w >> 10) & 0xFFF
        pair = w & 0xFFC00000
        reg_op = w & 0xFFE0FC00

        if w & 0x7C000000 == 0x14000000:  # B / BL
            if w >> 31:
                if sp % 16:
                    raise AssertionError("misaligned stack at call")
                x[30] = pc
            pc = here + 4 * _signed(w & 0x3FFFFFF, 26)
        elif w & 0xFF000010 == 0x54000000:  # B.cond
            cond = w & 15
            holds = (z, c, n, v, c and not z, n == v, not z and n == v, True)[cond >> 1]
            if cond == 15 or holds != bool(cond & 1):
                pc = here + 4 * _signed((w >> 5) & 0x7FFFF, 19)
        elif w & 0xFFFFFC1F == 0xD65F0000:  # RET
            pc = a
        elif w & 0x9F000000 == 0x10000000:  # ADR
            offset = (((w >> 5) & 0x7FFFF) << 2) | ((w >> 29) & 3)
            x[rd] = (here + _signed(offset, 21)) & _MASK
        elif w & 0xFF800000 in (0xD2800000, 0xF2800000):  # MOVZ / MOVK
            shift = ((w >> 21) & 3) * 16
            keep = x[rd] if w & (1 << 29) else 0
            x[rd] = (keep & ~(0xFFFF << shift)) | (((w >> 5) & 0xFFFF) << shift)
        elif w & 0xFFE0FFE0 == 0xAA0003E0:  # ORR Xd, XZR, Xm
            x[rd] = b
        elif w & 0x9FE0FC00 == 0x8B000000 or w & 0x9F800000 == 0x91000000:
            # ADD / SUB, with optional flag update, register or immediate.
            immediate = bool(w & (1 << 28))
            subtract = bool(w & (1 << 30))
            update = bool(w & (1 << 29))
            if immediate:
                a, b = base, imm12 << (12 if w & (1 << 22) else 0)
            result = a - b if subtract else a + b
            if update:
                exact = _signed(a) - _signed(b) if subtract else _signed(a) + _signed(b)
                n, z = bool(result & (1 << 63)), (result & _MASK) == 0
                c = result >= 0 if subtract else result > _MASK
                v = not -(1 << 63) <= exact < (1 << 63)
            if immediate and not update and rd == 31:
                sp = result & _MASK
            else:
                x[rd] = result & _MASK
        elif w & 0xFFE00000 == 0x9B000000:  # MADD / MSUB
            product = a * b
            x[rd] = (x[ra] - product if w & 0x8000 else x[ra] + product) & _MASK
        elif reg_op == 0x9B407C00:  # SMULH
            x[rd] = ((_signed(a) * _signed(b)) >> 64) & _MASK
        elif reg_op in (0x9AC00800, 0x9AC00C00):  # UDIV / SDIV round towards zero
            if w & 0x400:
                a, b = _signed(a), _signed(b)
            q = abs(a) // abs(b) if b else 0
            x[rd] = (-q if (a < 0) != (b < 0) else q) & _MASK
        elif w & 0xFFC0FC00 == 0x9340FC00:  # ASR immediate
            x[rd] = (_signed(a) >> ((w >> 16) & 63)) & _MASK
        elif pair in (0xA9800000, 0xA8C00000, 0xF9000000, 0xF9400000, 0x39000000, 0x39400000):
            if rn == 31 and sp % 16:
                raise AssertionError("misaligned stack on memory access")
            if pair in (0xA9800000, 0xA8C00000):  # STP pre-index / LDP post-index
                new_base = base + 8 * _signed((w >> 15) & 0x7F, 7)
                if pair == 0xA9800000:
                    memory(new_base, 8, x[rd])
                    memory(new_base + 8, 8, x[ra])
                else:
                    x[rd], x[ra] = unpack_from("<QQ", memory(base, 16))
                if rn == 31:
                    sp = new_base
                else:
                    x[rn] = new_base
            elif pair == 0xF9400000:  # LDR
                x[rd] = int.from_bytes(memory(base + 8 * imm12, 8), "little")
            elif pair == 0x39400000:  # LDRB
                x[rd] = memory(base + imm12, 1)[0]
            else:  # STR / STRB
                size = 1 if pair == 0x39000000 else 8
                memory(base + size * imm12, size, x[rd])
        elif w == 0xD4001001:  # Darwin SVC #0x80
            if x[16] == 1:
                return x[0] & 255, bytes(streams[1]), bytes(streams[2])
            if x[16] == 197:  # Darwin mmap
                if x[0] or x[2:6] != [3, 0x1002, _MASK, 0] or not x[1]:
                    raise AssertionError(f"invalid anonymous mapping arguments {x[:6]}")
                length = (x[1] + page_size - 1) & -page_size
                total = stats["mapped_bytes"] + length
                if ((heap_limit is not None and total > heap_limit)
                        or next_address + length >= 1 << 47):
                    x[0], c = 12, True  # ENOMEM
                else:
                    x[0], c = next_address, False
                    starts.append(next_address)
                    regions[next_address] = (length, {})
                    next_address += length + page_size
                    stats["maps"] += 1
                    stats["mapped_bytes"] = total
                    stats["peak_mapped_bytes"] = max(stats["peak_mapped_bytes"], total)
            elif x[16] == 73:  # Darwin munmap
                length = (x[1] + page_size - 1) & -page_size
                if x[0] not in regions or regions[x[0]][0] != length:
                    raise AssertionError(f"invalid munmap {x[:2]}")
                del regions[x[0]]
                starts.remove(x[0])
                x[0], x[1], c = 0, 0, False
                stats["unmaps"] += 1
                stats["mapped_bytes"] -= length
            elif x[16] != 4 or x[0] not in streams:
                raise AssertionError(f"unsupported syscall {x[16]} with argument {x[0]}")
            elif interrupt_once:
                x[0], c, interrupt_once = 4, True, False
            else:
                size = x[2] if write_limit is None else min(x[2], write_limit)
                streams[x[0]].extend(memory(x[1], size))
                x[0], c = size, False
            x[1] = 0
        else:
            from .float_emulator import decode_float
            result = decode_float(w, x, fp, memory, sp)
            if isinstance(result, tuple):
                n, z, c, v = result
            elif not result:
                raise AssertionError(f"unsupported A64 word {w:#010x} at offset {at:#x}")
        x[31] = 0
    raise AssertionError(f"instruction budget of {max_steps} exceeded")
