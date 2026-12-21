"""Check scalar conversions and shape-polymorphic tensor operations.

All shape and index arguments lower to ordinary lists. A dynamically built
shape therefore takes the same native path as a sequence of literal axes.
"""
from .frontend import COMPARISONS
from .numeric import DTYPE, float_bits
from .typesystem import (
    ALIASES, BOOL, BYTES, FLOATS, INT, INTEGERS, NUMERIC, SEQUENCES, UNIT,
    Type, inputs, integer, item_type, native, pack, require, ty,
)


_AXES = ty("List", INT)
_FLOAT = Type("Float64")
_OPS = {
    "+": "add", "-": "sub", "*": "mul", "/": "div", "%": "mod",
    "<": "lt", "<=": "le", ">": "gt", ">=": "ge", "==": "eq", "!=": "ne",
}
_TENSOR_CALLS = {
    "tensor", "reshape", "fill", "at", "shape", "rank", "dim", "rows", "cols",
    "transpose", "permute", "flatten", "sum", "add", "tensor_add", "matmul",
    "quantize", "dequantize",
}


def decimal(at):
    try:
        bits = float_bits(at.text)
    except ValueError as error:
        at.error(str(error))
    return _FLOAT, integer(at, bits)


def _dtype(at, typ):
    return integer(at, DTYPE[typ.name])


def _cast(at, value, src, dst, *, tensor=False):
    if src == dst:
        return value
    if src not in NUMERIC or dst not in NUMERIC:
        at.error(f"Can't convert {src} to {dst}. Use two numeric types.")
    return native(at, "tensor_cast" if tensor else "num_cast",
                  value, _dtype(at, src), _dtype(at, dst))


def contextual(at, kind, value, expected):
    """Resolve an expected type without re-evaluating the input expression."""
    if expected is None or expected == kind:
        return kind, value
    if kind in NUMERIC and expected in NUMERIC:
        # A decimal never silently loses its fractional part. Use Int(...) etc.
        if kind in FLOATS and expected in INTEGERS:
            return kind, value
        return expected, _cast(at, value, kind, expected)
    if kind.name == expected.name == "Tensor":
        src, dst = kind.args[0], expected.args[0]
        if src in FLOATS and dst in INTEGERS:
            at.error(f"This tensor holds decimals. Use {dst}(data) if you want to discard their fractional parts.")
        shape = expected.args[1:]
        if shape and shape != kind.args[1:]:
            if kind.args[1:]:
                at.error(f"The tensor shape is {kind.args[1:]}. This needs {shape}.")
            axes = pack(at, [integer(at, n) for n in shape])
            value = native(at, "tensor_require", value, axes)
        if src in NUMERIC and dst in NUMERIC:
            value = _cast(at, value, src, dst, tensor=True)
        else:
            require(src, dst, at)
        return expected, value
    return kind, value


def tensor_hints(name, args, expected):
    """Propagate element annotations into literal values before inferring lists.

    Calls and variables can hide additional levels of nesting. In that case
    use the type inferred by the checker and convert the completed tensor.
    """
    if not args or name not in ("tensor", "reshape", "fill"):
        return ()
    target = expected.args[0] if expected and expected.name == "Tensor" else None
    if name == "fill":
        return (target,) if target else ()
    value = args[0]
    if value.kind != "list":
        return ()
    if name == "reshape" and target is None and any(x.kind == "list" for x in value.args):
        # Reshape reads one flat sequence, which may itself hold lists.
        return ()
    depth = 1
    if name == "tensor":
        while value.args:
            value = value.args[0]
            if value.kind != "list":
                break
            depth += 1
        if (value.kind in ("variable", "call", "index", "field", "match", "if")
                and value.token.text not in ("Some", "None", "Ok", "Err")):
            return ()
    if target is None:
        # A mixed literal like tensor([1, 2.5]) should infer the same
        # precision regardless of which number appears first.
        pending = [args[0]]
        while pending:
            current = pending.pop()
            if current.kind in ("list", "negate"):
                pending.extend(current.args)
            elif current.kind == "decimal":
                target = _FLOAT
            elif current.kind not in ("integer", "minimum"):
                return ()
    if target is None:
        return ()
    for _ in range(depth):
        target = ty("List", target)
    return (target,)


def numeric_negate(at, kind, value):
    return kind, native(at, "num_neg", value, _dtype(at, kind))


