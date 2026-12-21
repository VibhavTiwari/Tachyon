"""One checked language and one native backend for both compilation modes."""

from .backend import Function
from .frontend import CompileError, Parser, check
from .linker import Image, link
from .vulcan import optimise


def compile_source(source: str, *, release: bool = False) -> Image:
    try:
        functions = Parser(source).program()
        checked = check(functions)
        if release:
            functions = optimise(functions)
            checked = check(functions, results=checked.results)
        sections = (Function(key, checked).lower(params, body)
                    for key, (_, params, body) in checked.functions.items())
        return link(sections, print_result=checked.output, strings=checked.strings)
    except RecursionError as error:
        raise CompileError("This expression is too deeply nested. Split it into smaller steps.") from error
