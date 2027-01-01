# Tachyon

Tachyon is an experimental programming language with a native compiler written in Tachyon. The compiler runs on Apple Silicon Macs and x86-64 Linux.

```tachyon
fn double(x) { x * 2 }
fn square(x) { x * x }
fn add(x, y) { x + y }

fn main() { 5.double().square().add(10) }
```

This program prints `110`. A dot passes the value on its left as the first argument. You can also write `add(square(double(5)), 10)`.

## Run the example

Clone a trusted revision and enter its directory.

```text
git clone https://github.com/VibhavTiwari/Tachyon.git
cd Tachyon
```

Run the command for your computer once.

| Computer | Bootstrap command |
| --- | --- |
| Apple Silicon Mac | `./bootstrap/native-macos-arm64 --verify` |
| x86-64 Linux | `./bootstrap/native-linux-x86_64 --verify` |

The [bootstrap driver](bootstrap/README.md) checks the compiler seed, builds the compiler from source and compares two successive builds. It installs the compiler in `build/tachyon` and the command line in `bin/tachyon`. Both stay inside the checkout.

```text
./bin/tachyon run examples/chains.ty
```

## Check host access

New projects start with [per-module permissions](docs/security.md#restrict-each-module-separately). Grant file or worker access only to the modules that use it. Check an older project before running it.

```text
./bin/tachyon --permissions examples/report
./bin/tachyon run examples/chains.ty --stdio-only
```

The first command lists host operations in the checked project. The second runs the arithmetic example with host operations disabled at compile time. On Linux x86-64, `--isolate` adds system call and resource limits.

## Build a project

The [orders report](docs/projects.md) reads a CSV file, totals paid orders by date and reports invalid rows. Run its tests and try it in a fresh directory.

```sh
work=$(mktemp -d)
./bin/tachyon test examples/report
./bin/tachyon run examples/report -- examples/report/orders.csv "$work/daily.csv"
cat "$work/daily.csv"
```

The sample total is 20,000 paise. The [first project guide](docs/projects.md) shows how to edit the program and investigate a failed test.

## Compile a program

| Command | Result |
| --- | --- |
| `./bin/tachyon examples/fold.ty --check` | Check the source without creating a program |
| `./bin/tachyon examples/fold.ty -o dev` | Build in development mode, the default |
| `./bin/tachyon examples/fold.ty --production --stats -o prod` | Run the Vulcan optimiser and report the size of the generated code and executable |

Run `./dev` or `./prod` to print `930`. Both builds use the same type and runtime checks. Without `-o`, the launcher writes `a.out` for macOS and Linux, `a.exe` for Windows and `a.o` for iOS. Android also uses `a.out`. If compilation fails, it leaves any existing output file intact.

## Read a line

```tachyon
fn main() {
    let name = input("Your name? ")
    let age = input[Int]("Your age? ")
    print(name)
    print(age + 1)
}
```

The first prompt reads text. The second checks that the answer is a whole number. See [standard input](docs/syntax.md#read-standard-input) for accepted types and error handling.

## Build for another machine

```sh
./bin/tachyon --list-targets
./bin/tachyon examples/chains.ty --target linux-x86_64 --production -o chains-linux
./bin/tachyon examples/chains.ty --target windows-x86_64 -o chains.exe
```

Copy the output to a machine matching its target. The [target table](docs/compiler.md#platform-support) covers macOS, Linux, Windows, Android command-line programs and iOS object files.

## Start a project

```sh
./bin/tachyon new tickets
./bin/tachyon fmt tickets
./bin/tachyon test tickets
./bin/tachyon run tickets
```

The new project includes a test and a program that prints `9`. The [developer guide](docs/development.md) covers editor support, error traces, profiling and sharing a library offline.

## Learn the language

The [syntax guide](docs/syntax.md) pairs each program with its expected output.

- [Native actors and live upgrades](docs/actors.md), [proof checking](docs/proofs.md) and [last-use ownership](docs/ownership.md)
- [Type inference](docs/syntax.md#type-inference), [storage and tensor views](docs/numeric.md)
- [Variables and printing](docs/syntax.md#the-basics) and [reading input](docs/syntax.md#read-standard-input)
- [Modules and tests](docs/syntax.md#projects-and-tests), [early returns and errors](docs/syntax.md#handle-bad-input-and-return-early) and [file operations](docs/files.md)
- [Constants and formatted text](docs/syntax.md#constants-and-text), [sorting](docs/syntax.md#sorting-and-taking-items), [generics and borrowing](docs/syntax.md#generics-borrows-and-closures)
- [Functions and types](docs/syntax.md#calls-and-types), [newlines](docs/syntax.md#newline-rules) and [loops](docs/syntax.md#loops)
- [Collections](examples/collections.ty), [pattern matching](examples/jobs.ty) and [memory ownership](docs/syntax.md#memory-and-ownership)
- [Tensor shapes](docs/syntax.md#tensors-and-shapes), [numeric types](docs/syntax.md#typed-tensors) and [matrix multiplication](examples/tensor.ty)

## Experiments

Try [JSON field selection](docs/json.md), [worker deadlines and recovery](docs/actors.md) or [training with checkpoint replay](docs/numerics.md).

Run [actor batches](docs/actors.md) across four processes, check [Vulcan's integer rules](docs/proofs.md) or try [a small CPU model](docs/data.md). The separate [task pool](docs/tasks.md) uses a Tachyon coordinator with bounded local connections.

```sh
./bin/tachyon run experimental/actors --production -- parallel
./bin/tachyon run experimental/proofs/self --production -- compiler
./bin/tachyon tasks experimental/tasks/example experimental/tasks/square.ty
./bin/tachyon run experimental/data -- group experimental/data/countries.csv <experimental/data/transactions.csv
```

The [experimental guide](docs/syntax.md#experimental-contracts-and-services) also covers checked slice contracts, live upgrades, columnar data, transformer training and accelerator experiments. Accelerator tests currently exercise the CPU implementation.

## Development

The [implementation audit](docs/audit.md) records what passed, where timings changed and which platform and safety claims still need evidence.

Run `./bin/tachyon test` to rebuild the compiler and run the [local tests](tests-native/README.md). On an Apple Silicon Mac, run `./bin/tachyon setup` once per clone to test commits automatically before pushing.

The push hook includes a one-minute reliability check. To run the [local counter test](docs/tasks.md#check-reliability-on-your-mac) indefinitely on a Mac, use `./bin/tachyon soak-mac start`. Use `./bin/tachyon soak-mac status` to inspect it and `./bin/tachyon soak-mac stop` to turn it off, including at login.

See the [compiler overview](docs/compiler.md) for the build process, platform support and current limits. [Language proposals](docs/proposals.md) are separate from the supported syntax.

The [L2 review](docs/l2.md) lists the tested scope of all 40 areas. The [development plan](docs/roadmap.md) prioritises the remaining 12, the evidence each needs and the next five projects. Use the [package guide](docs/development.md#pin-the-publisher) to pin signing keys for offline builds.

See the [development roadmap](https://github.com/VibhavTiwari/Tachyon/blob/main/docs/Tachyon-Roadmap.xlsx), [P1 results](docs/p1.md), [P2 results](docs/p2.md), [P3 results](docs/p3.md), [compatibility policy](docs/compatibility.md), [Vulcan benchmarks](docs/vulcan.md), [platform checks](docs/platforms.md) and [release checks](docs/releasing.md).
