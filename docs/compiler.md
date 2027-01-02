# How Tachyon builds a program

## Compilation

1. The [project reader](../tools/project.ty) checks the manifest and frames each source using its actual byte length. A project with locked dependencies consumes a private, verified snapshot. The [project loader](../compiler/modules.ty) starts at the entry module. The [lexer](../compiler/lex.ty) splits each imported source into tokens once per build. An import cycle reports the complete path. The compiler reads [declarations](../compiler/declarations.ty) before parsing bodies, so a function can call another function defined later.
2. The [parser](../compiler/parser.ty) and [type checker](../compiler/types.ty) check every function, including unused ones. An error in an unused function still stops the build. A [generic call](../compiler/generic.ty) is specialized using its type arguments and the exact types of any remaining unannotated parameters. The type checker indexes structural types and compares candidate types in full before reusing a descriptor.
3. In production mode, [Vulcan](../compiler/vulcan.ty) propagates constants, simplifies arithmetic and removes branches with known outcomes. It follows the remaining calls from `main` to decide which functions to emit.
4. The compiler selects runtime groups for the functions it emits. Programs that use line input share a string ownership strategy across the source file. When all input calls disappear and remaining strings are static, Vulcan can use literal addresses directly and omit the dynamic string runtime.
5. The [backend](../compiler/lower.ty) emits a fixed set of ARM64 instruction forms. The [linker](../compiler/link.ty) retains [calls and data addresses](../compiler/machine.ty) as symbolic operations until each backend resolves them. For [x86-64](../compiler/x86.ty) and [RISC-V](../compiler/rv.ty), a [second pass](../compiler/translate.ty) converts the forms to native instructions and relocates the references before writing the executable. No translation runs when the program starts.

A direct last use can pass ownership to the next slot, caller or callee. The [ownership pass](../compiler/ownership.ty) cancels a tentative transfer when it sees another use. Shared data remains subject to [deterministic cleanup](ownership.md).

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

The Linux and Android targets use position-independent code and a non-executable stack. The Android and Linux ARM64 outputs share the same system call interface and can be identical. The [mobile examples](../examples/mobile/README.md) show how to embed the outputs using the platform development tools. The [target kits](platforms.md) also include experimental self-hosting tests for Linux ARM64 and Windows x86-64. The [file and command-line APIs](files.md) are available for macOS, Linux and Android. Cross-compilation alone cannot verify loading, signing or device permissions. Run tests on the destination system before distributing a build.

## Optimisation and safety

Vulcan can keep small scalar functions in registers, inline simple integer helpers and turn eligible direct self calls in tail position into jumps. An inlined helper keeps the same checked arithmetic. It evaluates effectful inputs exactly once in source order. See [sum.ty](../examples/sum.ty). A direct read can borrow a live local if no intervening operation can replace it. Updates still check for shared owners before reusing storage.

On ARM64 and x86-64, production builds can add or subtract packed bytes in groups of 16, with an optional positive integer multiplier up to 2,147,483,647. Only a complete group uses a vector load. The remaining bytes run one at a time. All contributions have the same sign. A checked addition or subtraction catches overflow without letting a later value cancel it. Floating-point loops retain their original order. Other loop bodies use the ordinary path. The compiler can omit a redundant check when a constant proves the operation safe. For example, division by the literal `2` can never divide by zero.

The [Mach-O writer](../compiler/image.ty) signs each executable. Compilers running on Apple Silicon use [hardware SHA-256 instructions](../compiler/sha.ty) for compression. Other hosts use the portable implementation. Both paths produce the same page hashes.

## Project edit measurements

On 1 January 2027, 20 paired production runs on shared x86-64 Linux used four modules and 128 arithmetic helpers. Both clients called the same shared function. Each round started with empty compiler caches and warm OS files. The order of compilers alternated. Rust 1.85.1 used `-C opt-level=3 -C overflow-checks=yes -C incremental=inc`. Tachyon used `--production --incremental`. Elapsed time includes launch and linking. Peak RSS uses GNU time's maximum resident size, not the sum of simultaneous processes.

| Change | Tachyon median / p95 (ms) | Rust median / p95 (ms) | Tachyon peak (KiB) | Rust peak (KiB) |
| --- | ---: | ---: | ---: | ---: |
| Empty cache | 29.59 / 41.30 | 382.99 / 618.53 | 2,432 | 132,916 |
| One caller | 32.98 / 52.97 | 316.31 / 483.17 | 2,432 | 125,428 |
| Shared calculation | 36.12 / 47.41 | 321.88 / 416.01 | 2,432 | 125,956 |
| Public parameter and both callers | 35.96 / 49.37 | 377.89 / 442.93 | 2,432 | 129,156 |
| Module rename and both imports | 37.21 / 53.79 | 399.28 / 477.28 | 2,432 | 130,424 |

Each helper adds its index from 1 through 64 to its input. The left and right modules each sum their 64 results for inputs 3 and 4, apply the shared adjustment and add a local offset. The edit sequence changes the left offset from 1 to 7, the shared offset from 3 to 4, then adds a parameter with value 1 to both calls. It renames the shared module and finally deletes it. Both compilers rejected the deletion. Every successful Tachyon build matched its clean binary. Both programs returned the expected answer at every step. The [project tests](../tests-native/projects.ty) check the same edit categories in both modes.

