"""Source tokens and syntax trees shared by development and production builds."""

from dataclasses import dataclass
import json
import re

from .diagnostics import CompileError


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


class Program(dict):
    """Function table plus type declarations and optional source annotations."""

    def __init__(self):
        super().__init__()
        self.declarations = {}
        self.records = {}
        self.enums = {}
        self.annotations = {}
        # The first check records expressions whose numeric or shape context
        # affects execution, so optimisation can preserve conversions.
        self.preserve = set()


PATTERN = re.compile(
    r'\s+|//[^\n]*|"(?:[^"\\\n]|\\[^\n])*"|[A-Za-z_]\w*|'
    r'[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?|'
    r'==|!=|>=|<=|->|=>|\.\.|.', re.ASCII,
)
PREC = {"or": 1, "and": 2, "==": 3, "!=": 3, "<": 3, "<=": 3, ">": 3, ">=": 3,
        "+": 4, "-": 4, "*": 5, "/": 5, "%": 5}
PREFIX = 6
KEYWORDS = {"fn", "let", "var", "if", "else", "for", "while", "in", "continue", "break",
            "true", "false", "not", "and", "or", "type", "enum", "match"}
CLOSING = {"(": ")", "[": "]", "{": "}"}
# A continued expression must not consume the next statement or leave its block.
BOUNDARY = {"}", ")", "]", ";", "<end>", "let", "var", "for", "while", "continue",
            "break", "else", "fn", "type", "enum"}


