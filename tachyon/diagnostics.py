"""Plain-language diagnostics. Format source text only when reporting an error."""

from difflib import get_close_matches


class CompileError(Exception):
    def __init__(self, message, token=None):
        self.message = message
        self.token = token
        prefix = f"{token.line}:{token.column}: " if token is not None else ""
        super().__init__(prefix + message)

    def render(self, path, source):
        """Keep the filename and location clickable in terminal editors."""
        token = self.token
        if token is None:
            return f"{path}: {self.message}"
        location = f"{path}:{token.line}:{token.column}"
        raw = source.split("\n", token.line)[token.line - 1]
        line = raw.expandtabs(4)
        offset = len(raw[:token.column - 1].expandtabs(4))
        # Bound excerpts even for generated sources with very long lines.
        start = max(0, offset - 56)
        end = start + 100
        before = "..." if start else ""
        after = "..." if end < len(line) else ""
        column = len(before) + offset - start
        width = 1 if token.text == "<end>" else min(32, len(token.text))
        excerpt = before + "".join(c if c.isprintable() else "?" for c in line[start:end]) + after
        return f"{location}\n{excerpt}\n{' ' * column}{'^' * width}\n{self.message}"


def undefined(token, choices, *, function=False):
    """Only suggest a spelling that is in scope and unambiguous."""
    name = token.text
    message = (f"There's no function called '{name}'." if function
               else f"'{name}' isn't defined here.")
    if 2 <= len(name) <= 64:
        candidates = (s for s in choices if len(s) <= 64)
        close = get_close_matches(name, candidates, n=2, cutoff=0.74)
        if len(close) == 1:
            token.error(f"{message} Did you mean '{close[0]}'?")
    hint = (f"Check the spelling or define it with 'fn {name}(...)'."
            if function else f"Check the spelling or add 'let {name} = ...' before this line.")
    token.error(f"{message} {hint}")


def wrong_input_count(token, params, supplied):
    expected = len(params)
    noun = "input" if expected == 1 else "inputs"
    names = ", ".join(p.text for p in params)
    if not expected:
        token.error(f"'{token.text}' takes no inputs. Use '{token.text}()'.")
    token.error(f"'{token.text}' needs {expected} {noun}. You gave it {supplied}. "
                f"Use '{token.text}({names})'.")
