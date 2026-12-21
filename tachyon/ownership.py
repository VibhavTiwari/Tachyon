"""Deterministic ownership in generated code.

A managed expression produces one owned reference. A binding, user function
parameter, return or aggregate slot consumes it. Native primitives borrow
inputs for the duration of a call. Only aliases of immutable values require
a retain. Destruction follows lexical control flow, including early exits.
"""
import struct

from .drop import LEAF, SEQUENCE, MAP, VIEW, FIELDS

SP = ZR = 31
SAVED = 24  # reserved across the call to rt_drop
_VIEWS = {"rt_slice", "rt_pop", "rt_pop_front", "rt_byte_slice", "rt_byte_pop",
          "rt_byte_pop_front", "rt_reshape", "rt_flatten"}
_MAY_ALIAS = {"rt_insert", "rt_remove", "rt_delete"}
_BORROW = {"rt_get", "rt_get_or", "rt_lookup", "rt_lookup_or",
           "rt_at", "rt_last", "rt_tensor_require"}


class Ownership:
    def __init__(self, checked):
        self.enabled = checked is not None
        self.layouts = checked.layouts if checked else {}
        self.arguments = checked.arguments if checked else {}
        self.live = []
        self.tables = {}

    def layout(self, node):
        """Source nodes are typed. Compiler-generated wrappers inherit ownership."""
        if not self.enabled:
            return -1
        if id(node) in self.layouts:
            return self.layouts[id(node)]
        if node.kind == "block" and node.args:
            return self.layout(node.args[-1])
        if node.kind == "if":
            return self.layout(node.args[1])
        if node.kind == "pack":
            return LEAF
        if node.kind == "native":
            name = node.token.text
            if name in ("rt_get", "rt_lookup"):
                # Safe [] lookup builds a synthetic Some(entry).
                return LEAF if self.layout(node.args[0]) in (SEQUENCE, MAP) else -1
            if name == "rt_tensor_require":
                return self.layout(node.args[0])
            if name in {"rt_unbytes", "rt_byte_slice", "rt_keys", "rt_tensor_cast"}:
                return LEAF
        return -1

    def owns(self, node):
        return self.layout(node) >= 0

    def release(self, slots, *, save=True):
        """Drop a known sequence of stack slots in reverse construction order."""
        if not slots:
            return
        a = self.a
        if save:
            a.mov(SAVED, 0)
        for slot in reversed(slots):
            a.ldr(0, SP, 8 * slot)
            a.bl("rt_drop")
        if save:
            a.mov(0, SAVED)

    def finish_scope(self, marker):
        self.release(self.live[marker:])
        del self.live[marker:]

    def set_layout(self, mode):
        a = self.a
        a.sub_imm(9, 0, 24)
        a.mov_imm(10, mode)
        a.str(10, 9)

    def pack_layout(self, args):
        """Move nested values into place. Unfinished fields must be droppable."""
        if not self.enabled:
            return
        fields = tuple(i * 8 for i, arg in enumerate(args) if self.owns(arg))
        if not fields:
            return
        a = self.a
        if len(fields) == len(args):
            self.set_layout(SEQUENCE)
        else:
            self.set_layout(FIELDS)
            if fields not in self.tables:
                self.tables[fields] = self.fresh()
            a.adr(10, self.tables[fields])
            a.str(10, 9, 8)
        # An exit from an initializer can skip subsequent fields.
        if self.loop_targets:
            for offset in fields:
                a.mov(9, 0)
                a.str(ZR, 9, self.offset(9, 24 + offset))

    def emit_tables(self):
        for fields, label in self.tables.items():
            self.a.literal(bytes(-self.a.pos % 8))
            self.a.label(label)
            self.a.literal(struct.pack("<" + "Q" * (len(fields) + 1), len(fields), *fields))

    def native_result(self, node, free):
        """Acquire returned aliases and adopt any pointers in shallow copies."""
        name = node.token.text
        mode = self.layout(node)
        if mode < 0:
            return
        a = self.a
        if name in _BORROW:
            a.bl("rt_retain")
            return
        if name in _VIEWS:
            self.set_layout(VIEW)
            a.ldr(10, SP, 8 * free)
            # Point at the underlying allocation directly, even for a slice
            # of a slice. Repeated pop operations retain only one buffer.
            owner = self.fresh()
            a.sub_imm(11, 10, 24)
            a.ldr(12, 11)
            a.mov_imm(13, VIEW)
            a.cmp(12, 13)
            a.b_cond("ne", owner)
            a.ldr(10, 11, 8)
            a.label(owner)
            a.str(10, 9, 8)
            a.bl("rt_adopt")
            return
        if name in _MAY_ALIAS:
            copied, done = self.fresh(), self.fresh()
            a.ldr(9, SP, 8 * free)
            a.cmp(0, 9)
            a.b_cond("ne", copied)
            a.bl("rt_retain")
            a.b(done)
            a.label(copied)
        if mode in (SEQUENCE, MAP):
            self.set_layout(mode)
            a.bl("rt_adopt")
        if name in _MAY_ALIAS:
            a.label(done)

    def update_in_place(self, target, value, env, free):
        """Reuse a unique scalar buffer for xs = xs.update(index, item).

        A live view keeps a second owner of its backing store. A view itself
        can be unique without owning the original allocation. Check both.
        """
        if (not self.enabled or value.kind != "native" or
                value.token.text not in ("rt_update", "rt_byte_update") or
                self.layout(value) != LEAF):
            return False
        receiver, index, item = value.args
        if receiver.kind != "variable" or receiver.token.text != target.text:
            return False
        # A nested assignment could replace the source before this write.
        pending = [index, item]
        while pending:
            step = pending.pop()
            if step.kind == "assign" and step.token.text == target.text:
                return False
            pending.extend(step.args)
        a = self.a
        old = env[target.text]
        copy, done = self.fresh(), self.fresh()
        self.expr(index, env, free + 1)
        a.str(0, SP, 8 * (free + 1))
        self.expr(item, env, free + 2)
        a.mov(2, 0)
        a.ldr(1, SP, 8 * (free + 1))
        a.ldr(0, SP, old * 8)
        a.sub_imm(9, 0, 32)
        a.ldr(10, 9)
        a.mov_imm(11, 1)
        a.cmp(10, 11)
        a.b_cond("ne", copy)
        a.ldr(10, 9, 8)
        a.cmp(10, ZR)
        a.b_cond("ne", copy)
        byte = value.token.text == "rt_byte_update"
        if byte:
            a.mov_imm(9, 255)
            a.cmp(2, 9)
            a.b_cond("hi", "err_byte")
        a.ldr(9, 0)
        a.cmp(1, 9)
        a.b_cond("cs", "err_bounds")
        a.ldr(9, 0, 8)
        if not byte:
            a.mov_imm(10, 8)
            a.mul(1, 1, 10)
        a.add(9, 9, 1)
        (a.strb if byte else a.str)(2, 9)
        a.b(done)
        a.label(copy)
        a.bl(value.token.text)
        self.release([old])
        a.str(0, SP, old * 8)
        a.label(done)
        a.mov_imm(0, 0)
        return True
