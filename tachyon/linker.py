"""Link Tachyon's in-memory code sections directly into a macOS executable."""

from dataclasses import dataclass
import struct

from .arm64 import Assembler
from .containers import emit_containers
from .macho import build_executable
from .tensors import emit_tensors, TENSOR_LABELS
from .numeric import emit_numeric
from .quantization import emit_quantization, QUANT_LABELS
from .drop import emit_drop
from .runtime import emit_runtime


@dataclass(frozen=True)
class Image:
    code: bytes
    binary: bytes
    symbols: dict[str, int]


_DROP = {"rt_adopt", "rt_retain", "rt_drop"}


def link(sections, *, print_result=True, strings=None):
    sections = tuple(sections)
    helpers = {name for section in sections for name in section.references()
               if name.startswith("rt_") and not name.startswith("rt_print")}
    layout = Assembler()
    numeric = {label for label in helpers if label.startswith("rt_num_")}
    tensors = helpers & (TENSOR_LABELS | QUANT_LABELS)
    emit_runtime(layout, print_result=print_result, use_heap=bool(helpers - numeric))
    if helpers & _DROP:
        emit_drop(layout)
    if helpers - tensors - _DROP - numeric - {"rt_alloc"}:
        emit_containers(layout)
    if numeric or tensors or type(print_result) is int:
        emit_numeric(layout)
    if tensors:
        emit_tensors(layout)
    if helpers & QUANT_LABELS:
        emit_quantization(layout)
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
