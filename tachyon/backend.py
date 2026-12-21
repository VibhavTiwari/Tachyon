"""Lower a checked function to a relocatable section of AArch64 instructions.

Arguments arrive in x0..x7 and results in x0. Each value occupies one word.
Stack slots hold values live across calls. x9..x12 are scratch, x18 is reserved
by Apple, x24 preserves drop results, x27 anchors the heap, x28 is the stack floor and x29/x30 form
the frame record. SP stays 16-byte aligned.
"""

from .arm64 import Assembler
from .ownership import Ownership
from .drop import SEQUENCE
from .frontend import COMPARISONS, MIN, integer_value


_COND = {"==": "eq", "!=": "ne", ">": "gt", "<": "lt", "<=": "le", ">=": "ge"}
SP, FP, LR, ZR = 31, 29, 30, 31


def slots(node):
    """High-water mark of simultaneously live locals and intermediate results."""
    kind, args = node.kind, node.args
    if kind == "block":
        live = peak = 0
        for child in args:
            peak = max(peak, live + slots(child))
            if child.kind in ("let", "var"):
                live += 1
        return max(live, peak)
    if kind == "binary":
        if node.token.text in ("and", "or"):
            return max(slots(args[0]), slots(args[1]))
        return max(slots(args[0]), 1 + slots(args[1]))
    if kind in ("call", "native"):
        return max([len(args)] + [i + slots(arg) for i, arg in enumerate(args)])
    if kind == "pack":
        return 1 + max(map(slots, args), default=0)
    if kind in ("for_to", "for_until"):
        # Start, end and step are evaluated once. The body uses the next slot.
        return max(i + slots(child) for i, child in enumerate(args))
    if kind == "for_in":
        return max(slots(args[0]), 4 + slots(args[1]))
    if kind in ("map", "filter", "fold"):
        # Cursor, remaining length, result, and original sequence owner.
        # Evaluating a fold initializer must not overwrite the owner.
        return max(slots(args[0]), 4, 4 + slots(args[1]) if kind == "fold" else 0)
    return max(map(slots, args), default=0)


