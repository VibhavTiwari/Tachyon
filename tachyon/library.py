"""Type-check Tachyon's standard calls and lower them to native operations.

The type checker supplies already checked arguments in evaluation order, with
the receiver first for a dot call. The same operation works as a function.
No user-supplied name is passed to the assembler as an unchecked label.
"""

from .frontend import Node
from .typesystem import (
    BOOL, BYTES, ELEMENTS, INT, SCALARS, SEQUENCES, TENSOR, TEXT, UNIT,
    inputs, integer, item_type, native, pack, require, token, ty,
)


_CONSTRUCTORS = {
    "list": "List", "array": "Array", "deque": "Deque",
    "bytes": "Bytes", "heap": "Heap", "set": "Set",
}
_PRINTERS = {INT: "print", BOOL: "print_bool", TEXT: "print_text"}
_INT_LIST = ty("List", INT)
# Fixed signatures are intentionally separate from operations whose result
# type depends on the collection's keys, values or elements.
_TENSORS = {
    "tensor": ((ty("List", _INT_LIST),), TENSOR, "tensor"),
    "reshape": ((_INT_LIST, INT, INT), TENSOR, "reshape"),
    "matmul": ((TENSOR, TENSOR), TENSOR, "matmul"),
    "add": ((TENSOR, TENSOR), TENSOR, "tensor_add"),
    "tensor_add": ((TENSOR, TENSOR), TENSOR, "tensor_add"),
    "rows": ((TENSOR,), INT, "rows"),
    "cols": ((TENSOR,), INT, "cols"),
    "transpose": ((TENSOR,), TENSOR, "transpose"),
    "flatten": ((TENSOR,), _INT_LIST, "flatten"),
}
_ARITIES = {
    "print": 1, "len": 1, "sum": 1, "first": 1, "front": 1, "peek": 1,
    "last": 1, "back": 1, "pop": 1, "pop_back": 1, "pop_front": 1,
    "keys": 1, "values": 1, "get": 2, "at": 2, "contains": 2, "has": 2,
    "push": 2, "append": 2, "push_back": 2, "push_front": 2, "prepend": 2,
    "insert": 2, "remove": 2, "delete": 2, "slice": 3, "update": 3,
    "get_or": 3, "put": 3,
}


def _convert(at, values):
    target = _CONSTRUCTORS[at.text]
    if not values:
        return (BYTES if target == "Bytes" else ty(target, INT)), pack(at, ())
    inputs(at, values, 1)
    src, node = values[0]
    if src.name not in ELEMENTS:
        at.error(f"'{at.text}' needs a collection of items. You gave it {src}.")
    item = item_type(src)
    if target in ("Heap", "Bytes"):
        require(item, INT, at)
    if target == "Set" and item not in SCALARS:
        at.error("A set can hold whole numbers, strings or booleans.")
    result = BYTES if target == "Bytes" else ty(target, item)
    # Immutable collections can share a backing store if their invariants
    # already hold. New sets, heaps and byte sequences need a native check
    # or a layout change, even when the result will only be read once.
    if src != result:
        if src == BYTES:
            node = native(at, "unbytes", node)
        if target in ("Set", "Heap", "Bytes"):
            node = native(at, at.text, node)
    return result, node


def _option(at, nodes, label, temp):
    """Lower get to a tagged Option without repeating either input."""
    steps = []
    data, key = (temp(at, node, steps) for node in nodes)
    zero = integer(at, 0)
    if label == "lookup":
        valid = native(at, "has", data, key)
    else:
        nonnegative = Node("binary", token(at, ">="), (key, zero))
        in_range = Node("binary", token(at, "<"), (key, native(at, "len", data)))
        valid = Node("binary", token(at, "and"), (nonnegative, in_range))
    value = native(at, label, data, key)
    some = pack(at, (integer(at, 1), value))
    none = pack(at, (zero,))
    branch = Node("if", at, (valid, some, none))
    return Node("block", at, (*steps, branch))