def numeric_binary(at, a, left, b, right):
    """Preserve the element precision for equal operands. Widen mixed numbers."""
    if at.text not in _OPS:
        at.error(f"'{at.text}' needs yes or no answers. Try comparing the numbers first.")
    if a != b:
        common = _FLOAT if a in FLOATS or b in FLOATS else INT
        left = _cast(at, left, a, common)
        right = _cast(at, right, b, common)
        a = common
    if at.text == "%" and a in FLOATS:
        at.error("Use whole numbers on both sides of '%'.")
    result = BOOL if at.text in COMPARISONS else a
    return result, native(at, "num_" + _OPS[at.text], left, right, _dtype(at, a))


def _axes(at, values):
    if len(values) == 1 and values[0][0] == _AXES:
        return values[0][1]
    for actual, node in values:
        if actual != INT:
            node.token.error("Use whole numbers or one List[Int] for the axes.")
    return pack(at, [value for _, value in values])


def _numbers(at, item):
    if item not in NUMERIC:
        at.error(f"'{at.text}' works with numbers. This tensor contains {item}.")
    return _dtype(at, item)


def tensor_call(at, values):
    """Lower numeric and tensor calls, leaving ordinary sequence calls alone."""
    name = at.text
    target = ALIASES.get(name, name)
    if target in DTYPE:
        inputs(at, values, 1)
        src, value = values[0]
        dest = Type(target)
        if src.name == "Tensor":
            result = ty("Tensor", dest, *src.args[1:])
            return result, _cast(at, value, src.args[0], dest, tensor=True)
        return dest, _cast(at, value, src, dest)
    if name not in _TENSOR_CALLS:
        return None
    if not values:
        inputs(at, values, 1)
    src, value = values[0]
    if name == "tensor":
        inputs(at, values, 1)
        if src == UNIT:
            at.error("A tensor needs a value. Try tensor([1, 2]).")
        if src.name == "Tensor":
            return src, value
        if src == BYTES:
            src, value = _AXES, native(at, "unbytes", value)
        depth = 0
        while src.name in ("List", "Array", "Deque", "Slice"):
            src = item_type(src)
            depth += 1
        if depth == 0:
            return ty("Tensor", src), native(at, "fill", value, pack(at, ()))
        return ty("Tensor", src), native(at, "tensor", value, integer(at, depth))
    if name in ("fill", "reshape"):
        if len(values) < 2:
            at.error(f"Give '{name}' a shape. Try {name}(data, [2, 3]).")
        if name == "fill":
            if src == UNIT:
                at.error("Use a value to fill the tensor.")
            item = src
        elif src.name == "Tensor":
            item = src.args[0]
        elif src.name in SEQUENCES:
            item = item_type(src)
            if src == BYTES:
                value = native(at, "unbytes", value)
        else:
            at.error("Reshape a flat list, array, deque, slice, byte sequence or tensor.")
        return ty("Tensor", item), native(at, name, value, _axes(at, values[1:]))
    if src.name != "Tensor":
        if name in ("at", "sum"):
            return None
        at.error(f"'{name}' needs a tensor. You gave it {src}.")
    item = src.args[0]
    if name in ("quantize", "dequantize"):
        if len(values) not in (2, 3):
            at.error(f"Give '{name}' a scale and an optional zero point. Try {name}(data, 0.5, 0).")
        scale_type, scale = values[1]
        scale = _cast(at, scale, scale_type, _FLOAT)
        zero_type, zero = values[2] if len(values) == 3 else (INT, integer(at, 0))
        if zero_type not in INTEGERS:
            at.error("Use a whole number for the zero point.")
        if name == "dequantize":
            require(item, Type("Int8"), at)
            output = _FLOAT
        else:
            output = Type("Int8")
        return (ty("Tensor", output, *src.args[1:]),
                native(at, name, value, scale, zero, _numbers(at, item)))
    if name == "at":
        return item, native(at, "at", value, _axes(at, values[1:]))
    if name == "dim":
        inputs(at, values, 2)
        require(values[1][0], INT, at)
        return INT, native(at, "dim", value, values[1][1])
    if name == "permute":
        inputs(at, values, 2)
        require(values[1][0], _AXES, at)
        return ty("Tensor", item), native(at, "permute", value, values[1][1])
    if name in ("add", "tensor_add", "matmul"):
        inputs(at, values, 2)
        other, operand = values[1]
        if other.name != "Tensor" or item != other.args[0]:
            at.error(f"Use two tensors with the same element type. Here you have {src} and {other}.")
        operation = "matmul" if name == "matmul" else "tensor_add"
        return ty("Tensor", item), native(at, operation, value, operand, _numbers(at, item))
    inputs(at, values, 1)
    if name == "sum":
        return item, native(at, "tensor_sum", value, _numbers(at, item))
    if name == "transpose":
        return ty("Tensor", item), native(at, "transpose", value)
    if name == "flatten":
        return ty("List", item), native(at, "flatten", value)
    return (_AXES if name == "shape" else INT), native(at, name, value)
