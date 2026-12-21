"""Types and private IR constructors shared by the checker and native library."""
from dataclasses import dataclass

from .frontend import Node, Token
from .numeric import DTYPE


@dataclass(frozen=True)
class Type:
    name: str
    args: tuple = ()

    def __str__(self):
        if self.args:
            return f"{self.name}[{', '.join(map(str, self.args))}]"
        return self.name


INT, BOOL, TEXT, UNIT, BYTES = map(Type, ("Int", "Bool", "String", "Unit", "Bytes"))
TENSOR = Type("Tensor", (INT,))
ALIASES = {"Int64": "Int", "Float": "Float64"}
NUMERIC = tuple(Type(name) for name in DTYPE)
FLOATS = tuple(kind for kind in NUMERIC if "Float" in kind.name)
INTEGERS = tuple(kind for kind in NUMERIC if kind not in FLOATS)
# Maps and sets compare bits. That is not numeric equality for floating point.
SCALARS = (*INTEGERS, BOOL, TEXT)
PRINTABLE = (*SCALARS, *FLOATS)
SEQUENCES = {"List", "Array", "Slice", "Deque", "Bytes"}
ELEMENTS = SEQUENCES | {"Heap", "Set"}
ARITIES = {k: 1 for k in ELEMENTS - {"Bytes"}}
ARITIES.update({"Map": 2, "Option": 1, "Result": 2, "Tuple": None})
BUILTINS = {t.name for t in (*PRINTABLE, UNIT, BYTES, TENSOR)} | set(ARITIES) | set(ALIASES)


def scalar_output(kind):
    if kind in NUMERIC and kind != INT:
        return DTYPE[kind.name]
    return {INT: True, TEXT: "text", BOOL: "bool", UNIT: False}[kind]


def ty(name, *args):
    return Type(name, args)


def item_type(t):
    return INT if t == BYTES else t.args[0]


def token(at, text):
    return Token(str(text), at.line, at.column)


def integer(at, n):
    return Node("integer", token(at, n))


def native(at, label, *nodes):
    return Node("native", token(at, "rt_" + label), tuple(nodes))


def read(at, seq, index):
    return Node("read", token(at, index), (seq,))


def pack(at, values):
    return Node("pack", at, tuple(values))


def require(actual, expected, at):
    if actual == expected:
        return
    if actual.name == "Option" and actual.args[0] == expected:
        at.error("This item might be missing. Use 'match' to handle Some(value) and None, "
                 "or use get_or with a fallback.")
    if expected == BOOL:
        at.error("This needs a yes or no answer. Try a comparison like 'count > 0'.")
    if expected == INT:
        at.error(f"This needs a whole number. You gave it a {actual}.")
    at.error(f"This needs {expected}. You gave it {actual}.")


def inputs(at, args, n):
    if len(args) != n:
        noun = "input" if n == 1 else "inputs"
        at.error(f"'{at.text}' needs {n} {noun}. You gave it {len(args)}.")


def bind(env, name, typ, mutable=False):
    if name.text in env:
        name.error(f"'{name.text}' already has a value here. Pick a different name.")
    if typ == UNIT:
        name.error("This step doesn't return a value. Use it on its own line.")
    env[name.text] = typ, mutable


def annotation(src, at, spelling):
    """Resolve canonical type names, including nested collection types."""
    name, bracket, tail = spelling.partition("[")
    name = ALIASES.get(name, name)
    if name not in BUILTINS and name not in src.records and name not in src.enums:
        at.error(f"There's no type called '{name}'. Check the spelling or define it first.")
    parts = []
    if bracket:
        start = depth = 0
        for i, c in enumerate(tail):
            if depth == 0 and c in ",]":
                part = tail[start:i]
                if name == "Tensor" and parts:
                    if not part.isdecimal():
                        at.error("Give each tensor axis a size, like Tensor[Float32, 2, 3].")
                    parts.append(int(part))
                elif part.isdecimal():
                    at.error("Put the type first, like Tensor[Int, 2, 3].")
                else:
                    parts.append(annotation(src, at, part))
                start = i + 1
            depth += (c == "[") - (c == "]")
    if name == "Tensor":
        # Preserve the earlier spelling for a tensor with integer elements.
        if not parts:
            return TENSOR
        if parts[0] == UNIT:
            at.error("A tensor needs an element type with a value. Try Tensor[Int].")
        return Type(name, tuple(parts))
    arity = ARITIES.get(name, 0)
    if name == "Tuple" and len(parts) < 2:
        at.error("A tuple needs at least two types. Try Tuple[Int, String].")
    if arity is not None and len(parts) != arity:
        at.error(f"'{name}' needs {arity} type inputs. You gave it {len(parts)}.")
    if UNIT in parts:
        at.error("Use a type that has a value instead of Unit.")
    if name == "Heap" and parts[0] != INT:
        at.error("Heaps currently hold whole numbers.")
    if name in ("Map", "Set") and parts[0] not in SCALARS:
        at.error("Use whole numbers, strings or booleans as keys or set members.")
    return Type(name, tuple(parts))