def library(at, values, temp):
    """Return (type, IR) for a supported call, or None for an unknown name."""
    name = at.text
    if name in _CONSTRUCTORS:
        return _convert(at, values)
    if name not in _ARITIES and name not in _TENSORS:
        return None

    nodes = tuple(node for _, node in values)
    types = tuple(t for t, _ in values)
    if name in _TENSORS:
        params, result, label = _TENSORS[name]
        inputs(at, values, len(params))
        for actual, expected in zip(types, params):
            require(actual, expected, at)
        return result, native(at, label, *nodes)

    if name == "at" and types and types[0] == TENSOR:
        inputs(at, values, 3)
        require(types[1], INT, at)
        require(types[2], INT, at)
        return INT, native(at, "at", *nodes)

    inputs(at, values, _ARITIES[name])
    src = types[0]
    domain = src.name
    sequence = domain in SEQUENCES
    mapping = domain == "Map"
    elements = domain in ELEMENTS
    prefix = "byte_" if src == BYTES else ""

    if name == "print":
        if src not in _PRINTERS:
            at.error(f"Print a whole number, a string or a boolean. You gave it {src}.")
        return UNIT, native(at, _PRINTERS[src], *nodes)

    if name == "len" and (elements or mapping or domain in ("Tuple", "Tensor")):
        return INT, native(at, "len", *nodes)
    if name == "sum" and (elements or src == TENSOR):
        if elements:
            require(item_type(src), INT, at)
        return INT, native(at, prefix + "sum", *nodes)

    if name in ("get", "get_or", "at") and (sequence or mapping):
        key, item = src.args if mapping else (INT, item_type(src))
        require(types[1], key, at)
        label = "lookup" if mapping else prefix + "get"
        if name == "get":
            return ty("Option", item), _option(at, nodes, label, temp)
        if name == "get_or":
            require(types[2], item, at)
            label += "_or"
        return item, native(at, label, *nodes)

    if name in ("contains", "has") and (elements or mapping):
        key = src.args[0] if mapping else item_type(src)
        if key not in SCALARS:
            at.error("You can search for a whole number, a string or a boolean.")
        require(types[1], key, at)
        return BOOL, native(at, "has" if mapping else prefix + "contains", *nodes)

    if mapping:
        key, value = src.args
        if name in ("keys", "values"):
            return ty("List", key if name == "keys" else value), native(at, name, *nodes)
        if name in ("put", "delete"):
            require(types[1], key, at)
            if name == "put":
                require(types[2], value, at)
            return src, native(at, name, *nodes)

    if domain == "Set" and name in ("insert", "remove"):
        require(types[1], item_type(src), at)
        return src, native(at, name, *nodes)

    if name in ("front", "first", "peek") and (sequence or domain == "Heap"):
        return item_type(src), native(at, prefix + "get", nodes[0], integer(at, 0))
    if name in ("back", "last") and sequence:
        return item_type(src), native(at, prefix + "last", *nodes)

    if name == "slice" and sequence:
        require(types[1], INT, at)
        require(types[2], INT, at)
        view = native(at, prefix + "slice", *nodes)
        # Slice[Int] has word-sized entries. Copy only the selected bytes.
        if src == BYTES:
            view = native(at, "unbytes", view)
        return ty("Slice", item_type(src)), view

    if name == "update" and sequence:
        require(types[1], INT, at)
        require(types[2], item_type(src), at)
        return src, native(at, prefix + "update", *nodes)

    if domain == "Heap" and name in ("push", "pop"):
        if name == "push":
            require(types[1], INT, at)
        return src, native(at, "heap_" + name, *nodes)

    if domain in ("List", "Deque", "Bytes"):
        if name in ("push", "append", "push_back"):
            require(types[1], item_type(src), at)
            return src, native(at, prefix + "push", *nodes)
        if name in ("pop", "pop_back", "pop_front"):
            label = "pop_front" if name == "pop_front" else "pop"
            return src, native(at, prefix + label, *nodes)
        if name in ("push_front", "prepend"):
            require(types[1], item_type(src), at)
            return src, native(at, prefix + "prepend", *nodes)

    at.error(f"'{name}' doesn't work on {src}. Check the first input.")
