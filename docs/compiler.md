# How Tachyon builds a program

## Compilation

1. The [project loader](../compiler/modules.ty) starts at the entry module. The [lexer](../compiler/lex.ty) splits each imported source into tokens once per compiler process. An import cycle reports the complete path. The compiler reads [declarations](../compiler/declarations.ty) before parsing bodies, so a function can call another function defined later.
2. The [parser](../compiler/parser.ty) and [type checker](../compiler/types.ty) check every function, including unused ones. An error in an unused function still stops the build.
3. In production mode, [Vulcan](../compiler/vulcan.ty) propagates constants, simplifies arithmetic and removes branches with known outcomes. It follows the remaining calls from `main` to decide which functions to emit.
4. The compiler selects runtime groups for the functions it emits. Programs that use line input share a string ownership strategy across the source file. An input expression in an unused function can still bring in text support.
5. The [backend](../compiler/lower.ty) emits a fixed set of ARM64 instruction forms. The [linker](../compiler/link.ty) resolves calls and references to data. For [x86-64](../compiler/x86.ty) and [RISC-V](../compiler/rv.ty), a [second pass](../compiler/translate.ty) converts the forms to native instructions and relocates the references before writing the executable. No translation runs when the program starts.

The [bootstrap guide](../bootstrap/README.md) explains how to rebuild the compiler itself.

## Platform support

The launcher runs on Apple Silicon macOS and x86-64 Linux. It builds for its own machine by default. Both hosts can build every target with `--target` in either mode. Each target is experimental.

| Target | Output | Use |
| --- | --- | --- |
| `macos-arm64` | Ad hoc signed Mach-O | Apple Silicon command-line program |
| `linux-x86_64` | ELF64 | x86-64 Linux |
| `linux-arm64` | ELF64 | AArch64 Linux |
| `linux-riscv64` | ELF64 | 64-bit RISC-V Linux with integer multiplication, division and double-precision floating point |
| `windows-x86_64` | PE32+ | Windows console program using Kernel32 |
| `android-arm64` | ELF64 | Native command-line program using the Linux ARM64 system call interface. No APK or Android UI |
| `ios-arm64-object` | Mach-O object | Device code for iOS 15 or later with a `_main` entry and libSystem imports. An Apple toolchain must link and sign the final product |

The Linux and Android targets use position-independent code and a non-executable stack. The Android and Linux ARM64 outputs share the same system call interface and can be identical. Mobile targets do not package apps. The [file and command-line APIs](files.md) are available for macOS, Linux and Android. Cross-compilation alone cannot verify loading, signing or device permissions. Run tests on the destination system before distributing a build.

## Optimisation and safety

Vulcan can keep small scalar functions in registers and turn direct self calls in tail position into jumps. See [sum.ty](../examples/sum.ty). A direct read can borrow a live local if no intervening operation can replace it. Updates still check for shared owners before reusing storage.

On ARM64 and x86-64, production builds can sum packed bytes in groups of 16. Only a complete group uses a vector load. The remaining bytes run one at a time. Each group contains only nonnegative values, so a checked addition catches overflow without letting a later value cancel it. Other loop bodies use the ordinary path. The compiler can omit a redundant check when a constant proves the operation safe. For example, division by the literal `2` can never divide by zero.

The [Mach-O writer](../compiler/image.ty) signs each executable. Compilers running on Apple Silicon use [hardware SHA-256 instructions](../compiler/sha.ty) for compression. Other hosts use the portable implementation. Both paths produce the same page hashes.

## Incremental and parallel builds

```sh
./bin/tachyon examples/sum.ty --production --incremental --stats -o sum
./bin/tachyon examples/sum.ty --production --jobs 4 --stats -o sum
```

Both flags are optional. A matching compiler, mode, target, source path and identical input permit reuse of the final output. A project snapshot includes the entry selection and the names and contents of the files under `src/`. After an edit, the compiler checks the imported sources again. It can reuse a function when its checked representation, defining module, signatures, layout and runtime match. A body-only change can reuse the caller's code. Calls and data addresses are resolved for the new output.

`--jobs N` accepts 1 to 16 workers. Workers repeat parsing and checking, then divide function generation among themselves. The linker combines the results. Extra processes, repeated checks and disk access can cost more than they save, especially for small files.

The cache in `~/.tachyon-cache` contains source and native code. Keep it private. The driver checks permissions and verifies a checksum before reuse. It falls back to a normal build if there is no suitable private cache. Entries larger than 64 MiB are skipped. Removing the cache is safe between builds.

## Memory and limits

Shared immutable values carry an owner count. The compiler emits cleanup instructions when a value is replaced or leaves scope, including exits through `break` and `continue`. The last owner releases the storage. A small slice can keep an entire buffer alive. [ownership.ty](../examples/ownership.ty) shows how a view preserves the earlier values when a list changes.

The allocator reuses small blocks and returns large allocations to the operating system. An update can reuse an exclusively owned buffer. Growing a collection can copy its contents. Map and set operations currently scan entries linearly.

| Resource | Current limit or cost |
| --- | --- |
| Compiler workspace | 1 GiB of virtual address space per compiler process, with pages used on demand |
| Code and literal data | 16 MiB combined before target translation. A string or field table must be within the ARM64 instruction's 1 MiB addressing range |
| Function | Eight parameters and up to 4,080 bytes for local and temporary slots |
| Call stack | 512 KiB runtime budget |
| Collections | Available memory and checked size calculations |
| Tensor storage | Eight bytes per cell, even for narrower numeric types |

## Measure performance

Run `./tools/bench-mac > timings.csv` on Apple Silicon or `./tools/bench > timings.csv` on x86-64 Linux. Linux needs GNU time or zsh for this optional benchmark. Use the same host, power settings and background workload when comparing revisions.

Each row covers 30 timed launches. The median is the mean of samples 15 and 16 in sorted order. The 95th percentile is sample 29. Peak memory is the largest resident high-water mark the OS reports for any single run. A short, small process can fall below the timer's reporting precision. The benchmark marks that measurement separately.

| Workload | Measured operation |
| --- | --- |
| `clean-build` | Build 514 reachable functions through the launcher without an incremental cache. |
| `one-function-edit` | Change a literal in one function. Check that the other functions were reused and the linked bytes match the clean build. |
| `run-sum` | Run the compiled tail-recursive sum of the first ten million positive integers. |
| `run-tensor` | Allocate a tensor with 2,097,152 entries, fill it and sum the entries. |

Build timing includes launcher and process startup, reading source and writing the image. Source generation, initial bootstrapping, warming the file cache and output validation happen outside the timed section. Retrieving and checking a cache can cost more than a clean build for a small program. Keep `--incremental` optional and compare both paths.

`--stats` reports emitted functions, bytes of code and data, and total executable bytes. Two builds can have the same file size even when their code sizes differ because Mach-O segments use alignment padding.