An earlier [arithmetic comparison](../tools/compare-rust.ty) ran 30 alternating pairs on the same host with overflow checks. Median build CPU times were 8.39 ms for Tachyon and 415.38 ms for Rust. Median execution CPU times for ten million modular updates were 160.44 ms for Tachyon and 60.42 ms for Rust. For current tests, see [integer loops](vulcan.md#integer-loops) and [how to compare both loop counts](platforms.md#compare-one-checked-integer-loop-with-rust). These small programs do not predict the speed of an arbitrary project.

## Incremental and parallel builds

```sh
./bin/tachyon examples/sum.ty --production --incremental --stats -o sum
./bin/tachyon examples/sum.ty --production --jobs 4 --stats -o sum
```

Both flags are optional. A matching compiler, mode, target, source path and identical input permit reuse of the final output. A project snapshot includes the entry selection and the names and contents of the files under `src/`. After an edit, the compiler checks the imported sources again. It can reuse a function when its checked representation, defining module, signatures, layout and runtime match. A body-only change can reuse the caller's code. Calls and data addresses are resolved for the new output.

`--jobs N` accepts 1 to 16 workers. The compiler parses and checks the program once, then shares the result through a private temporary file. Workers split function generation. The linker uses the same checked program. The temporary file is separate from the persistent cache. Unused token storage stays out of the file. Workers restore each live region at its original offset. The front end finishes the build directly if the checked program needs more than 64 MiB on disk or its restored body exceeds 1 GiB. Starting extra processes and sharing the program can cost more than the workers save. See the [measurements](vulcan.md).

The [incremental driver](../tools/incremental.ty) is written in Tachyon. The launcher builds it on demand in the local build directory. It checks ownership of the home and cache directories, hashes the compiler and verifies a private snapshot before using a bundle. On a hit it compares every source byte before returning the cached executable. Each worker opens the same private, immutable request. Its slot comes from the command line. Workers return only newly generated functions. The linker validates reusable records against the checked program again and resolves the final addresses. Small key values occupy one byte. Larger values retain all 64 bits, and instruction pairs share one word. The coordinator waits for every started worker. A failed worker or an unsuitable home directory sends the original source through the clean compiler. Temporary request files skip disk sync, while final cache entries retain a checked write, sync and rename.

The cache in `~/.tachyon-cache` contains source and native code. Keep it private. The driver checks permissions and verifies a checksum before reuse. It falls back to a normal build if there is no suitable private cache. Entries larger than 64 MiB are skipped. Removing the cache is safe between builds.

## Memory and limits

Shared immutable values carry an owner count. The compiler emits cleanup instructions when a value is replaced or leaves scope, including exits through `break` and `continue`. The last owner releases the storage. A small slice can keep an entire buffer alive. [ownership.ty](../examples/ownership.ty) shows how a view preserves the earlier values when a list changes.

The allocator reuses small blocks and returns large allocations to the operating system. An update can reuse an exclusively owned buffer. Growing a collection can copy its contents. Maps and sets use a separate lookup index alongside their entries. Equal hash buckets still require an exact key comparison. Updating a shared collection can copy it and rebuild the index.

| Resource | Current limit or cost |
| --- | --- |
| Compiler workspace | 2 GiB of virtual address space per compiler process. A rejected allocation reports the budget, bytes used and requested word count |
| Code and literal data | 64 MiB combined before target translation. Distant literals use a position-independent ARM64 stub or a native relocation on x86-64 and RISC-V |
| Function | 16 parameters for a named function. Eight combined parameters and captures for a closure. Up to 4,096 stack slots or 32 KiB per frame |
| Call stack | 768 KiB for command-line targets and 512 KiB for iOS objects. Every non-leaf user function checks its entire frame, including saved registers, before extending the stack |
| Collections | Available memory and checked size calculations |
| Tensor storage | One byte per UInt8 cell, four per Float32 cell, eight for other types. See [tensor views](numeric.md) |

## Measure performance

Run `./bin/tachyon bench-workers` to compare one and four workers and to time a nested arithmetic loop. The [Vulcan measurements](vulcan.md) include the current limits and test workloads.

Run `./bin/tachyon bench > timings.csv` on Apple Silicon or x86-64 Linux. Use the same host, power settings and background workload when comparing revisions.

Each row covers 30 timed launches. The median is the mean of samples 15 and 16 in sorted order. The 95th percentile is sample 29. Peak memory is the largest resident high-water mark the OS reports for any single run. A short, small process can fall below the timer's reporting precision. The benchmark marks that measurement separately.

| Workload | Measured operation |
| --- | --- |
| `clean-build` | Build 514 reachable functions through the launcher without an incremental cache. |
| `one-function-edit` | Change a literal in one function. Check that the other functions were reused and the linked bytes match the clean build. |
| `run-sum` | Run the compiled tail-recursive sum of the first ten million positive integers. |
| `run-tensor` | Allocate a tensor with 2,097,152 entries, fill it and sum the entries. |

Build timing includes launcher and process startup, reading source and writing the image. Source generation, initial bootstrapping, warming the file cache and output validation happen outside the timed section. Retrieving and checking a cache can cost more than a clean build for a small program. Keep `--incremental` optional and compare both paths.

`--stats` reports emitted functions, bytes of code and data, and total executable bytes. Two builds can have the same file size even when their code sizes differ because Mach-O segments use alignment padding.
