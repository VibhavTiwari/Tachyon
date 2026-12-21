# Tachyon

Tachyon is an experimental functional language for Apple Silicon. Its compiler generates ARM64 instructions, links them and writes an ad-hoc signed macOS executable. Development and production share the same type checks, runtime checks and machine-code generator. The production build also runs the Vulcan optimiser.

[Read the syntax guide](docs/syntax.md) for complete programs, their output and a separate section for proposals.

## Set up local testing on a Mac

Run this once in a new Terminal window on an Apple Silicon Mac. You need Git, native ARM64 Python 3.9 or newer and macOS `codesign`.

```sh
git clone https://github.com/VibhavTiwari/Tachyon.git
cd Tachyon
./tools/setup-mac
```

If you already have a clone, open it on the main branch and run `git pull --ff-only && ./tools/setup-mac`. Setup checks the prerequisites, installs a Git pre-push hook for this clone and tests the current commit without pushing it. It leaves any existing custom hook or hooks folder alone.

For later pushes, Git runs the full suite on a temporary copy of each distinct branch or tag tip you are sending. A failed test, skipped test or missing runner blocks the push. Uncommitted files stay untouched. Deleting a branch or tag sends no code to test. Only push revisions you trust, since the hook runs their test code on your Mac.

Run `./bin/tachyon test` to check your current files, including uncommitted changes. It also builds six programs in both modes, verifies all 12 signatures, runs the binaries and checks their output. Tests run locally without network access. Only the initial clone and normal Git synchronisation need GitHub.

Each clone needs its own setup. GitHub edits, API writes and clients that skip Git hooks bypass these checks. To uninstall, remove the installed copy of `pre-push` from this clone's Git hooks folder and run `git config --local --unset tachyon.python`.

## Run your first program

On an Apple Silicon Mac with Python 3.9 or newer, run these commands in the repository root.

```sh
./bin/tachyon examples/factorial.ty -o factorial
./factorial
```

The result is `120`. Git downloads the source. Both `./bin/tachyon` and `python3 -m tachyon` run the same compiler, currently written in Python using its standard library. It invokes no C compiler, LLVM, external assembler, linker or signing tool. The resulting executable runs without Python. You can build on Linux, but running these Mach-O executables requires an ARM64 Mac.

```
fn factorial(n) {
    if n <= 1 { 1 } else { n * factorial(n - 1) }
}

fn main() { factorial(5) }
```

Use `--check` for diagnostics without an output file. Compare the two modes on the same input with these commands.

```sh
python3 -m tachyon examples/fold.ty --dev --stats -o dev
python3 -m tachyon examples/fold.ty --production --stats -o prod
./dev
./prod
```

Both print `930`. Vulcan folds constant arithmetic and removes the unused branch. The executable can remain the same size because macOS uses aligned segments. Successful builds replace the selected output file. An unsuccessful build leaves the previous output untouched.

## Calling functions

Start each function definition with `fn`. Use an ordinary call like `factorial(5)` for a single step. For a sequence, read [chains.ty](examples/chains.ty) from left to right.

```
fn double(x) { x * 2 }
fn square(x) { x * x }
fn add(x, y) { x + y }

fn main() { 5.double().square().add(10) }
```

Double 5 to get 10, square 10 to get 100, then add 10 to get **110**. The same expression written with ordinary calls is `add(square(double(5)), 10)`.

A dot passes the value on its left as the first argument. Write `x.f()` for `f(x)` and `x.f(y)` for `f(x, y)`. Every call requires parentheses. To apply a call to a whole sum, use `(a + b).square()`. In `a + b.square()`, only `b` gets squared.

## Reading an error

Use `python3 -m tachyon tickets.ty --check` to check the code without creating an executable. For example, if you defined `price` but typed `prcie` on line 3, all three modes show the same problem.

```text
tickets.ty:3:5
    prcie * 2
    ^^^^^
'prcie' isn't defined here. Did you mean 'price'?
```

The numbers identify the line and column. The marks point to the spelling to check. Tachyon only suggests a name when it finds one close match in scope. It leaves your code unchanged.

Errors during execution, such as division by zero, explain what to check. The current runtime does not include source locations.

## Newlines and loops

Braces define the block. A complete line ends a step. Continue after an operator, within parentheses or brackets, or by putting a dot at the start of the next line. Indentation is optional. A semicolon can separate steps on one line. In an expression like `let n = 5` followed by `-n` on the next line, the minus starts a new expression.

```tachyon
fn main() {
    var total = 0
    for n in 1 to 9 step 2 {
        total = total + n
    }
    total
}
```

This adds 1, 3, 5, 7 and 9 to get 25. Use `to` to include the end and `until` to stop before it. The default step is 1. Use `step -1` to count down. A zero step fails at runtime. Loops also support `for item in items`, `while`, `break` and `continue`. See [loops.ty](examples/loops.ty).

## Values and collections

