# Developer commands

Run these commands from the Tachyon checkout. Use directories you control. Running a program, test or adapter gives it your permissions.

## Start and format a project

```sh
./bin/tachyon new tickets
./bin/tachyon fmt tickets
./bin/tachyon fmt --check tickets
./bin/tachyon test tickets
./bin/tachyon run tickets
```

The example prints `9`. The formatter handles one source file or the files in a project's `src`. It indents blocks by four spaces, keeps line boundaries and ignores braces inside strings and comments. The check option reports the first file that needs formatting without writing it.

## Use an editor

Configure an editor with a language server command of `/path/to/bin/tachyon lsp /path/to/project`. Communication uses standard input and output. The launcher compiles the [Tachyon language server](../tools/dev-lsp.ty) into a private directory for each session. It snapshots project files and invokes the compiler for diagnostics. The server reads JSON messages of up to 16 MiB and accepts local source files directly inside the project's `src` directory.

With `import prices as p`, type `p.` to see the module's public functions, records, enums, traits and constants. Jump to a member's definition or hover over its name. A rename of `prices.cost` updates `p.cost(2)` and the source name in `from prices import Item, cost as fee`. The local alias `fee` and a separate `cost` declared by the client keep their names.

The server checks unsaved buffers in a temporary project. It publishes the first compiler error with its file and position. It supports full document updates, UTF-16 positions, function completion, signature and local type hints, definition lookup and rename edits across project imports. It preserves explicit aliases when renaming the underlying export. Tests also cover unrelated functions of the same name, ordinary record fields, dot calls, comments and clashes. Rename can decline a file with formatted text where the index could miss a reference. Rename also declines method names used by a trait because the editor cannot identify every implementation. The editor applies the edits. Check the preview before saving.

Navigation uses a source index for ordinary one-line declarations. It does not resolve individual enum cases, trait dispatch or specific overloads. Multiline declarations, complex nested scopes, generated names and dependencies outside the project's own `src` can be missing from the index. Hover shows declared types, inferred parameter labels and some literal types. It leaves other inferred types unspecified. Use `--check` for authoritative type checking.

## Investigate a failure

Save this program as `cost.ty`.

```text
fn divide(n) { 9 / n }
fn main() {
    let n = -7
    let flag = true
    let xs = [n, 7]
    divide(xs.sum())
}
```

| Command | What to expect |
| --- | --- |
| `./bin/tachyon explain cost.ty` | Check the file. Try changing `7` to `false` to see a bad type. Undo the change before continuing. |
| `./bin/tachyon debug cost.ty cost.ty:3 n` | Stop after evaluating the declaration on line 3 and display `n = -7`. |
| `./bin/tachyon debug cost.ty cost.ty:4 flag --production` | Report that the optimiser removed the local. |
| `./bin/tachyon trace cost.ty` | Show the division by zero and the active calls to `divide` and `main`, including their file and function header line. |
| `./bin/tachyon profile cost.ty` | Count successful heap allocations, including those before the error. |

The last three commands in the table deliberately return failure. You can use a project directory in place of the first file. Add program arguments after `--`. A breakpoint accepts a module filename, declaration line and one Int or Bool local. It terminates the observed process on the first hit. Earlier side effects still occur. There is no interactive resume or variable editing.

