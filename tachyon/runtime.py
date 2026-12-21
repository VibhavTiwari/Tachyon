"""Position-independent Darwin/arm64 entry point, allocation, output and errors.

The reserved registers x26 and x27 delimit free collection storage. The call
stack grows down from the low end of that arena, towards its floor in x28.
Direct Darwin syscalls are a platform-specific bootstrap dependency.
"""

from .arm64 import Assembler, AssemblyError


STACK_BUDGET = 512 * 1024
ARENA_SIZE = 384 * 1024
_ERRORS = {
    "err_overflow": (b"The result is out of range. Keep each step between "
                     b"-9223372036854775808 and 9223372036854775807.\n"),
    "err_divzero": b"You can't divide by zero. Check the value after / or %.\n",
    "err_stack": (b"Too many calls are waiting to finish. "
                  b"Check when the function stops calling itself.\n"),
    "err_arena": (b"Your program used up its 384 KiB of collection storage. "
                  b"Try creating fewer copies.\n"),
    "err_bounds": (b"This index or slice is out of bounds. "
                   b"The first item is at 0. Check the length.\n"),
    "err_missing": b"That key is missing from the map. Check the key or provide a default.\n",
    "err_byte": b"A byte must be a whole number from 0 to 255.\n",
    "err_shape": b"These dimensions don't match. Check the shape of each tensor.\n",
    "err_step": b"The step can't be zero. Use a positive or negative number.\n",
    "err_empty": b"This collection is empty. Check its length before taking an item.\n",
}


def emit_runtime(a: Assembler, *, print_result=True, use_arena=True) -> None:
    """Print main's integer, 'bool' or 'text' result, or pass False for no output."""
    if a.pos:
        raise AssemblyError("runtime entry must start at byte zero")
    a.label("entry")
    # Reserve one decimal buffer above the arena. Printing never needs a
    # temporary frame, even when called from the bottom of the call stack.
    a.sub_imm(31, 31, 32)
    a.add_imm(27, 31, 0)
    if use_arena:
        # Probe in 4 KiB increments rather than skipping stack guard pages.
        a.mov_imm(9, ARENA_SIZE // 4096)
        a.mov_imm(10, 1)
        a.label("rt_probe")
        a.sub_imm(31, 31, 4080)
        a.sub_imm(31, 31, 16)
        a.str(31, 31)
        a.subs(9, 9, 10)
        a.b_cond("ne", "rt_probe")
    a.add_imm(26, 31, 0)
    a.mov_imm(9, STACK_BUDGET)
    a.sub(28, 26, 9)
    a.bl("fn_main")
    if print_result == "text":
        a.bl("rt_print_text")
    elif print_result == "bool":
        a.bl("rt_print_bool")
    elif print_result:
        a.bl("rt_print")
    a.label("rt_exit")
    a.mov_imm(0, 0)
    a.b("rt_terminate")

    # Inputs and outputs use x0. Check available space before adding, so
    # negative or overflowing sizes cannot wrap around the limit. Both
    # arena boundaries are word aligned. Allocations last until exit.
    a.label("rt_alloc")
    a.sub(16, 27, 26)
    a.cmp(0, 16)
    a.b_cond("hi", "err_arena")
    a.add_imm(16, 0, 7)
    a.asr(16, 16, 3)
    a.mov_imm(17, 8)
    a.mul(16, 16, 17)
    a.mov(0, 26)
    a.add(26, 26, 16)
    a.ret()

    # Static text contains a length word followed by UTF-8 including newline.
    a.label("rt_print_text")
    a.ldr(14, 0)
    a.add_imm(13, 0, 8)
    a.b("rt_stdout")

    a.label("rt_print_bool")
    a.cmp(0, 31)
    a.b_cond("eq", "rt_false")
    a.adr(13, "msg_true")
    a.mov_imm(14, 5)
    a.b("rt_stdout")
    a.label("rt_false")
    a.adr(13, "msg_false")
    a.mov_imm(14, 6)
    a.b("rt_stdout")

    # Generate decimal digits backwards. Unsigned division handles INT64_MIN.
    a.label("rt_print")
    a.add_imm(13, 27, 31)
    a.mov_imm(7, 10)
    a.strb(7, 13)
    a.mov(3, 0)
    a.cmp(0, 31)
    a.b_cond("ge", "rt_digits")
    a.sub(3, 31, 0)
    a.label("rt_digits")
    a.udiv(4, 3, 7)
    a.msub(5, 4, 7, 3)
    a.add_imm(5, 5, ord("0"))
    a.sub_imm(13, 13, 1)
    a.strb(5, 13)
    a.mov(3, 4)
    a.cmp(3, 31)
    a.b_cond("ne", "rt_digits")
    a.cmp(0, 31)
    a.b_cond("ge", "rt_digit_count")
    a.mov_imm(5, ord("-"))
    a.sub_imm(13, 13, 1)
    a.strb(5, 13)
    a.label("rt_digit_count")
    a.add_imm(14, 27, 32)
    a.sub(14, 14, 13)

    # x13 = cursor, x14 = bytes left, x15 = file descriptor.
    a.label("rt_stdout")
    a.mov_imm(15, 1)
    a.b("rt_write")
    for label, message in _ERRORS.items():
        a.label(label)
        a.adr(13, "msg_" + label)
        a.mov_imm(14, len(message))
        a.mov_imm(15, 2)
        a.b("rt_write")

    # Darwin UNIX traps use x16 for the call number. Carry signals an error.
    # The kernel may clobber both x0 and x1, so restore arguments on retries.
    a.label("rt_write")
    a.mov(0, 15)
    a.mov(1, 13)
    a.mov(2, 14)
    a.mov_imm(16, 4)
    a.svc(0x80)
    a.b_cond("cs", "rt_write_error")
    a.cmp(0, 31)
    a.b_cond("le", "rt_failed")
    a.add(13, 13, 0)
    a.subs(14, 14, 0)
    a.b_cond("ne", "rt_write")
    a.mov_imm(9, 2)
    a.cmp(15, 9)
    a.b_cond("eq", "rt_failed")
    a.mov_imm(0, 0)
    a.ret()

    a.label("rt_write_error")
    a.mov_imm(9, 4)  # EINTR
    a.cmp(0, 9)
    a.b_cond("eq", "rt_write")
    a.label("rt_failed")
    a.mov_imm(0, 1)
    a.label("rt_terminate")
    a.mov_imm(16, 1)
    a.svc(0x80)
    a.b("rt_terminate")  # do not fall through to the literal pool
    a.label("msg_true")
    a.literal(b"true\n")
    a.label("msg_false")
    a.literal(b"false\n")
    for label, message in _ERRORS.items():
        a.label("msg_" + label)
        a.literal(message)
