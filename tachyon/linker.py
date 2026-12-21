"""Link Tachyon's in-memory code sections directly into a macOS executable."""

from dataclasses import dataclass
import struct

from .arm64 import Assembler
from .containers import emit_containers
from .macho import build_executable
from .tensors import emit_tensors
from .runtime import emit_runtime


@dataclass(frozen=True)
class Image:
    code: bytes
    binary: bytes
    symbols: dict[str, int]


_TENSORS = {"rt_tensor", "rt_reshape", "rt_rows", "rt_cols", "rt_at",
            "rt_flatten", "rt_matmul", "rt_transpose", "rt_tensor_add"}


def link(sections, *, print_result=True, strings=None):
    sections = tuple(sections)
    helpers = {name for section in sections for name in section.references()
               if name.startswith("rt_") and not name.startswith("rt_print")}
    layout = Assembler()
    emit_runtime(layout, print_result=print_result, use_arena=bool(helpers))
    if helpers - _TENSORS - {"rt_alloc"}:
        emit_containers(layout)
    if helpers & _TENSORS:
        emit_tensors(layout)
    for section in sections:
        layout.append_section(section)
    # Intern identical strings. Only literals can create a String today, so
    # comparisons and map lookups can use the address of the canonical value.
    for value, label in (strings or {}).items():
        layout.literal(bytes(-layout.pos % 8))
        layout.label(label)
        data = value.encode("utf-8") + b"\n"
        layout.literal(struct.pack("<Q", len(data)) + data)
    code = layout.finish()
    return Image(code, build_executable(code, layout.labels["entry"]), dict(layout.labels))
