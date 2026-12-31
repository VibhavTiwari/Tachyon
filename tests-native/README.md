# Local tests

Complete the [first build](../bootstrap/README.md#first-build). The full test suite uses OpenSSH, Git, tar and OpenSSL 3. The TLS checks on Mac look for OpenSSL 3 in `/opt/homebrew/opt/openssl@3/bin`. Linux resource limit tests use `prlimit`.

Run `./bin/tachyon test` from the repository root on an Apple Silicon Mac or x86-64 Linux. This tests the working tree, including uncommitted changes.

## Before a push

On an Apple Silicon Mac, run `./bin/tachyon setup` once in each clone. It installs the pre-push hook and tests the current commit without pushing. It recognises and upgrades the previous Tachyon hook. It leaves unrelated hooks and custom hooks directories alone.

The hook tests a temporary copy of each distinct commit at the tip of a branch or tag being pushed. A failure blocks the push. A deletion has no new commit to test. The hook executes code from those commits, so only push revisions you trust. Web edits, API writes and clients that skip hooks bypass this local check.

To uninstall, remove the copy of `pre-push` installed by setup from this clone's Git hooks directory.

## What runs

- The compiler rebuilds itself three times. The second and third executables must be byte-identical.
- The [hook tests](hooks.ty) use a local Git remote in a temporary directory. A broken commit must fail even if a fix is present in the working tree or index.
- [Target tests](targets.ty) build each output format twice, inspect headers, check literal alignment and verify iOS relocation records. Only local executables run in the native suite.
- The [bootstrap checks](bootstrap.ty) reproduce both checked-in drivers and reject a damaged seed without replacing the installed compiler. [Host checks](host.ty) cover redirected streams, binary reads, worker polling and cancellation.
- The [suite driver](../tools/suite.ty) runs host checks in a fixed order. [Process tests](process.ty) check exact argument passing, child status, private and shared memory and worker slot reuse in both modes.
- [Actor tests](../docs/actors.md) cover ordinary mailboxes, nested restart policies, replica delivery, parallel batches and compact counters. The [isolation test](actor_isolation.ty) checks buffer copies, invalid shared messages and inherited stream frames. The billion-counter test is opt-in because it needs over 2 GB of free memory.
- [Publisher checks](publishers.ty) create temporary Ed25519 and incompatible test keys with the host's OpenSSH tools. No credentials from a developer account are required. They check signed transitive dependencies and an offline cache.
- [Seeded program checks](../tools/replay.ty) replay outputs, invalid input, trap order, reduction and a deliberate slowdown. See [replay a seed](../docs/development.md#replay-a-seed) for the timing protocol.
- [Compiler proofs](../experimental/proofs/self) check the source of signed addition, subtraction and comparisons. Mutation tests must reject invalid arithmetic and guards.
- [Incremental tests](gates/src/incremental.ty) compare clean and cached builds after edits and check stale, truncated and damaged entries, unsafe cache paths and parallel output.
- [Compiler tests](internals.ty) check instruction encoding, relocations, decimal conversion and the signed Mach-O layout against fixed reference outputs.
- Each source case runs through check-only, development and production modes. A successful check must leave no executable. All modes must reject invalid programs with the same diagnostic.
- The suite runs valid programs in both build modes and compares standard output, standard error and exit status. The comparisons include embedded NUL bytes.
- macOS `codesign` verifies the compiler stages, repository examples, compiler tests and the small executable those tests generate.
- The [allocation probe](gates/src/ownership.ty) builds a temporary instrumented compiler. It checks that live block counts return to baseline after 100,000 updates, 20,000 distinct lines and 3,000 success and failure paths in each build mode.
- The [generated tests](gates/src/differential.ty) check 10,000 small programs in both modes. Run `./bin/tachyon run tests-native/gates --production -- differential "$PWD" "$PWD/build/replay315" 315` after bootstrapping to replay a single numbered case.
- [Projects](projects.ty), [file handling](gates/src/filecases.ty) and the [orders report](orders.ty) exercise the launcher and the native runtime. The [package test](package.ty) rebuilds a private installation, compares digests and removes it.
- [Collections](collections.ty) compare indexed maps and sets at five sizes. [Backend tests](gates/src/backend.ty) exercise deep calls and worker sharing. Run `./bin/tachyon run tests-native/gates --production -- backend "$PWD" "$PWD/build/long" --stress` separately for the large workspace and long literal tests.
- [Developer commands](gates/src/developer.ty) cover project creation, formatting, editor requests, debugging, packages, documentation, native adapters and generated edge cases.
- [Host kits](../tools/platform) and [mobile probes](../examples/mobile) check cross-built files and run local controls. The [platform guide](../docs/platforms.md) explains the remaining device tests.

- [Inference](inference.ty) compares generated binaries, parallel compilation and diagnostics. [Upgrade tests](../tools/maintenance.ty) keep two independent packages locked while rebuilding the report. The [review tests](stability.ty) reject incomplete and unsafe release evidence.
- [Workers](../experimental/tasks/host) exercise bounded queues and forced failures on loopback. [Data tests](../experimental/host/src/data.ty) compare gradients, training, model decoding and offline replay. [The reliability check](../experimental/tasks/host/src/testsoak.ty) runs for one minute, verifies checkpoints and tests interruption. [Mac job tests](../experimental/tasks/host/src/manager.ty) simulate login, stop, restart and failures in a temporary home. They never register a job. [Longer counter runs](../docs/tasks.md#choose-a-duration) and [large stream tests](../docs/data.md) run separately.
- [P3 tests](../docs/p3.md) cover live counter recovery, bounded parallel joins, training checkpoints, model rollback, CPU controls for the accelerator adapter and independent proof replay. Remote-host verification requires a separate run. Native GPU providers are pending.

Read the [safety rules](../docs/safety.md), [benchmark procedure](../docs/compiler.md#measure-performance) and [release checks](../docs/releasing.md). Benchmarks and release rehearsals run separately from ordinary pushes.

## Add a case

Each `.cases` file contains independent Tachyon programs. A header gives a unique name, an outcome and optionally the expected standard output using the [fixture reader’s escapes](prepare.ty). The outcome is `pass`, `reject` or a runtime error name from [traps.tsv](traps.tsv). Runnable programs accept `// stdin` lines as literal text with a trailing newline. For passing programs, `// stderr` supplies expected diagnostics in the same format.

```text
// case double-seven pass 14\n
fn main() { 7 * 2 }

// case wrong-input reject
fn main() { 1 + true }

// case zero-divisor divzero
fn main() { 5 / 0 }
```

Each runnable section of the [syntax guide](../docs/syntax.md) contains a Tachyon program and its expected output. Use an **Input** block before **Output** for programs that read standard input. Update [examples.tsv](examples.tsv) when a repository example changes. Run `./bin/tachyon run tests-native/prepare.ty --production -- "$PWD" "$PWD/build/expanded-cases"` with a new directory to inspect the expanded cases.

## Emulation

For emulator development, pass an absolute compiler path and a runner that accepts the executable path to `./bin/tachyon run tests-native/gates --production -- run "$PWD" "$PWD/build/emulation" COMPILER RUNNER`. Use a fresh output directory. This skips Apple's loader checks. The pre-push suite uses the local compiler.
