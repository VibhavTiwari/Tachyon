"""Parser and static checks shared by the development and production builds."""

from dataclasses import dataclass
import re

from .diagnostics import CompileError, undefined, wrong_input_count


@dataclass(frozen=True)
class Token:
    text: str
    line: int
    column: int

    def error(self, message):
        raise CompileError(message, self)


@dataclass(frozen=True)
class Node:
    kind: str
    token: Token
    args: tuple = ()


PATTERN = re.compile(r"\s+|//[^\n]*|[A-Za-z_]\w*|[0-9]+|==|!=|>=|<=|.", re.ASCII)
PREC = {"==": 1, "!=": 1, "<": 1, "<=": 1, ">": 1, ">=": 1,
        "+": 2, "-": 2, "*": 3, "/": 3, "%": 3}
PREFIX = 4


def lex(source):
    line, col = 1, 1
    for match in PATTERN.finditer(source):
        word = match.group()
        if word == "|":
            Token(word, line, col).error("Use 'f(x)' or 'x.f()' to call a function.")
        if not word.isspace() and not word.startswith("//"):
            yield Token(word, line, col)
        if "\n" in word:
            line += word.count("\n")
            col = len(word.rsplit("\n", 1)[1]) + 1
        else:
            col += len(word)
    yield Token("<end>", line, col)


class Parser:
    def __init__(self, source):
        self.tokens = iter(lex(source))
        self.here = next(self.tokens)
        self.last_line = 0

    def take(self, expected=None):
        tok = self.here
        if expected is not None and tok.text != expected:
            if expected == "fn":
                tok.error("Start each function with 'fn'. For example, 'fn main() { 42 }'.")
            if expected == "else":
                tok.error("This 'if' needs an 'else'. What should happen if the condition is false?")
            if expected == "=":
                tok.error("Use '=' to give a name a value. For example, 'let price = 100'.")
            if expected == "{" and tok.text == "=":
                tok.error("Use '==' to compare two values. A single '=' sets a value.")
            if expected == "{":
                tok.error("Start this block with '{' and close it with '}'.")
            if expected == "(":
                tok.error("Add parentheses after the function name. Use '()' if there are no inputs.")
            tok.error(f"Add {expected!r} here.")
        if tok.text == "<end>":
            tok.error("The file ends here. Finish the expression.")
        self.last_line = tok.line
        self.here = next(self.tokens)
        return tok

    def name(self):
        tok = self.take()
        if tok.text in ("fn", "if", "else", "let"):
            tok.error(f"'{tok.text}' is part of the language. Pick a different name.")
        if not tok.text.isascii() or not tok.text.isidentifier():
            tok.error("Use a name like 'price' or 'ticket_count' here.")
        return tok

    def close(self, opening, expected):
        if self.here.text != expected:
            opening.error(f"This '{opening.text}' has no matching '{expected}'. "
                          f"Add '{expected}' to close it.")
        self.take()

    def arguments(self, read):
        opening = self.take("(")
        items = []
        if self.here.text != ")":
            if self.here.text in ("}", "{", "<end>"):
                self.close(opening, ")")
            items.append(read())
            while self.here.text == ",":
                comma = self.take()
                if self.here.text in (")", "}", ",", "<end>"):
                    comma.error("Add an input after this comma or remove the comma.")
                items.append(read())
            if self.here.text.isidentifier() or self.here.text.isdecimal():
                self.here.error("Add a comma before this input.")
        self.close(opening, ")")
        return tuple(items)

    def program(self):
        functions = {}
        while self.here.text != "<end>":
            self.take("fn")
            name = self.name()
            if name.text in functions:
                first = functions[name.text][0]
                name.error(f"You already defined '{name.text}' on line {first.line}. "
                           "Rename one of the functions.")
            params = self.arguments(self.name)
            functions[name.text] = (name, params, self.block())
        if "main" not in functions:
            self.here.error("There's no 'main' function. Add 'fn main() { 42 }' to get started.")
        if functions["main"][1]:
            functions["main"][0].error("Remove the inputs from 'main'. Start with 'fn main()'.")
        return functions

    def block(self):
        opening = self.take("{")
        bindings = []
        while self.here.text == "let":
            self.take()
            var = self.name()
            equals = self.take("=")
            if self.here.text in ("}", ";", "let", "<end>"):
                equals.error(f"Give '{var.text}' a value after '='.")
            bindings.append(Node("let", var, (self.expr(binding=True),)))
            if self.here.text == ";":
                self.take()
        if self.here.text == "<end>":
            self.close(opening, "}")
        if self.here.text == "}":
            self.here.error("This block needs a result. Put a value or calculation before '}'.")
        result = self.expr()
        if self.here.text == ";":
            self.here.error("Remove this semicolon. The last value is the result.")
        if self.here.text == "=":
            self.here.error("Use '==' to compare values. Use 'let' to define a new name.")
        if self.here.text not in ("}", ")", "else", "fn", "<end>"):
            if result.kind == "variable" and result.token.text in ("for", "while"):
                result.token.error("This version of Tachyon doesn't support loops yet. "
                                   "You can use a function that calls itself.")
            self.here.error("This block already has a result. Check for a missing operator or '}'.")
        self.close(opening, "}")
        return Node("block", opening, (*bindings, result))

    def expr(self, minimum=1, *, binding=False):
        tok = self.here
        if tok.text == "if":
            self.take()
            if self.here.text == "{":
                tok.error("What should 'if' check? Add a condition like 'count > 0'.")
            cond = self.expr()
            yes = self.block()
            self.take("else")
            left = Node("if", tok, (cond, yes, self.block()))
        elif tok.text == "(":
            self.take()
            if self.here.text in ("}", "<end>"):
                self.close(tok, ")")
            if self.here.text == ")":
                tok.error("Put a value or calculation inside these parentheses.")
            left = self.expr()
            self.close(tok, ")")
        elif tok.text == "-":
            self.take()
            operand = self.expr(PREFIX)
            # The one magnitude that fits only after applying the minus sign.
            if operand.kind == "integer" and operand.token.text == "9223372036854775808":
                left = Node("minimum", tok)
            else:
                left = Node("negate", tok, (operand,))
        elif tok.text.isascii() and tok.text.isdecimal():
            left = Node("integer", self.take())
        else:
            name = self.name()
            if self.here.text == "(":
                left = Node("call", name, self.arguments(self.expr))
            else:
                left = Node("variable", name)
        # Desugar before checking types. A chain evaluates the receiver once,
        # then any other arguments, in the same order as an ordinary call.
        while self.here.text == ".":
            dot = self.take()
            if left.kind == "integer" and self.here.text.isdecimal():
                dot.error("This version only supports whole numbers. For money, try whole paise.")
            if not self.here.text.isidentifier():
                dot.error("Add a function name after the dot. For example, 'value.square()'.")
            function = self.name()
            extra = self.arguments(self.expr)
            left = Node("call", function, (left, *extra))
        while PREC.get(self.here.text, 0) >= minimum:
            # After a complete binding, a minus on a new line can start
            # the block's result. Parenthesised expressions continue normally.
            if binding and self.here.text == "-" and self.here.line > self.last_line:
                break
            op = self.take()
            if self.here.text in ("}", ")", ",", ";", "let", "else", "<end>"):
                op.error(f"Add a value after '{op.text}' or remove the operator.")
            right = self.expr(PREC[op.text] + 1)
            left = Node("binary", op, (left, right))
        return left


