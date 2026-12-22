# Local compiler checks

On an Apple Silicon Mac, run `./bin/tachyon test` from the repository root.
`./tools/setup-mac` installs the same checks for each distinct commit at the
tip of a branch or tag in a push. The hook tests themselves use a local,
file-only Git remote in a temporary directory.

The suite rebuilds the compiler and checks that stages two and three are
byte-identical. It checks 784 source cases in each of three modes, including
112 guide programs and 14 repository examples. Check-only mode must leave
no executable. Development and production builds run with checks for
stdout, stderr and exit status, including embedded NUL bytes. All three
modes must reject invalid programs with the same diagnostic.
Apple’s `codesign` verifies the compiler stages, example
programs, compiler tests and the small executable they generate.

## Add a case

Each `.cases` file contains independent Tachyon programs. A header gives a
unique name, an outcome and optionally the expected stdout using shell
`printf %b` escapes. The outcome is `pass`, `reject` or a runtime error name
from `traps.tsv`. For passing programs, `// stdin` and `// stderr` lines
supply literal text with a trailing newline.

```text
// case double-seven pass 14\n
fn main() { 7 * 2 }

// case wrong-input reject
fn main() { 1 + true }

// case zero-divisor divzero
fn main() { 5 / 0 }
```

Guide programs and expected output come directly from the paired fences
in `docs/syntax.md`. Update `examples.tsv` whenever an example changes.
Use `./tests-native/prepare /tmp/tachyon-cases` with a new directory to
inspect individual inputs and expectations.

## Coverage and limits

The corpus preserves source-level cases from the previous suite, with
equivalent duplicates merged. `internals.ty` replaces the compiler entry
point to test instruction encoding, relocations, decimal conversion and
the complete signed Mach-O layout against fixed reference outputs.

These tests check observable ownership and error behaviour. They do not
count every allocation or inject OS failures, short writes or interrupts
as the previous simulator did. Checks specific to the previous compiler's
internal tree representation and exact wording of diagnostic hints have
also changed.

For emulator development only, set `TACHYON` to a compiler command and
`RUNNER` to a command accepting an executable path, then run
`./tests-native/run`. This bypasses Apple's signature and loader checks.
The pre-push suite clears both overrides.