class Function(Ownership):
    def __init__(self, name, checked=None):
        super().__init__(checked)
        self.name = name
        self.a = Assembler()
        self.serial = 0
        self.loop = self.fresh()
        self.loop_targets = []

    def fresh(self):
        self.serial += 1
        return f".{self.name}.{self.serial}"

    def lower(self, params, body):
        a = self.a
        frame = (8 * (len(params) + slots(body)) + 15) & ~15
        if frame > 4080:
            body.token.error("This function needs too many values at once. Split it into smaller functions.")
        a.label("fn_" + self.name)
        # Check the proposed stack pointer before writing to the new frame.
        a.sub_imm(9, SP, frame)
        a.sub_imm(9, 9, 16)
        a.cmp(9, 28)
        a.b_cond("lo", "err_stack")
        a.stp_pre(FP, LR, SP, -16)
        a.add_imm(FP, SP, 0)
        if frame:
            a.sub_imm(SP, SP, frame)
        a.label(self.loop)
        env = {}
        for i, param in enumerate(params):
            a.str(i, SP, 8 * i)
            env[param.text] = i
            if self.enabled and self.arguments[self.name][i] >= 0:
                self.live.append(i)
        self.expr(body, env, len(params), tail=True)
        self.finish_scope(0)
        if frame:
            a.add_imm(SP, SP, frame)
        a.ldp_post(FP, LR, SP, 16)
        a.ret()
        self.emit_tables()
        return a

    def expr(self, node, env, free, tail=False):
        a = self.a
        kind, tok, args = node.kind, node.token, node.args
        if kind in ("integer", "boolean", "minimum"):
            a.mov_imm(0, MIN if kind == "minimum" else integer_value(tok))
        elif kind == "unit":
            a.mov_imm(0, 0)
        elif kind == "text":
            a.adr(0, tok.text)
        elif kind == "variable":
            a.ldr(0, SP, 8 * env[tok.text])
            if self.owns(node):
                if tail and env[tok.text] in self.live:
                    # Move this final result out of its owner slot. Other
                    # paths still execute the same cleanup with a null slot.
                    a.str(ZR, SP, 8 * env[tok.text])
                else:
                    a.bl("rt_retain")
        elif kind == "block":
            marker = len(self.live)
            local = env.copy()
            for i, child in enumerate(args):
                if child.kind in ("let", "var"):
                    self.expr(child.args[0], local, free)
                    a.str(0, SP, 8 * free)
                    local[child.token.text] = free
                    if self.owns(child.args[0]):
                        self.live.append(free)
                    free += 1
                else:
                    self.expr(child, local, free, tail and i == len(args) - 1)
                    if i != len(args) - 1 and self.owns(child):
                        a.bl("rt_drop")
            self.finish_scope(marker)
            if not args or args[-1].kind in ("let", "var"):
                a.mov_imm(0, 0)
        elif kind == "assign":
            if self.update_in_place(tok, args[0], env, free):
                return
            self.expr(args[0], env, free)
            if self.owns(args[0]):
                self.release([env[tok.text]])
            a.str(0, SP, 8 * env[tok.text])
            a.mov_imm(0, 0)
        elif kind in ("for_to", "for_until"):
            self.range_loop(node, env, free)
        elif kind in ("for_in", "map", "filter", "fold"):
            self.sequence_loop(node, env, free)
        elif kind == "while":
            test, done = self.fresh(), self.fresh()
            a.label(test)
            self.expr(args[0], env, free)
            a.cmp(0, ZR)
            a.b_cond("eq", done)
            self.loop_body(args[1], env, free, test, done)
            a.b(test)
            a.label(done)
            a.mov_imm(0, 0)
        elif kind in ("continue", "break"):
            if not self.loop_targets:
                tok.error(f"Use '{kind}' inside a loop.")
            advance, done, marker = self.loop_targets[-1]
            self.release(self.live[marker:], save=False)
            a.b(advance if kind == "continue" else done)
        elif kind == "pack":
            self.pack(args, env, free)
        elif kind == "read":
            # A direct field read borrows the binding until the load.
            parent = args[0]
            borrowed = parent.kind == "variable"
            if borrowed:
                a.ldr(0, SP, 8 * env[parent.token.text])
            else:
                self.expr(parent, env, free)
                if self.owns(parent):
                    a.mov(25, 0)
            a.ldr(9, 0, 8)
            a.ldr(0, 9, self.offset(9, 8 * int(tok.text)))
            if self.owns(node):
                a.bl("rt_retain")
            if not borrowed and self.owns(parent):
                a.mov(24, 0)
                a.mov(0, 25)
                a.bl("rt_drop")
                a.mov(0, 24)
        elif kind == "negate":
            self.expr(args[0], env, free)
            a.subs(0, ZR, 0)
            a.b_cond("vs", "err_overflow")
        elif kind == "not":
            self.expr(args[0], env, free)
            a.mov_imm(9, 1)
            a.sub(0, 9, 0)  # Bool is always 0 or 1
        elif kind == "if":
            yes, done = self.fresh(), self.fresh()
            cond = args[0]
            if cond.kind == "binary" and cond.token.text in COMPARISONS:
                self.operands(cond.args, env, free)
                a.cmp(9, 0)
                a.b_cond(_COND[cond.token.text], yes)
            else:
                self.expr(cond, env, free)
                a.cmp(0, ZR)
                a.b_cond("ne", yes)
            self.expr(args[2], env, free, tail)
            a.b(done)
            a.label(yes)
            self.expr(args[1], env, free, tail)
            a.label(done)
        elif kind == "binary" and tok.text in ("and", "or"):
            done = self.fresh()
            self.expr(args[0], env, free)
            a.cmp(0, ZR)
            a.b_cond("eq" if tok.text == "and" else "ne", done)
            self.expr(args[1], env, free)
            a.label(done)
        elif kind == "binary":
            self.operands(args, env, free)
            self.binary(tok.text)
        elif kind in ("call", "native"):
            # Every staged argument is an owner until transferred to a
            # callee or dropped after a native operation borrows it.
            marker = len(self.live)
            for i, arg in enumerate(args):
                slot = free + i
                # Native calls may borrow stable locals. No later expression
                # may overwrite the source while a borrowed input is live.
                if (kind == "native" and arg.kind == "variable" and
                        all(x.kind in ("integer", "boolean", "variable", "text")
                            for x in args[i + 1:])):
                    a.ldr(0, SP, 8 * env[arg.token.text])
                else:
                    self.expr(arg, env, slot)
                    if self.owns(arg):
                        self.live.append(slot)
                a.str(0, SP, 8 * slot)
            again = kind == "call" and tail and tok.text == self.name
            if again:
                self.release(self.live[:marker], save=False)
            for i in range(len(args)):
                a.ldr(i, SP, 8 * (free + i))
            if kind == "native":
                a.bl(tok.text)
                self.native_result(node, free)
                self.finish_scope(marker)
            else:
                del self.live[marker:]  # user functions take ownership
                if again:
                    a.b(self.loop)
                else:
                    a.bl("fn_" + tok.text)
        else:
            raise AssertionError(kind)

    def offset(self, base, displacement):
        """Fold a displacement into a scratch base if it exceeds LDR/STR imm12."""
        if displacement <= 32760:
            return displacement
        self.a.mov_imm(10, displacement)
        self.a.add(base, base, 10)
        return 0

    def pack(self, args, env, free):
        """Keep only the header address on the stack while filling the payload."""
        a = self.a
        a.mov_imm(0, 24 + len(args) * 8)
        a.bl("rt_alloc")
        a.mov_imm(9, len(args))
        a.str(9, 0)
        a.add_imm(9, 0, 24)
        a.str(9, 0, 8)
        a.str(ZR, 0, 16)
        a.str(0, SP, 8 * free)
        self.pack_layout(args)
        if self.enabled:
            self.live.append(free)
        for i, child in enumerate(args):
            self.expr(child, env, free + 1)
            a.ldr(9, SP, 8 * free)
            a.str(0, 9, self.offset(9, 24 + 8 * i))
        a.ldr(0, SP, 8 * free)
        if self.enabled:
            self.live.pop()  # new aggregate moves into the result register

    def loop_body(self, body, env, free, advance, done):
        self.loop_targets.append((advance, done, len(self.live)))
        self.expr(body, env, free)
        self.loop_targets.pop()

    def range_loop(self, node, env, free):
        """Keep the counter, bound and step in slots across body calls."""
        a = self.a
        test, descending, body, advance, done = (self.fresh() for _ in range(5))
        current, bound, step = (8 * (free + i) for i in range(3))
        for i, arg in enumerate(node.args[:-1]):
            self.expr(arg, env, free + i)
            a.str(0, SP, 8 * (free + i))
        a.cmp(0, ZR)
        a.b_cond("eq", "err_step")
        inclusive = node.kind == "for_to"
        a.label(test)
        a.ldr(9, SP, current)
        a.ldr(10, SP, bound)
        a.ldr(11, SP, step)
        a.cmp(11, ZR)
        a.b_cond("lt", descending)
        a.cmp(9, 10)
        a.b_cond("gt" if inclusive else "ge", done)
        a.b(body)
        a.label(descending)
        a.cmp(9, 10)
        a.b_cond("lt" if inclusive else "le", done)
        a.label(body)
        local = {**env, node.token.text: free}
        self.loop_body(node.args[3], local, free + 3, advance, done)
        a.label(advance)
        a.ldr(9, SP, current)
        a.ldr(10, SP, step)
        a.adds(9, 9, 10)
        # The next mathematical value is outside every representable bound.
        a.b_cond("vs", done)
        a.str(9, SP, current)
        a.b(test)
        a.label(done)
        a.mov_imm(0, 0)

    def sequence_loop(self, node, env, free):
        """Walk the original sequence once, even if its variable is rebound."""
        a = self.a
        test, done = self.fresh(), self.fresh()
        cursor, remaining, state = (8 * (free + i) for i in range(3))
        source = node.args[0]
        packed = source.kind == "byte_items"
        width = 1 if packed else 8
        load = a.ldrb if packed else a.ldr
        self.expr(source.args[0] if packed else source, env, free)
        marker = len(self.live)
        if self.owns(source.args[0] if packed else source):
            a.str(0, SP, 8 * (free + 3))
            self.live.append(free + 3)
        a.ldr(9, 0, 0)
        a.ldr(10, 0, 8)
        a.str(9, SP, remaining)
        a.str(10, SP, cursor)
        if node.kind == "fold":
            self.expr(node.args[1], env, free + 4)
            a.str(0, SP, state)
        elif node.kind in ("map", "filter"):
            # Capacity is the input length. Filtering can only shorten it.
            a.mov_imm(10, 8)
            a.mul(0, 9, 10)
            a.add_imm(0, 0, 24)
            a.bl("rt_alloc")
            a.str(ZR, 0)
            a.add_imm(9, 0, 24)
            a.str(9, 0, 8)
            a.str(ZR, 0, 16)
            a.str(0, SP, state)
            if self.layout(node) == SEQUENCE:
                self.set_layout(SEQUENCE)
        a.label(test)
        a.ldr(9, SP, remaining)
        a.cmp(9, ZR)
        a.b_cond("eq", done)
        a.ldr(10, SP, cursor)
        load(11, 10)
        # Advance before evaluation so 'continue' goes directly to the test.
        a.sub_imm(9, 9, 1)
        a.add_imm(10, 10, width)
        a.str(9, SP, remaining)
        a.str(10, SP, cursor)
        if node.kind == "for_in":
            a.str(11, SP, state)
            local = {**env, node.token.text: free + 2}
            self.loop_body(node.args[1], local, free + 4, test, done)
        elif node.kind == "fold":
            if self.enabled and self.arguments[node.token.text][1] >= 0:
                a.mov(0, 11)
                a.bl("rt_retain")
            a.ldr(0, SP, state)  # move the current accumulator
            a.mov(1, 11)
            a.bl("fn_" + node.token.text)
            a.str(0, SP, state)
        else:
            a.mov(0, 11)
            if self.enabled and self.arguments[node.token.text][0] >= 0:
                a.bl("rt_retain")
            a.bl("fn_" + node.token.text)
            if node.kind == "filter":
                a.cmp(0, ZR)
                a.b_cond("eq", test)
                # The predicate returns a bool. Recover the original item.
                a.ldr(10, SP, cursor)
                a.sub_imm(10, 10, width)
                load(0, 10)
                if self.layout(node) == SEQUENCE:
                    a.bl("rt_retain")
            a.ldr(9, SP, state)
            a.ldr(10, 9)
            a.mov_imm(11, 8)
            a.mul(11, 11, 10)
            a.add(11, 9, 11)
            a.str(0, 11, 24)
            a.add_imm(10, 10, 1)
            a.str(10, 9)
        a.b(test)
        a.label(done)
        if node.kind == "for_in":
            a.mov_imm(0, 0)
        else:
            a.ldr(0, SP, state)
        self.finish_scope(marker)

    def operands(self, args, env, free):
        self.expr(args[0], env, free)
        self.a.str(0, SP, 8 * free)
        self.expr(args[1], env, free + 1)
        self.a.ldr(9, SP, 8 * free)

    def binary(self, op):
        # Operands are x9 (left), x0 (right). The result overwrites x0.
        a = self.a
        if op in ("+", "-"):
            (a.adds if op == "+" else a.subs)(0, 9, 0)
            a.b_cond("vs", "err_overflow")
        elif op == "*":
            # A signed product fits if its top half repeats the low half's sign.
            a.smulh(10, 9, 0)
            a.mul(0, 9, 0)
            a.asr(11, 0, 63)
            a.cmp(10, 11)
            a.b_cond("ne", "err_overflow")
        elif op in ("/", "%"):
            a.cmp(0, ZR)
            a.b_cond("eq", "err_divzero")
            if op == "/":
                # A64 SDIV returns MIN for MIN / -1. Tachyon must trap instead.
                divide = self.fresh()
                a.mov_imm(10, MIN)
                a.cmp(9, 10)
                a.b_cond("ne", divide)
                a.add_imm(10, 0, 1)
                a.cmp(10, ZR)
                a.b_cond("eq", "err_overflow")
                a.label(divide)
                a.sdiv(0, 9, 0)
            else:
                a.sdiv(10, 9, 0)
                a.msub(0, 10, 0, 9)
        else:
            done = self.fresh()
            a.cmp(9, 0)
            a.mov_imm(0, 1)
            a.b_cond(_COND[op], done)
            a.mov_imm(0, 0)
            a.label(done)