MIN = -(1 << 63)
MAX = (1 << 63) - 1
COMPARISONS = {"<", ">", "==", "!=", "<=", ">="}


def integer_value(tok):
    digits = tok.text.lstrip("-").lstrip("0") or "0"
    if len(digits) > 19:
        tok.error(f"This number is out of range. Use a whole number between {MIN} and {MAX}.")
    value = int(digits) * (-1 if tok.text.startswith("-") else 1)
    if not MIN <= value <= MAX:
        tok.error(f"This number is out of range. Use a whole number between {MIN} and {MAX}.")
    return value


def check(functions):
    """Reject invalid code in every branch, even when Vulcan could remove it."""
    def expect(node, names, expected="integer"):
        actual = infer(node, names)
        if actual != expected:
            if expected == "boolean":
                node.token.error("This needs a yes or no answer. Try a comparison like 'count > 0'.")
            node.token.error("This needs a whole number. The comparison gives a yes or no answer.")

    def infer(node, names):
        kind, tok, args = node.kind, node.token, node.args
        if kind == "integer":
            integer_value(tok)
            return "integer"
        if kind in ("minimum", "boolean"):
            return "integer" if kind == "minimum" else "boolean"
        if kind == "block":
            local = names.copy()
            for binding in args[:-1]:
                key = binding.token.text
                if key in local:
                    binding.token.error(f"'{key}' already has a value here. Pick a different name.")
                local[key] = infer(binding.args[0], local)
            return infer(args[-1], local)
        if kind == "variable":
            if tok.text not in names:
                undefined(tok, names)
            return names[tok.text]
        if kind == "if":
            expect(args[0], names, "boolean")
            branch = infer(args[1], names)
            if infer(args[2], names) != branch:
                args[2].token.error("The 'if' and 'else' blocks give different kinds of answers. "
                                    "Make both return numbers or both return comparisons.")
            return branch
        if kind == "call":
            if tok.text not in functions:
                undefined(tok, functions, function=True)
            params = functions[tok.text][1]
            if len(args) != len(params):
                wrong_input_count(tok, params, len(args))
        elif kind not in ("binary", "negate"):
            tok.error(f"invalid expression '{kind}'")
        for arg in args:
            expect(arg, names)
        return "boolean" if kind == "binary" and tok.text in COMPARISONS else "integer"

    for name, params, body in functions.values():
        if len(params) > 8:
            name.error("A function can take up to 8 inputs for now. Split this into smaller functions.")
        env = {}
        for p in params:
            if p.text in env:
                p.error(f"Two inputs are called '{p.text}'. Rename one of them.")
            env[p.text] = "integer"
        expect(body, env)