def lex(source):
    line, col = 1, 1
    for match in PATTERN.finditer(source):
        word = match.group()
        if not word.isspace() and not word.startswith("//"):
            tok = Token(word, line, col)
            if word == "|":
                tok.error("Use 'f(x)' or 'x.f()' to call a function.")
            if word == '"':
                tok.error("Close this string with a double quote on the same line.")
            if word.startswith('"'):
                try:
                    json.loads(word).encode("utf-8")
                except ValueError:
                    tok.error("Check the backslashes and special characters in this string.")
            yield tok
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
        self.tree = Program()

    def take(self, expected=None):
        tok = self.here
        if expected is not None and tok.text != expected:
            if expected == "fn":
                tok.error("Start each function with 'fn'. For example, 'fn main() { 42 }'.")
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

    def accept(self, word):
        if self.here.text == word:
            return self.take()
        return None

    def new_line(self):
        return self.here.line > self.last_line

    def name(self):
        tok = self.take()
        if tok.text in KEYWORDS:
            tok.error(f"'{tok.text}' is part of the language. Pick a different name.")
        if not tok.text.isascii() or not tok.text.isidentifier():
            tok.error("Use a name like 'price' or 'ticket_count' here.")
        return tok

    def close(self, opening):
        expected = CLOSING[opening.text]
        if not self.accept(expected):
            opening.error(f"This '{opening.text}' has no matching '{expected}'. "
                          f"Add '{expected}' to close it.")

    def items(self, start, read, *, lines=False):
        """Read a delimited, comma-separated sequence. Declarations also allow newlines."""
        opening = self.take(start)
        items = []
        while self.here.text not in BOUNDARY:
            items.append(read())
            if not self.accept(",") and not (lines and self.new_line()):
                if self.here.text not in BOUNDARY and (
                    self.here.text.isidentifier() or self.here.text.isdecimal()
                ):
                    self.here.error("Add a comma before this input.")
                break
        self.close(opening)
        return tuple(items)

    def type_name(self):
        ty = self.name().text
        if self.here.text == "[":
            def argument():
                if ty == "Tensor" and self.here.text.isdecimal():
                    tok = self.take()
                    return str(integer_value(tok))
                if ty == "Tensor" and self.here.text == "-":
                    self.here.error("A tensor dimension can't be negative.")
                return self.type_name()

            args = self.items("[", argument)
            if not args:
                self.here.error("Add the type of the items between '[' and ']'.")
            ty += "[" + ",".join(args) + "]"
        return ty

    def parameter(self):
        name = self.name()
        if self.accept(":"):
            self.tree.annotations[name] = self.type_name()
        return name

    def declaration(self):
        record = self.take().text == "type"
        name = self.name()
        if name.text in self.tree.declarations:
            name.error(f"You already defined the type '{name.text}'.")
        self.tree.declarations[name.text] = name
        fields = {}

        def field():
            item = self.name()
            if item.text in fields:
                item.error(f"You already used '{item.text}' in {name.text}.")
            if record:
                self.take(":")
                fields[item.text] = self.type_name()
            else:
                fields[item.text] = self.items("(", self.type_name) if self.here.text == "(" else ()

        self.items("{", field, lines=True)
        if not fields:
            name.error("Give this type at least one field or choice.")
        table = self.tree.records if record else self.tree.enums
        table[name.text] = fields

    def program(self):
        while self.here.text != "<end>":
            if self.here.text in ("type", "enum"):
                self.declaration()
                continue
            self.take("fn")
            name = self.name()
            if name.text in self.tree:
                first = self.tree[name.text][0]
                name.error(f"You already defined '{name.text}' on line {first.line}. "
                           "Rename one of the functions.")
            params = self.items("(", self.parameter)
            if self.accept("->"):
                self.tree.annotations[name] = self.type_name()
            self.tree[name.text] = (name, params, self.block())
        if "main" not in self.tree:
            self.here.error("There's no 'main' function. Add 'fn main() { 42 }' to get started.")
        if self.tree["main"][1]:
            self.tree["main"][0].error("Remove the inputs from 'main'. Start with 'fn main()'.")
        return self.tree

    def block(self):
        opening = self.take("{")
        steps = []
        while self.here.text not in ("}", ")", "]", "else", "fn", "<end>"):
            node = self.statement()
            steps.append(node)
            separator = self.accept(";")
            if self.here.text == "}":
                if separator and node.kind not in ("assign", "break", "continue"):
                    separator.error("Remove this semicolon. The last value is the result.")
                break
            # Preserve compact single-line bindings such as "let n = 2 n + 1".
            if separator or self.new_line() or node.kind in (
                "let", "var", "unpack", "for_in", "for_to", "for_until", "while", "if",
            ):
                continue
            if self.here.text in (")", "]", "else", "fn", "<end>"):
                break
            self.here.error("Start the next step on a new line or add ';' between steps.")
        if self.here.text == "}" and (not steps or steps[-1].kind in ("let", "var", "unpack")):
            self.here.error("This block needs a result. Put a value or calculation before '}'.")
        self.close(opening)
        return Node("block", opening, tuple(steps))

    def assigned_value(self, name=None):
        equals = self.take("=")
        if self.here.text in BOUNDARY:
            if name is None:
                equals.error("Put a tuple after '=' to give these names their values.")
            equals.error(f"Give '{name.text}' a value after '='.")
        return self.expr()

    def statement(self):
        tok = self.here
        if tok.text in ("let", "var"):
            self.take()
            if self.here.text == "(":
                if tok.text != "let":
                    tok.error("Use 'let' when unpacking a tuple.")
                names = self.items("(", self.name)
                if len(names) < 2:
                    tok.error("Use at least two names to unpack a tuple.")
                variables = tuple(Node("variable", name) for name in names)
                return Node("unpack", tok, (*variables, self.assigned_value()))
            name = self.parameter()
            return Node(tok.text, name, (self.assigned_value(name),))
        if self.accept("for"):
            name = self.name()
            self.take("in")
            start = self.expr()
            if self.here.text in ("to", "until"):
                bound = self.take()
                end = self.expr()
                step = (self.expr() if self.accept("step")
                        else Node("integer", Token("1", bound.line, bound.column)))
                return Node("for_" + bound.text, name, (start, end, step, self.block()))
            if self.here.text in ("..", "step"):
                self.here.error("Use 'for n in 1 to 5' to include 5 or '1 until 5' to stop before it.")
            return Node("for_in", name, (start, self.block()))
        if self.accept("while"):
            return Node("while", tok, (self.expr(), self.block()))
        if tok.text in ("break", "continue"):
            return Node(tok.text, self.take())
        value = self.expr()
        if self.here.text == "=":
            if self.new_line():
                self.here.error("Put '=' on the same line as the name.")
            if value.kind != "variable":
                value.token.error("Assign to a variable name, or use '==' to compare values.")
            return Node("assign", value.token, (self.assigned_value(value.token),))
        return value

    def argument(self):
        if self.here.text == "..":
            return Node("spread", self.take(), (self.expr(joined=True),))
        value = self.expr(joined=True)
        if self.accept(":"):
            if value.kind != "variable":
                value.token.error("Use a field name before ':'.")
            return Node("named", value.token, (self.expr(joined=True),))
        return value

    def arm(self):
        pattern, names = self.here, ()
        if self.accept("-"):
            if not self.here.text.isdecimal():
                pattern.error("Put a whole number after this minus sign.")
            pattern = Token("-" + self.take().text, pattern.line, pattern.column)
            integer_value(pattern)
        elif pattern.text.isdecimal():
            integer_value(self.take())
        elif pattern.text in ("true", "false") or pattern.text.startswith('"'):
            self.take()
        else:
            pattern = self.name()
            if pattern.text != "_" and self.here.text == "(":
                names = self.items("(", self.name)
        self.take("=>")
        body = self.block() if self.here.text == "{" else self.expr()
        variables = tuple(Node("variable", name) for name in names)
        return Node("arm", pattern, (*variables, body))

    def pair(self, joined):
        key = self.expr(joined=joined)
        self.take(":")
        return key, self.expr(joined=joined)

    def grouped(self):
        opening = self.take("(")
        if self.here.text == ")":
            opening.error("Put a value or calculation inside these parentheses.")
        if self.here.text in BOUNDARY:
            self.close(opening)
        value = self.expr(joined=True)
        if self.here.text == ",":
            items = [value]
            while self.accept(",") and self.here.text not in BOUNDARY:
                items.append(self.expr(joined=True))
            value = Node("tuple", opening, tuple(items))
        self.close(opening)
        return value

    def atom(self, joined):
        tok = self.here
        if self.accept("if"):
            if self.here.text == "{":
                tok.error("What should 'if' check? Add a condition like 'count > 0'.")
            condition = self.expr(joined=joined)
            yes = self.block()
            if not self.accept("else"):
                return Node("if", tok, (condition, yes))
            no = self.atom(joined) if self.here.text == "if" else self.block()
            return Node("if", tok, (condition, yes, no))
        if self.accept("match"):
            subject = self.expr(joined=joined)
            arms = self.items("{", self.arm, lines=True)
            if not arms:
                tok.error("Add at least one case to this match.")
            return Node("match", tok, (subject, *arms))
        if tok.text == "(":
            return self.grouped()
        if tok.text == "[":
            return Node("list", tok, self.items("[", lambda: self.expr(joined=True)))
        if tok.text == "{":
            pairs = self.items("{", lambda: self.pair(joined))
            return Node("map", tok, tuple(item for pair in pairs for item in pair))
        if tok.text in ("-", "not"):
            self.take()
            if self.here.text in BOUNDARY or self.here.text == ",":
                tok.error(f"Add a value after '{tok.text}' or remove the operator.")
            operand = self.expr(PREFIX, joined=joined)
            if tok.text == "not":
                return Node("not", tok, (operand,))
            if operand.kind == "integer" and operand.token.text == "9223372036854775808":
                return Node("minimum", tok)
            return Node("negate", tok, (operand,))
        if tok.text in ("true", "false"):
            self.take()
            return Node("boolean", Token("1" if tok.text == "true" else "0", tok.line, tok.column))
        if tok.text.startswith('"'):
            return Node("string", self.take())
        if tok.text[0].isascii() and tok.text[0].isdecimal():
            return Node("integer" if tok.text.isdecimal() else "decimal", self.take())
        if tok.text in PREC and self.new_line():
            tok.error("Put this operator at the end of the previous line or use parentheses.")
        name = self.name()
        if self.here.text == "(" and (joined or not self.new_line()):
            return Node("call", name, self.items("(", self.argument))
        return Node("variable", name)

    def expr(self, minimum=1, *, joined=False):
        """Newlines end complete expressions except inside () or [] and before a dot."""
        left = self.atom(joined)
        while True:
            if self.here.text == ".":
                dot = self.take()
                if left.kind in ("integer", "decimal") and self.here.text[0].isdecimal():
                    dot.error("Check this decimal. Write one point with digits on both sides, like 3.5.")
                if not self.here.text.isidentifier() or self.here.text in KEYWORDS:
                    dot.error("Add a function name after the dot. For example, 'value.square()'.")
                name = self.name()
                if self.here.text == "(" and (joined or not self.new_line()):
                    extra = self.items("(", self.argument)
                    left = Node("call", name, (left, *extra))
                else:
                    left = Node("field", name, (left,))
            elif self.here.text == "[" and (joined or not self.new_line()):
                opening = self.take()
                index = self.expr(joined=True)
                if self.here.text in ("..", "until"):
                    self.take()
                    end = self.expr(joined=True)
                    left = Node("slice", opening, (left, index, end))
                else:
                    left = Node("index", opening, (left, index))
                self.close(opening)
            else:
                break
        while PREC.get(self.here.text, 0) >= minimum and (joined or not self.new_line()):
            op = self.take()
            if self.here.text in BOUNDARY or self.here.text == ",":
                op.error(f"Add a value after '{op.text}' or remove the operator.")
            right = self.expr(PREC[op.text] + 1, joined=joined)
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


def check(functions, *, results=None):
    """Check every branch, including source that Vulcan might remove."""
    from .checker import Checker
    return Checker(functions, results=results).run()