- Label inputs with their types, as in `fn total(xs: List[Int]) -> Int { xs.sum() }`. Inputs default to signed 64-bit integers. Return types and local types are usually inferred. Add a return type for recursive functions that return another type. A final number, boolean or string in `main` prints automatically. A loop, assignment or call to `print` produces no extra output.
- Use `let` for a fixed name or `var` to assign another value of the same type. Updates return new collections. Old values remain valid. Evaluation is eager and left to right, except for short-circuit logic and conditional branches.
- [collections.ty](examples/collections.ty) looks up a price. For lists and maps, `items[key]` and `items.get(key)` return an option. Match `Some(value)` or `None`. Use `get_or` with a fallback or `at` to stop on a missing value. Map keys and set members can be whole numbers, text or booleans.
- Arrays keep a fixed length. A slice such as `xs[1 until 3]` shares entries 1 and 2 for a list, array or deque. Packed bytes accept values from 0 to 255. A byte slice widens the selected values into a new `Slice[Int]`.
- [orders.ty](examples/orders.ty) filters a list of records and totals the paid orders. Tuples group values by position. Enums, `Option` and `Result` support exhaustive matching. [jobs.ty](examples/jobs.ty) uses a set and a min-heap to process jobs in order.
- [tensor.ty](examples/tensor.ty) multiplies two nonempty rectangular grids of integers. Tensors support arbitrary rank, checked indexing, reshaping, axis permutations, addition, summation and two-dimensional matrix multiplication.
- Both modes check overflow, zero divisors, bounds, shape, byte values and storage limits. Integer division rounds towards zero. Direct self calls in tail position reuse the current frame. See [sum.ty](examples/sum.ty).

## Memory and ownership

Tachyon requests storage from macOS on demand. The compiler moves owned values and inserts cleanup at scope exits and reassignments, including exits via `break` and `continue`. A function can return a view safely. Shared immutable values use local owner counts similar to Rust’s `Rc`. The final owner releases the value and any children it owns. Published objects are immutable, so the language cannot build a reference cycle. There is no tracing collector, background scan or pause for cycle collection.

The [allocator](tachyon/allocator.py) reuses small slots and returns large allocations directly to the OS. It can cache one idle 16 KiB slab per size class. A replaced list, array, deque or byte buffer can reuse storage for scalar updates when it has a single owner. Other updates can copy data. [ownership.ty](examples/ownership.ty) keeps an old slice alive, replaces a score 100 times and reads a tensor larger than the previous 384 KiB limit.

## Typed tensors

```tachyon
fn main() {
    let image: Tensor[Float32, 3, 224, 224] = fill(1.25, [3, 224, 224])
    print(image.rank())
    image.at(2, 223, 223)
}
```

This prints 3 and 1.25. Use `Tensor[T]` for shapes known at runtime or include dimensions in the type to check a particular shape. Bare `Tensor` still means `Tensor[Int]`. A shape can be an ordinary list, so the rank has no fixed compiler limit. A scalar has rank zero. An axis of length zero gives an empty tensor.

Cells can contain any storable Tachyon value, including booleans, strings and user-defined records. Arithmetic requires compatible numeric types. [typed_tensors.ty](examples/typed_tensors.ty) converts a 3D tensor to Int8 codes and back with an explicit scale.

| Element type | Behaviour |
| --- | --- |
| Int8, Int16, Int32, Int64 (Int), UInt8, UInt16, UInt32 | Checked integer operations and conversions |
| Float8 (E5M2), Float16, BFloat16, Float32, Float64 (Float) | Finite values with rounding to the requested precision |
| Other storable types | Shape, access, reshape, flatten and permutation |

Tensor cells currently occupy one 64-bit word each. Narrow numeric types control precision and range. They do not yet reduce the storage cost of a tensor. Float output uses up to 15 significant decimal digits. Arithmetic runs on the CPU.

## Compiler design

1. [The parser](tachyon/frontend.py) builds a syntax tree. [The checker](tachyon/checker.py) checks every definition, including unreachable code. It rejects unknown names, wrong arity and inconsistent branch types.
2. [Vulcan](tachyon/vulcan.py) propagates constants, simplifies identities, evaluates constant branches and removes unreachable functions. It preserves observable errors, even in unused bindings. The compiler checks the resulting program again.
3. [The backend](tachyon/backend.py) lowers functions into independent, relocatable [ARM64 sections](tachyon/arm64.py). It reserves a fixed frame for each call and keeps the stack aligned.
4. [The linker](tachyon/linker.py) lays out the runtime, required collection and tensor routines, functions and UTF-8 strings. It resolves PC-relative references, and constructs a [Mach-O image](tachyon/macho.py) with a local ad-hoc signature. It only links Tachyon sections. The image declares Apple's dyld and libSystem for startup. It imports no external functions. The small [runtime](tachyon/runtime.py) uses Darwin system calls for mapping memory, releasing it, output and exit. Those calls are platform-specific and may change.

## Verification

Run `./bin/tachyon test` on Apple Silicon for the full check. For the portable suite alone, run `python3 -m unittest discover -v` with Git installed. The tests check instruction encodings, relocations, signed pages, diagnostics, arithmetic boundaries and emitted code in a test-only ARM64 simulator. On Apple Silicon, the suite also launches generated programs and verifies the signature with the operating system. Treat native execution as the deciding test for compatibility.

## Scope and direction

This bootstrap supports up to eight parameters per function, up to 4,080 bytes of frame slots, a 512 KiB stack budget and direct branches within ARM64 encoding ranges. Collection capacity depends on available memory and checked 64-bit sizes. A failed allocation ends the program with a diagnostic. A small slice may keep a large backing buffer alive. Maps and sets currently scan entries linearly. Growing collections can copy their contents. There is no general object-file linker, garbage collector or external dependency. Use this build for small experiments.

The design priorities are readable functional syntax, fast edits, predictable performance and identical safety rules in both modes. Next steps include measurements on real workloads, more static ownership analysis, isolated workers with supervision, compatible live upgrades, machine-checked contracts and numerical libraries for parallel and ML workloads. Those remain future work. Current tests do not establish formal correctness or performance parity with other compilers.