Tracing and profiling build a temporary, instrumented copy of the compiler. Ordinary executables have no probes. Traces show up to 32 active calls, with tail calls replacing their callers. Locations point to function headers. Profiling counts allocator requests, including reused blocks. It cannot measure live memory or elapsed time. Use the [benchmark procedure](compiler.md#measure-performance) for timings.

## Publish and reuse a library offline

Make a folder called `prices` with a file named `src/prices.ty`.

```text
module prices

/// Double one ticket price.
/// example double(2)
pub fn double(x) { x * 2 }
```

```sh
./bin/tachyon doc prices
./bin/tachyon doc prices ticket
./bin/tachyon publish prices prices 1.0.0 local-registry
./bin/tachyon history prices local-registry
printf 'prices 1.0.0\n' > tickets/dependencies.txt
./bin/tachyon resolve tickets local-registry
```

The first argument to `publish` is the source directory. The next two give the package name and exact version. The fourth argument names a local registry directory. An optional fifth argument signs the release. This example uses the new `tickets` project above. Put these lines in its `src/main.ty`.

```text
module main
from prices import double
fn main() { double(21) }
```

Run `./bin/tachyon run tickets` to get `42`. Keep `dependencies.txt` and `Tachyon.lock` with the project. The project-local `.tachyon-cache` contains verified sources for offline builds. After resolution, building needs only the locked cache. Keep a copy of that cache to reproduce an installation on a disconnected machine.

- Give each dependency its own line with the name and an exact three-part version. Resolve a library's own dependencies before publishing it. Conflicting transitive versions and duplicate module names fail resolution.
- The documentation command prints a searchable text reference for public functions. Use one-line signatures. Start each `/// example` with the function name and an opening parenthesis. Examples compile from a separate caller, so a stale or private name fails. Documentation generation never runs them.
- Publish library modules with at least one public function per file. The registry checks the exports and examples and compares SHA-256 manifests before and after copying. Published versions are immutable. `./bin/tachyon withdraw prices 1.0.0 local-registry` blocks new resolutions. Existing locked builds keep using their verified cached contents.
- Each build checks the cached files again. Without a publisher policy, unsigned packages rely on a trusted local registry. Review lock changes, use private directories and avoid simultaneous writers.

### Pin the publisher

Use a separate Ed25519 key. Protect the private key outside the project and registry. Obtain the full public key from the author through a channel you trust. Copy only the algorithm and the Base64 key, dropping the comment. Prefix those two fields with the exact package name. For example, the consumer's `tickets/Tachyon.publishers` file has the following layout. The angle brackets stand for a value you supply.

```text
prices ssh-ed25519 <full Base64 public key>
```

Starting from the library above, the author can publish a new signed version. The consumer updates the dependency and resolves it with the reviewed policy in place.

```sh
./bin/tachyon publish prices prices 1.0.1 local-registry /private/path/to/signing_key
printf 'prices 1.0.1\n' > tickets/dependencies.txt
./bin/tachyon resolve tickets local-registry
./bin/tachyon run tickets --production
```

- Publishing checks the key type and verifies the signature before making a release visible. The message is `tachyon-package-v1 NAME VERSION SHA256` followed by LF. The hash covers the canonical manifest of module files and optional dependency list. The namespace is `tachyon-package-v1`. Signing and verification use the host's [OpenSSH key tool](https://man.openbsd.org/ssh-keygen.1) at `/usr/bin/ssh-keygen`. The signing command needs access to the private key.
- A policy applies to **all** direct and indirect dependencies. Declare each package once. Empty lines and lines starting with `#` are ignored. Every signed lock entry pins the version, digest and complete key. Commit the policy and lock together. The registry cannot nominate a key.
- Locked builds check the signed metadata on a private copy before compiling it. No registry connection is required. Signed cache entries distinguish versions and keys even when their source files match. An invalid signature, missing policy, stale pin or conflicting version stops the build.
- For a key change, verify the replacement independently, update the policy, resolve a new signed release and review all lock changes. There is no automatic revocation or anti-rollback service. Keep the project, configuration and cache under trusted control. A valid signature alone cannot establish that a library behaves safely.

The [publisher test](../tests-native/publishers.ty) creates disposable keys, tests a two-author dependency chain and relabelled packages, restores an older valid version and checks offline and damaged-cache builds.

## Call a native adapter

An adapter runs in a separate process. Its executable path must be supplied explicitly. The compiler never links an external library or loads a package's native code. Use the same fixed-width contract on both sides. For example, put this interface in `request.abi` and obtain the provider's declaration separately.

```text
tachyon-v1 little
input 8 8
field amount i64 0
output 8 8
field total i64 0
```

The two numbers after each record name give byte size and alignment. Each field specifies its name, type and zero-based offset. Integers use `i8`, `u8`, `i16`, `u16`, `i32`, `u32`, `i64` or `u64`. Floats use `f32` or `f64`. Each record must have natural alignment, no gaps and a size of 1 to 65,536 bytes. Values are little-endian. Pointers and shared ownership are forbidden.

```sh
./bin/tachyon native-check request.abi provider.abi
./bin/tachyon native-call request.abi provider.abi ./adapter <input.bin >result.bin
```

The command checks both layouts, requires identical declarations and sends one complete record to the adapter on standard input. The adapter owns its own memory. It writes one output record and exits with zero on success. Output stays private until both the exit code and size are valid. A shell redirection can truncate an existing destination before startup, so use a new output file. This interface checks declarations and record lengths. It cannot verify the adapter implementation or sandbox it.

## Variable-length buffers

[The buffer adapter](../experimental/buffers.ty) runs as a separate program. Compile it with `./bin/tachyon experimental/buffers.ty --stdio-only --production -o build/buffers`. Write one request, close standard input, and read the response. Only use the result after a zero exit. The sender and receiver each own their bytes. Addresses, handles and borrowed views never cross the interface.

| Byte offset | Width | Meaning |
| --- | --- | --- |
| 0 | 4 | ASCII `TYB1` |
| 4 | 1 | Bytes per element, one of 1, 2, 4 or 8 |
| 5 | 1 | 0 for copy, 1 to reverse the order of elements |
| 6 | 2 | Zero, reserved |
| 8 | 4 | Unsigned little-endian element count |
| 12 | 4 | Unsigned little-endian nonzero request ID |
| 16 | variable | Exactly count × width bytes, at most 1 MiB |

The response preserves the ID, count and width. The high bit of byte 5 is set. Reversing never changes the bytes inside an element. A malformed request exits with status 2 and emits no payload. A single fixed workspace bounds storage even if the declared count is invalid. [The tests](../tests-native/buffers.ty) include the empty and maximum lengths, invalid headers, truncation and trailing bytes.

This interface requires a copy and a process launch. Direct library bindings, shared ownership across languages and zero-copy lifetime checks remain open.

## Restrict host calls at compile time

Use `--stdio-only` with `--check`, `--dev` or `--production`. The front end rejects file I/O, directory operations, program arguments, child processes and worker operations when resolving their runtime dependencies. The checks apply before optimisation. The program can still compute, use its workspace and read or write standard streams. Identical allowed programs produce the same binary with and without the flag. Incremental cache reuse and parallel compilation are disabled for this profile. It neither isolates the compiler and package tools nor provides operating system containment, timeouts or memory quotas.

## Generate regression cases

`./bin/tachyon edges` checks both compiler modes against independent expected values for 56 boundary cases. The [case specification](../tools/dev-edges.txt) lists an operation and an inclusive input interval. A single-input regression may supply its own expected integer, such as `index 1 1 8`. Run a custom file with `./bin/tachyon edges path/to/file.spec`.

The generator accepts a bounded set of operations. It never evaluates shell code from a spec. On a mismatch it tries removing the wrapper function and intermediate variable while retaining the same failing stage, output and diagnostic. The result is the smallest reproducer found by those simplifications. The generator runs locally without a model or a network service.

For a fix, determine the expected result separately from the compiler, retain a regression case, then run the [complete local suite](../tests-native/README.md) with `./bin/tachyon test`. The [developer tests](../tests-native/gates/src/developer.ty) include a deliberately incorrect expectation to verify the reducer.

### Replay a seed

Run from the repository root. Choose a fresh absolute directory and a seed between 1 and 2,147,483,646.

```text
./bin/tachyon run tools/replay.ty --production -- "$PWD/build/seed-42" 42
```

The [generator](../tools/replay.ty) produces programs from a sequence of 12 operations. A separate evaluator computes the expected output. It covers integer updates, calls, borrowing, conditional effects, short-circuiting, loop control, the order of output and the first trap. Wrong types and use after a move must fail compilation. It checks both binary modes. Reuse the seed in a new directory to reproduce the same inputs.

The final generated program has an intentional off-by-one error. The reducer tries removing one operation at a time, starting over after each successful removal. It keeps the terminal expression, mode and failure category fixed and replays the reduced result. The suite requires this control to reach zero preceding operations. A real mismatch leaves the reduced source in the run directory. This is local minimisation within this grammar.

The other control compares one and twelve repetitions of an identical, checksum-checked computation. For your own trusted executables, pass `compare /absolute/baseline /absolute/candidate` instead of the directory and seed. Each must accept the argument `A`, verify its own answer and exit successfully. Two warm-up pairs precede nine measured pairs in alternating order. The command reports a slowdown with exit 1 only if the median child CPU time at least doubles and at least eight of the nine pairs also cross that threshold. An inconsistent signal from the median or a majority of the pairs returns 3. Repeat on a quiet machine. A test failure returns 2. A zero exit only means this detector saw no large regression. The coarse threshold catches the deliberately slow control. Use repeated dedicated-host measurements to investigate smaller differences.
