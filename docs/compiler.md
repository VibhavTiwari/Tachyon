# How Tachyon builds a program

## Compilation

1. The [lexer](../compiler/lex.ty) splits the source into tokens. The compiler reads [declarations](../compiler/declarations.ty) before parsing bodies, so a function can call another function defined later.
2. The [parser](../compiler/parser.ty) and [type checker](../compiler/types.ty) check every function, including unused ones. An error in an unused function still stops the build.
3. In production mode, [Vulcan](../compiler/vulcan.ty) propagates constants, simplifies arithmetic and removes branches with known outcomes. It follows the remaining calls from `main` to decide which functions to emit.
4. The [backend](../compiler/lower.ty) emits ARM64 instructions for calls, arithmetic, control flow and memory management. A direct call to the same function in tail position can reuse its stack frame. See [sum.ty](../examples/sum.ty).
5. The [linker](../compiler/link.ty) resolves function calls and references to data. The [executable writer](../compiler/image.ty) lays out a Mach-O file and adds an ad hoc signature.

The [bootstrap guide](../bootstrap/README.md) explains how to rebuild the compiler itself.

## Platform support

The compiler runs on ARM64 macOS and produces executables for that same target. Porting it involves three components.

| Component | What depends on the target |
| --- | --- |
| [Instruction encoding](../compiler/encoding.ty) and [code generation](../compiler/lower.ty) | CPU instructions, registers, stack layout and calling conventions |
| [Runtime](../compiler/runtime.ty) | Machine instructions and Darwin system calls for memory, input, output and exit |
| [Linker](../compiler/link.ty) and [file format](../compiler/image.ty) | Relocations, startup, executable headers and signing |

The compiler includes the runtime in each executable. The Mach-O file declares dyld and libSystem for startup. The program can run independently of the compiler.

## Memory and limits

Shared immutable values carry an owner count. The compiler emits cleanup instructions when a value is replaced or leaves scope, including exits through `break` and `continue`. The last owner releases the storage. A small slice can keep an entire buffer alive. [ownership.ty](../examples/ownership.ty) shows how a view preserves the earlier values when a list changes.

The allocator reuses small blocks and returns large allocations to the operating system. An update can reuse an exclusively owned buffer. Growing a collection can copy its contents. Map and set operations currently scan entries linearly.

| Resource | Current limit or cost |
| --- | --- |
| Compiler workspace | 1 GiB of virtual address space per invocation, with pages used on demand |
| Code and literal data | 16 MiB combined. A string or field table must be within the ARM64 instruction's 1 MiB addressing range |
| Function | Eight parameters and up to 4,080 bytes for local and temporary slots |
| Call stack | 512 KiB runtime budget |
| Collections | Available memory and checked size calculations |
| Tensor storage | Eight bytes per cell, even for narrower numeric types |

## Measure performance

Run `./tools/bench-mac` on Apple Silicon. In each mode it times ten compiler rebuilds and ten runs of a compiled program that sums the first ten million positive integers. Compare the elapsed times for each workload separately. Each total includes process startup.

`--stats` reports emitted functions, bytes of code and data, and total executable bytes. Two builds can have the same file size even when their code sizes differ because Mach-O segments use alignment padding.
