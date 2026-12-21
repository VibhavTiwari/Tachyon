"""Validate all branches and translate source constructs to single-word operations.

Private, unspellable temporaries preserve source evaluation order when a value
is used more than once by the target instruction sequence.
"""
from dataclasses import dataclass
import json

from .tensor_types import contextual, decimal, numeric_binary, numeric_negate, tensor_hints
from .typesystem import NUMERIC, INTEGERS, PRINTABLE, scalar_output
from .diagnostics import undefined, wrong_input_count
from .frontend import Node, integer_value, COMPARISONS
from .typesystem import (BOOL, BYTES, INT, TEXT, UNIT, BUILTINS, ELEMENTS, SCALARS,
                         Type, annotation, bind, inputs, integer,
                         item_type, native, pack, read, require, token, ty)


@dataclass
class Checked:
    functions: dict
    strings: dict
    output: object
    results: dict
    layouts: dict
    arguments: dict


class Checker:
    def __init__(self, program, *, results=None):
        self.src = program
        self.functions = {}
        # Pruning can change traversal order through a recursive cycle.
        # Recheck against the result types proven on the original program.
        self.types = dict(results or {})
        self.strings = {}
        self.records = {}
        self.enums = {}
        self.variants = {}
        self.params = {}
        self.layouts = {}
        self.marked = []
        self.serial = 0
        self.active = set()
        self.recursive = set()
        self.annotations = {k: annotation(program, k, v) for k, v in program.annotations.items()}

    def declarations(self):
        for name, at in self.src.declarations.items():
            if name in BUILTINS or name in self.src:
                at.error(f"The name '{name}' is already in use. Rename this type.")
            if name in self.src.records:
                record = {k: annotation(self.src, at, v) for k, v in self.src.records[name].items()}
                if UNIT in record.values():
                    at.error("A field needs a value. Choose a type other than Unit.")
                self.records[name] = record
            else:
                variants = {}
                for k, parts in self.src.enums[name].items():
                    if (k in self.src or k in self.variants or k in BUILTINS or
                            k in self.src.declarations or k in ("None", "Some", "Ok", "Err", "_")):
                        at.error(f"'{k}' is already in use. Choose a unique name for this case.")
                    self.variants[k] = name
                    variants[k] = tuple(annotation(self.src, at, v) for v in parts)
                    if UNIT in variants[k]:
                        at.error("An enum can only carry values. Remove Unit.")
                self.enums[name] = variants
        for key, (name, params, _) in self.src.items():
            if len(params) > 8:
                name.error("A function can take up to 8 inputs for now. Split it into smaller functions.")
            self.params[key] = tuple(self.annotations.get(p, INT) for p in params)
            if name in self.annotations:
                self.types[key] = self.annotations[name]

    def run(self):
        self.declarations()
        for key in self.src:
            self.function(key)
        result = self.types["main"]
        if result.name == "Option":
            self.src["main"][0].error("This lookup may find nothing. Use 'match' to handle "
                                      "Some(value) and None, or use get_or with a fallback.")
        if result not in (*PRINTABLE, UNIT):
            self.src["main"][0].error(f"Main returns {result}. Return a single value or print the items in a loop.")
        ordered = {key: self.functions[key] for key in self.src}
        arguments = {k: tuple(self.layout(typ) for typ in types)
                     for k, types in self.params.items()}
        return Checked(ordered, self.strings, scalar_output(result), self.types,
                       self.layouts, arguments)

    def managed(self, typ):
        return typ not in (*PRINTABLE, UNIT) and not self.simple_enum(typ)

    def layout(self, typ):
        """-1 is an immediate or static value. Other layouts own storage."""
        if not self.managed(typ):
            return -1
        if typ.name == "Map" and self.managed(typ.args[1]):
            return 2
        if typ.name in (*ELEMENTS, "Tensor") and self.managed(item_type(typ)):
            return 1
        return 0

    def mark(self, node, typ):
        self.marked.append(node)  # Keep node identities stable through lowering.
        self.layouts[id(node)] = self.layout(typ)
        return node

    def function(self, key):
        if key in self.functions:
            return self.types[key]
        if key in self.active:
            self.recursive.add(key)
            return self.types.get(key, INT)
        self.active.add(key)
        name, params, body = self.src[key]
        env = {}
        for p, kind in zip(params, self.params[key]):
            if p.text in env:
                p.error(f"Two inputs are called '{p.text}'. Rename one of them.")
            bind(env, p, kind)
        expected = self.types.get(key)
        # Vulcan may reduce a function to its single result expression.
        if body.kind != "block":
            body = Node("block", body.token, (body,))
        kind, lowered = self.block(body, env, 0, expected=expected)
        if expected is not None:
            require(kind, expected, body.token)
        elif key in self.recursive and kind != INT:
            name.error("Add a return type to this recursive function, for example '-> Bool'.")
        self.functions[key] = (name, params, lowered)
        self.types[key] = kind
        self.active.remove(key)
        return kind

    def temp(self, at, value, steps):
        self.serial += 1
        name = token(at, "$" + str(self.serial))
        steps.append(Node("let", name, (value,)))
        obj = Node("variable", name)
        self.layouts[id(obj)] = self.layouts[id(value)]
        self.marked.append(obj)
        return obj

    def block(self, block, env, depth, *, expected=None, discard=False):
        local = env.copy()
        steps = []
        result = UNIT
        for i, step in enumerate(block.args):
            kind, t, args = step.kind, step.token, step.args
            final = i == len(block.args) - 1
            result = UNIT
            if kind in ("let", "var", "assign"):
                if kind == "assign":
                    if t.text not in local:
                        undefined(t, local)
                    hint, mutable = local[t.text]
                    if not mutable:
                        t.error(f"'{t.text}' is fixed. Use 'var' for a value you want to change.")
                else:
                    hint = self.annotations.get(t)
                typ, value = self.expr(args[0], local, depth, hint)
                if hint is not None:
                    require(typ, hint, t)
                if kind != "assign":
                    bind(local, t, typ, kind == "var")
                steps.append(Node(kind, t, (value,)))
            elif kind == "unpack":
                typ, value = self.expr(args[-1], local, depth)
                if typ.name != "Tuple" or len(typ.args) != len(args) - 1:
                    t.error("Use one name for each item in the tuple.")
                obj = self.temp(t, value, steps)
                for j, (var, field) in enumerate(zip(args[:-1], typ.args)):
                    if var.token.text != "_":
                        bind(local, var.token, field)
                        steps.append(Node("let", var.token, (self.mark(read(t, obj, j), field),)))
            elif kind in ("continue", "break"):
                if depth == 0:
                    t.error(f"Use '{kind}' inside a loop.")
                steps.append(step)
            elif kind in ("for_to", "for_until", "for_in", "while"):
                control = [self.expr(x, local, depth) for x in args[:-1]]
                inner = local.copy()
                if kind == "for_in":
                    seq, obj = control[0]
                    if seq.name == "Map":
                        control[0] = ty("List", seq.args[0]), native(t, "keys", obj)
                    elif seq == BYTES:
                        control[0] = BYTES, Node("byte_items", t, (obj,))
                    elif seq.name not in ELEMENTS:
                        t.error("Loop over a collection or a range like '1 to 5'.")
                    bind(inner, t, item_type(control[0][0]))
                elif kind == "while":
                    require(control[0][0], BOOL, args[0].token)
                else:
                    for (actual, _), arg in zip(control, args):
                        require(actual, INT, arg.token)
                    bind(inner, t, INT)
                _, body = self.block(args[-1], inner, depth + 1, discard=True)
                steps.append(Node(kind, t, (*[value for _, value in control], body)))
            else:
                result, value = self.expr(step, local, depth, expected if final else None,
                                          discard=discard or not final)
                steps.append(value)
        return result, Node("block", block.token, tuple(steps))

    def literal(self, at):
        text = json.loads(at.text)
        label = self.strings.setdefault(text, f"lit_{len(self.strings)}")
        return Node("text", token(at, label))

    def expr(self, node, env, depth, expected=None, *, discard=False):
        kind, value = self._expr(node, env, depth, expected, discard=discard)
        if ((kind in NUMERIC and kind != INT) or
                (expected is not None and expected != kind and
                 (kind in NUMERIC or kind.name == "Tensor"))):
            self.src.preserve.add(id(node))
        self.mark(value, kind)
        kind, value = contextual(node.token, kind, value, expected)
        self.mark(value, kind)
        if discard and self.managed(kind):
            # Each discarded branch releases its own final value, including
            # branches returning different types.
            return UNIT, Node("block", node.token, (value, Node("unit", node.token)))
        return kind, value

    def _expr(self, node, env, depth, expected=None, *, discard=False):
        k, t, xs = node.kind, node.token, node.args

        def child(n, hint=None):
            return self.expr(n, env, depth, hint)

        if k == "decimal":
            return decimal(t)
        if k == "integer":
            integer_value(t)
            return INT, node
        if k == "minimum":
            return INT, node
        if k == "boolean":
            return BOOL, node
        if k == "string":
            return TEXT, self.literal(t)
        if k == "variable":
            if t.text in env:
                return env[t.text][0], node
            if t.text in self.variants or t.text == "None":
                return self.variant(t, (), expected)
            undefined(t, env)
        if k == "block":
            return self.block(node, env, depth, expected=expected, discard=discard)
        if k in ("negate", "not"):
            kind, operand = child(xs[0])
            if k == "negate" and kind in NUMERIC and kind != INT:
                return numeric_negate(t, kind, operand)
            require(kind, INT if k == "negate" else BOOL, t)
            return kind, Node(k, t, (operand,))
        if k == "binary":
            a, left = child(xs[0])
            b, right = child(xs[1], None if a in NUMERIC else a)
            if a in NUMERIC and b in NUMERIC and (a != INT or b != INT):
                return numeric_binary(t, a, left, b, right)
            if t.text in ("==", "!=") and (a in SCALARS or self.simple_enum(a)):
                require(b, a, xs[1].token)
            else:
                need = BOOL if t.text in ("and", "or") else INT
                require(a, need, xs[0].token)
                require(b, need, xs[1].token)
            return (BOOL if t.text in COMPARISONS else a), Node(k, t, (left, right))
        if k == "if":
            cond, test = child(xs[0])
            require(cond, BOOL, xs[0].token)
            if len(xs) == 2:
                result, yes = self.expr(xs[1], env, depth, discard=discard)
                if not discard and result != UNIT:
                    t.error("This 'if' needs an 'else'. What should happen if the condition is false?")
                return UNIT, Node("if", t, (test, yes, Node("unit", t)))
            a, yes = self.expr(xs[1], env, depth, expected, discard=discard)
            b, no = self.expr(xs[2], env, depth, expected or a, discard=discard)
            if a != b and not discard:
                t.error(f"The 'if' gives {a} and the 'else' gives {b}. Return the same type from both.")
            return UNIT if discard else a, Node("if", t, (test, yes, no))
        if k == "match":
            return self.match(node, env, depth, expected, discard)
        if k in ("list", "map", "tuple"):
            return self.collection(node, env, depth, expected)
        if k == "field":
            if xs[0].kind == "variable" and xs[0].token.text in self.enums and xs[0].token.text not in env:
                return self.variant(t, (), expected, owner=xs[0].token.text)
            owner, obj = child(xs[0])
            fields = self.records.get(owner.name, {})
            if t.text not in fields:
                t.error(f"There's no field '{t.text}' on {owner}. For a call use '.{t.text}()'.")
            return fields[t.text], read(t, obj, list(fields).index(t.text))
        if k in ("index", "slice"):
            values = [child(n) for n in xs]
            if values[0][0].name == "Tuple" and k == "index":
                return self.tuple_item(t, values)
            return self.library(token(t, "get" if k == "index" else "slice"), values)
        if k == "call":
            return self.call(node, env, depth, expected)
        t.error("Use named fields inside a record constructor.")

    def collection(self, node, env, depth, expected):
        k, t, xs = node.kind, node.token, node.args
        spec = {"list": "List", "tuple": "Tuple", "map": "Map"}[k]
        if k == "tuple" and len(xs) < 2:
            t.error("A tuple needs at least two items.")
        width = len(xs) if k == "tuple" else 2 if k == "map" else 1
        types = [None] * width
        if expected and expected.name == spec and len(expected.args) == width:
            types = list(expected.args)
        items = []
        for i, x in enumerate(xs):
            j = i % width
            item, value = self.expr(x, env, depth, types[j])
            if item == UNIT:
                x.token.error("This operation has no result to store.")
            if types[j] is not None:
                require(item, types[j], x.token)
            types[j] = item
            items.append(value)
        typ = Type(spec, tuple(v or INT for v in types))
        value = pack(t, items)
        if k == "map":
            if typ.args[0] not in SCALARS:
                t.error("Use an Int, Bool or String as the key.")
            value = native(t, "map", value)
        return typ, value

    def tuple_item(self, at, values):
        inputs(at, values, 2)
        (typ, obj), (index_type, arg) = values
        if index_type != INT or arg.kind != "integer":
            at.error("Use a fixed position for a tuple, such as pair[0].")
        i = integer_value(arg.token)
        if not 0 <= i < len(typ.args):
            at.error(f"Use an index from 0 to {len(typ.args) - 1} for this tuple.")
        return typ.args[i], read(at, obj, i)

    def record(self, at, xs, env, depth):
        fields = self.records[at.text]
        steps, replacements = [], {}
        base = None
        names = list(fields)
        for pos, x in enumerate(xs):
            if x.kind == "spread":
                if pos != 0:
                    x.token.error("Put the original record first, then list the changes.")
                typ, obj = self.expr(x.args[0], env, depth)
                require(typ, Type(at.text), x.token)
                base = self.temp(x.token, obj, steps)
                continue
            if x.kind != "named":
                x.token.error("Name each field. For example, Point(x: 2, y: 3).")
            key = x.token.text
            if key not in fields:
                x.token.error(f"'{at.text}' has no field called '{key}'.")
            if key in replacements:
                x.token.error(f"You gave '{key}' two values. Keep one.")
            typ, value = self.expr(x.args[0], env, depth, fields[key])
            require(typ, fields[key], x.token)
            replacements[key] = self.temp(x.token, value, steps)
        values = []
        for j, key in enumerate(names):
            if key in replacements:
                values.append(replacements[key])
            elif base is not None:
                values.append(self.mark(read(at, base, j), fields[key]))
            else:
                at.error(f"Give '{key}' a value when creating {at.text}.")
        steps.append(pack(at, values))
        return Type(at.text), Node("block", at, tuple(steps))

    def simple_enum(self, typ):
        return typ.name in self.enums and not any(self.enums[typ.name].values())

    def cases(self, typ):
        if typ.name == "Option":
            return {"None": (), "Some": typ.args}
        if typ.name == "Result":
            return {"Ok": (typ.args[0],), "Err": (typ.args[1],)}
        return self.enums.get(typ.name, {})

    def variant(self, at, values, expected, owner=None):
        key = at.text
        if owner:
            typ = Type(owner)
        elif key in self.variants:
            typ = Type(self.variants[key])
        elif key in ("None", "Some"):
            if expected and expected.name == "Option":
                typ = expected
            elif key == "Some" and len(values) == 1 and values[0][0] != UNIT:
                typ = ty("Option", values[0][0])
            else:
                at.error("Give this value an option type, for example 'let x: Option[Int] = None'.")
        else:
            if not expected or expected.name != "Result":
                at.error("Declare both result types, for example 'Result[Int, String]'.")
            typ = expected
        cases = self.cases(typ)
        if key not in cases:
            at.error(f"'{key}' isn't a case of {typ}.")
        inputs(at, values, len(cases[key]))
        for (kind, value), hint in zip(values, cases[key]):
            require(kind, hint, value.token)
        tag = integer(at, list(cases).index(key))
        if self.simple_enum(typ):
            return typ, tag
        return typ, pack(at, (tag, *(n for _, n in values)))

    def match(self, node, env, depth, expected, discard):
        t = node.token
        typ, obj = self.expr(node.args[0], env, depth)
        cases = self.cases(typ)
        if not cases and typ not in SCALARS:
            t.error("Match an enum, an option, a result or a single number, string or boolean.")
        steps = []
        obj = self.temp(t, obj, steps)
        target = read(t, obj, 0) if cases and not self.simple_enum(typ) else obj
        seen, arms = set(), []
        result = None
        for arm in node.args[1:]:
            pattern = arm.token
            key = pattern.text
            scope = env.copy()
            pre = []
            if "_" in seen:
                pattern.error("Put the catch-all case '_' last.")
            if key == "_":
                choices = ()
                tag = None
            elif cases:
                if key not in cases:
                    pattern.error(f"'{key}' isn't a case of {typ}.")
                choices = cases[key]
                tag = integer(pattern, list(cases).index(key))
            else:
                choices = ()
                if typ == TEXT and key.startswith('"'):
                    tag = self.literal(pattern)
                    key = tag.token.text
                elif typ == BOOL and key in ("true", "false"):
                    tag = integer(pattern, int(key == "true"))
                elif typ in INTEGERS and key.lstrip("-").isdecimal():
                    number = integer_value(pattern)
                    key = str(number)
                    tag = integer(pattern, number)
                else:
                    pattern.error(f"Use a {typ} value or '_' here.")
            if key in seen:
                pattern.error("You already handled this case.")
            seen.add(key)
            inputs(pattern, arm.args[:-1], len(choices))
            for j, (var, field) in enumerate(zip(arm.args[:-1], choices), 1):
                if var.token.text != "_":
                    bind(scope, var.token, field)
                    pre.append(Node("let", var.token, (self.mark(read(pattern, obj, j), field),)))
            k, body = self.expr(arm.args[-1], scope, depth, expected or result, discard=discard)
            if not discard and result and k != result:
                pattern.error(f"The earlier case returns {result}. This one returns {k}. Make them agree.")
            result = k
            pre.append(body)
            arms.append((tag, Node("block", pattern, tuple(pre))))
        missing = set(cases) - seen
        complete = not missing if cases else typ == BOOL and {"true", "false"} <= seen
        if "_" not in seen and not complete:
            detail = ", ".join(sorted(missing)) if missing else "the other possible values"
            t.error(f"Handle {detail} or add a final '_ => ...' case.")
        _, value = arms.pop()
        for tag, branch in reversed(arms):
            test = Node("binary", token(t, "=="), (target, tag))
            value = Node("if", t, (test, branch, value))
        steps.append(value)
        return UNIT if discard else result, Node("block", t, tuple(steps))

    def callback(self, t, xs, env, depth):
        method = t.text
        inputs(t, xs, 3 if method == "fold" else 2)
        sequence, obj = self.expr(xs[0], env, depth)
        if sequence.name not in ELEMENTS:
            t.error("Use this operation on a sequence or set.")
        if sequence == BYTES:
            obj = Node("byte_items", t, (obj,))
        callback = xs[-1]
        name = callback.token
        if callback.kind != "variable" or name.text not in self.src or name.text in env:
            name.error("Pass the name of a function, for example '.map(square)'.")
        args = [obj]
        types = [item_type(sequence)]
        if method == "fold":
            initial, value = self.expr(xs[1], env, depth)
            types.insert(0, initial)
            args.append(value)
        if tuple(types) != self.params[name.text]:
            names = ", ".join(map(str, types))
            name.error(f"Use a function that takes these inputs in order: {names}.")
        answer = self.function(name.text)
        if method == "filter":
            require(answer, BOOL, name)
            output = ty("List", item_type(sequence))
        elif method == "map":
            if answer == UNIT:
                name.error("The function passed to map needs to return a value.")
            output = ty("List", answer)
        else:
            require(answer, types[0], name)
            output = answer
        return output, Node(method, name, tuple(args))

    def call(self, node, env, depth, expected):
        t, xs = node.token, node.args
        name = t.text
        if name in self.src:
            params = self.src[name][1]
            if len(xs) != len(params):
                wrong_input_count(t, params, len(xs))
            args = []
            for x, hint in zip(xs, self.params[name]):
                typ, value = self.expr(x, env, depth, hint)
                require(typ, hint, x.token)
                args.append(value)
            return self.function(name), Node("call", t, tuple(args))
        if name in self.records:
            return self.record(t, xs, env, depth)
        if name in ("map", "filter", "fold"):
            return self.callback(t, xs, env, depth)
        owner = None
        if (xs and xs[0].kind == "variable" and xs[0].token.text in self.enums
                and xs[0].token.text not in env):
            owner = xs[0].token.text
            xs = xs[1:]
        # An explicit result type supplies missing information in e.g.
        # set([]), Ok([]), Some(None), and enum cases with empty payloads.
        hints = tensor_hints(name, xs, expected)
        if owner or name in self.variants:
            hints = self.enums[owner or self.variants[name]].get(name, ())
        elif expected and name in ("Ok", "Err", "Some"):
            hints = self.cases(expected).get(name, ())
        elif (expected and expected.name in ("List", "Set", "Array", "Deque")
              and name == expected.name.lower()):
            if not xs:
                return expected, pack(t, ())
            hints = (ty("List", expected.args[0]),)
        values = [self.expr(x, env, depth, hints[i] if i < len(hints) else None)
                  for i, x in enumerate(xs)]
        if owner or name in self.variants or name in ("Some", "None", "Ok", "Err"):
            return self.variant(t, values, expected, owner)
        if values and values[0][0].name == "Tuple" and name == "at":
            return self.tuple_item(t, values)
        if values and values[0][0].name == "Tuple" and name == "len":
            inputs(t, values, 1)
            return INT, native(t, "len", values[0][1])
        return self.library(t, values)

    def library(self, at, values):
        from .library import library
        result = library(at, values, self.temp)
        if result is None:
            undefined(at, self.src, function=True)
        return result
