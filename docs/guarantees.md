# Function guarantees

Use one word to ask the compiler to check three promises together.

```tachyon
strict fn square(x) { x * x }
strict fn next_square(n) { (n + 1).square() }
fn main() { next_square(4) }
```

This prints `25`. A strict function calls no host services, requests no heap storage and copies no collection buffers. Reading an existing list and passing a reference are fine. So are local variables and loops. A strict function can call another strict function. An ordinary function makes no promise, even if its implementation looks simple.

The guarantee covers the function body and its calls. Work at the call site, startup, stack frames, register moves, retaining or releasing a reference and displaying the program's final result are separate. Arithmetic, bounds and other safety checks stay active. A strict function can still fail a check or run forever.

## Services and failures

```tachyon
fn next() -> Int needs(input) fails(String) {
    let value = read_input[Int]()?
    Ok(value + 1)
}

fn main() needs(input, output) {
    match next() {
        Ok(number) => print(number)
        Err(message) => print(message)
    }
}
```

`needs(input)` allows reading standard input. A prompt also needs `output`. `needs()` allows no services but permits building data. `-> Int fails(String)` means `-> Result[Int, String]`. The compiler checks the success and error types. Use `?` to pass an error on or `match` to handle it. `fails` is independent of `needs` and does not catch traps.

```tachyon
permissions { clock }
fn now() needs(clock) { monotonic_us() }
fn main() needs(clock) { now() >= 0 }
```

`needs` bounds what a function may use, including the declared needs of its callees. It grants no permissions. Host operations involving `read`, `write`, `args`, `clock`, `workers` or `accelerator` also require the entry file's permissions. File paths and module scopes still apply. See [security](security.md) for the limits of source checks.

Checks run on resolved operations before optimisation and incremental code reuse. They cover both sides of a branch, overloaded calls, specialised bodies and imported functions such as `pub strict fn square(x) { x * x }`. There is no runtime contract checker. The compiler currently recognises scalar arithmetic, selected collection reads, ordinary control flow and a subset of host operations. It rejects operations it cannot classify, including calls to unannotated functions and higher-order collection operations. Use a small checked helper for the part that needs a guarantee.

## Work limits

```tachyon
strict fn square(x) budget(4) { x * x }

fn replace(xs: List[Int]) budget(5, 1, 1) {
    xs.update(0, 9)
}

fn main() {
    let xs = [1, 2]
    print(replace(xs).at(0))
    square(xs.at(0))
}
```

This prints `9` and `1`. `budget(steps)` also requires zero allocations and zero buffer copies. `budget(steps, allocations, copies)` gives each a separate limit. Budgeted functions cannot use host services.

A step is one operation in the compiler's resolved expression tree. For `square`, count the block, the multiplication and both reads of `x`. `replace` has a block, a call and three arguments. Updating a shared list of integers may allocate a new list and copy the old buffer once. The compiler charges both costs even if it can reuse storage. Constructing a list literal costs one allocation in addition to any work done by its elements.

The compiler counts both branches and charges each call the full declared budget of its target in addition to the call and argument evaluation. It rejects unbudgeted callees, loops, recursion and unsupported operations in budgeted bodies. Each specialisation is checked independently.

Steps measure work in this compiler's representation. They do not bound machine instructions, time, bytes, or the internal work of a primitive such as copying a long list. There are no runtime counters.
