"""Vulcan optimises checked Tachyon trees without changing which operations trap."""

import copy
import operator

from .frontend import MAX, MIN, Node, Token, integer_value


_OPS = {
    "+": operator.add, "-": operator.sub, "*": operator.mul,
    "==": operator.eq, "!=": operator.ne, "<": operator.lt,
    "<=": operator.le, ">": operator.gt, ">=": operator.ge,
}
_LOOPS = {"for_to", "for_until", "for_in", "while"}
_STATEMENTS = _LOOPS | {"let", "var", "assign", "unpack", "break", "continue"}


def _literal(token, value):
    kind = "boolean" if isinstance(value, bool) else "integer"
    return Node(kind, Token(str(int(value)), token.line, token.column))


def _binary(token, left, right, *, typed=False):
    op = token.text
    a = int(left.token.text) if left.kind == "integer" else None
    b = int(right.token.text) if right.kind == "integer" else None
    if a is not None and b is not None:
        if op in ("/", "%"):
            if b == 0:
                return Node("binary", token, (left, right))
            # Python // rounds down. Tachyon truncates toward zero.
            quotient = abs(a) // abs(b)
            if (a < 0) != (b < 0):
                quotient = -quotient
            value = quotient if op == "/" else a - quotient * b
        else:
            value = _OPS[op](a, b)
        if MIN <= value <= MAX:
            return _literal(token, value)

    # A mixed-width operation may widen a value even in x + 0. Adding
    # positive zero can also change the sign bit of negative floating zero.
    if typed:
        return Node("binary", token, (left, right))
    # Never discard a nonconstant operand, even in 0 * expr or expr % 1.
    if (op in ("+", "-") and b == 0) or (op in ("*", "/") and b == 1):
        return left
    if (op == "+" and a == 0) or (op == "*" and a == 1):
        return right
    return Node("binary", token, (left, right))


def _needs_context(node, reserved):
    """An else branch may infer a type from the first branch on rechecking."""
    if id(node) in reserved:
        return True
    if node.kind in ("map", "list") and not node.args:
        return True
    if (node.kind == "call" and not node.args
            and node.token.text in ("list", "array", "deque", "set")):
        return True
    if node.kind in ("call", "variable") and node.token.text in ("None", "Ok", "Err"):
        return True
    return any(_needs_context(child, reserved) for child in node.args)


def _fold(node, constants, reserved, *, keep_block=False):
    """Propagate only immutable scalar bindings. Preserve every effect in order."""
    kind, token, args = node.kind, node.token, node.args
    if kind == "integer":
        return _literal(token, integer_value(token))
    if kind == "minimum":
        return _literal(token, MIN)
    if kind == "variable":
        return constants.get(token.text, node)
    if kind == "block":
        local = constants.copy()
        steps = []
        for step in args:
            folded = _fold(step, local, reserved)
            name = step.token.text
            if step.kind in ("let", "var", "assign"):
                local.pop(name, None)
                if (step.kind == "let" and name not in reserved
                        and folded.args[0].kind in ("integer", "boolean")):
                    local[name] = folded.args[0]
                    continue
            elif step.kind == "unpack":
                for target in step.args[:-1]:
                    local.pop(target.token.text, None)
            steps.append(folded)
        if len(steps) == 1 and not keep_block and steps[0].kind not in _STATEMENTS:
            return steps[0]
        return Node("block", token, tuple(steps))
    if kind in ("arm", "unpack"):
        # The children before the final expression declare names. Never turn
        # those names into literals, including when they match an outer name.
        scope = constants
        if kind == "arm":
            scope = constants.copy()
            for target in args[:-1]:
                scope.pop(target.token.text, None)
        return Node(kind, token, (*args[:-1], _fold(args[-1], scope, reserved)))
    if kind in _LOOPS:
        inputs = tuple(_fold(x, constants, reserved) for x in args[:-1])
        scope = constants.copy()
        if kind != "while":
            scope.pop(token.text, None)
        body = _fold(args[-1], scope, reserved, keep_block=True)
        return Node(kind, token, (*inputs, body))
    if kind == "if":
        test = _fold(args[0], constants, reserved)
        if len(args) == 2:
            # A guard is a statement even when its body has a value.
            body = _fold(args[1], constants, reserved, keep_block=True)
            return Node(kind, token, (test, body))
        if test.kind == "boolean" and test.token.text == "1":
            return _fold(args[1], constants, reserved)
        no = _fold(args[2], constants, reserved)
        if test.kind == "boolean" and not _needs_context(args[2], reserved):
            return no
        yes = _fold(args[1], constants, reserved)
        return Node(kind, token, (test, yes, no))
    if kind in ("negate", "not"):
        value = _fold(args[0], constants, reserved)
        if kind == "not" and value.kind == "boolean":
            return _literal(token, value.token.text == "0")
        if kind == "negate" and value.kind == "integer" and int(value.token.text) != MIN:
            return _literal(token, -int(value.token.text))
        return Node(kind, token, (value,))
    if kind == "binary":
        left = _fold(args[0], constants, reserved)
        if token.text in ("and", "or"):
            if left.kind == "boolean":
                if (left.token.text == "1") == (token.text == "or"):
                    return left
                return _fold(args[1], constants, reserved)
            # Even when the right side is a constant the left side may trap.
            return Node(kind, token, (left, _fold(args[1], constants, reserved)))
        typed = any(id(x) in reserved for x in args)
        return _binary(token, left, _fold(args[1], constants, reserved), typed=typed)
    # Leave calls, allocations, indexing, mutation and control flow in place.
    # Only fold their input expressions. In particular, never copy a list or
    # record literal to multiple use sites or drop an unused checked access.
    if not args:
        return node
    return Node(kind, token, tuple(_fold(arg, constants, reserved) for arg in args))


def optimise(functions):
    """Follow calls after folding, preserving source order even for recursive groups."""
    pending = ["main"]
    live = {}
    # A variable token can name a callback or the type in Status.Paid.
    reserved = set(functions) | set(getattr(functions, "declarations", ()))
    # A typed binding may convert the assigned value or trap, even if its
    # source was a plain integer. Keep such bindings in their original scope.
    reserved.update(t.text for t in getattr(functions, "annotations", ()))
    reserved.update(getattr(functions, "preserve", ()))
    while pending:
        key = pending.pop()
        if key in live:
            continue
        name, params, body = functions[key]
        body = _fold(body, {}, reserved)
        live[key] = (name, params, body)
        stack = [body]
        while stack:
            node = stack.pop()
            if node.kind in ("call", "variable") and node.token.text in functions:
                pending.append(node.token.text)
            stack.extend(node.args[-1:] if node.kind in ("arm", "unpack") else node.args)
    # Keep type declarations and annotations for the second checker pass.
    result = copy.copy(functions)
    result.clear()
    result.update((key, live[key]) for key in functions if key in live)
    return result
